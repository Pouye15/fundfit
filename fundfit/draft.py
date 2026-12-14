"""Draft application answers using ONLY the facts the founder gave.

Each sentence carries the ids of the facts it relies on. Missing information is
written as a marked gap (``[MISSING: ...]``), never invented. The deterministic
check in ``checks.py`` runs afterwards; the draft is never trusted on its own.
Calls go through the provider objects given by the caller (same rate limiter and
cache as every other step).
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from .extract import Chat
from .providers.errors import CallLimitReached, ProviderError
from .schemas import GAP_PREFIX, Draft, DraftOutput, DraftSentence, Fact, FounderProfile

DEFAULT_QUESTIONS = [
    "What does your company do?",
    "What problem do you solve, and for whom?",
    "What traction do you have so far?",
    "Who is on your team?",
    "Why is this program a good fit for your company?",
]
MAX_OUTPUT_TOKENS = 2000  # a draft is short; this also keeps the rate-limit reservation small

SYSTEM = (
    "You help a founder write application answers. You write ONLY from the facts the founder "
    "gave. You never add a number, a date, an amount, a name or a claim that is not in a fact."
)

TASK = """Write the answer to the question below, as a list of sentences.

Rules:
- Each sentence states things found in the facts, and "fact_ids" lists the ids of those facts.
- Use only ids from the fact list. Do not put ids inside the sentence text.
- Copy numbers, dates, amounts and names exactly as they appear in the facts.
- If the facts do not contain what the question needs, write ONE sentence that starts with
  "[MISSING:" followed by what the founder must add, and end it with "]". Give it no fact_ids.
- Write in the first person plural ("we"). Plain words. At most 5 sentences. No marketing claims.
- You have NOT read the funding call. Never describe the program, its focus, its sectors or what
  it offers: write only about the company, from the facts.

QUESTION:
{question}

FOUNDER FACTS:
{facts}
"""


class DraftResult(BaseModel):
    drafts: list[Draft] = []
    warnings: list[str] = []
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hits: int = 0


def build_messages(question: str, facts: Sequence[Fact]) -> list[dict]:
    fact_lines = "\n".join(f"{f.id}: {f.text}" for f in facts)
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": TASK.format(question=question, facts=fact_lines)},
    ]


def _gap(question: str, why: str) -> Draft:
    sentence = DraftSentence(text=f"{GAP_PREFIX} {why}]")
    return Draft(question=question, text=sentence.text, sentences=[sentence])


def draft_answers(
    questions: Sequence[str],
    profile: FounderProfile,
    chat: Chat,
    *,
    step: str = "draft",
) -> DraftResult:
    """One model call per question. Returns unchecked drafts."""
    result = DraftResult()
    facts = profile.fact_table()
    for question in questions:
        if not facts:
            result.drafts.append(_gap(question, "the founder has not given any fact yet"))
            continue
        try:
            parsed, usage = chat.chat(
                build_messages(question, facts),
                DraftOutput,
                0,
                max_tokens=MAX_OUTPUT_TOKENS,
                step=step,
            )
        except CallLimitReached:
            raise
        except ProviderError:
            result.warnings.append(
                f"The drafting model did not answer for “{question}”: the answer is left empty."
            )
            result.drafts.append(_gap(question, "the drafting model could not be reached"))
            continue
        assert isinstance(parsed, DraftOutput)
        result.calls += usage.calls
        result.prompt_tokens += usage.prompt_tokens
        result.completion_tokens += usage.completion_tokens
        result.cache_hits += int(usage.cache_hit)
        sentences = [
            DraftSentence(text=s.text.strip(), fact_ids=list(dict.fromkeys(s.fact_ids)))
            for s in parsed.sentences
            if s.text.strip()
        ]
        if not sentences:
            result.drafts.append(_gap(question, "the model returned no sentence"))
            continue
        result.drafts.append(
            Draft(question=question, text=" ".join(s.text for s in sentences), sentences=sentences)
        )
    return result
