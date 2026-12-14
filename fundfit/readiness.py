"""What the founder can do about the verdicts: questions for missing facts, and a checklist.

Pure code, no model call. An ``unknown`` verdict means a fact is missing, so it becomes the
question the founder must answer. The checklist only sorts what the verdicts already say; it
never recommends applying or not.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from .schemas import Requirement, Verdict

QUESTION_BY_KIND = {
    "knockout": "Do you meet this condition? {text}",
    "eligibility": "Do you meet this condition? {text}",
    "document": "Can you provide this? {text}",
    "criterion": "What fact shows this about your company? {text}",
}


class MissingFact(BaseModel):
    requirement_id: str
    kind: str
    quote: str
    question: str
    knockout: bool
    soft: bool


class Checklist(BaseModel):
    """Sorted lists of requirement ids. Counts only: no advice."""

    blocking: list[str] = []  # a knockout judged not met
    not_met: list[str] = []  # other requirements judged not met
    to_answer: list[str] = []  # unknown: a fact is missing
    documents: list[str] = []  # documents to prepare (whatever the verdict)
    met: list[str] = []
    dates: list[str] = []  # informative, never compared


def _sentence(text: str) -> str:
    text = " ".join(text.split()).rstrip(".")
    return text[:1].upper() + text[1:] + "." if text else ""


def missing_facts(
    requirements: Sequence[Requirement], verdicts: Sequence[Verdict]
) -> list[MissingFact]:
    """One question per ``unknown`` verdict, knockouts first, then in the order of the call."""
    status = {v.requirement_id: v.status for v in verdicts}
    out = []
    for r in requirements:  # a requirement with no verdict counts as unknown, as in checklist
        if r.informative or status.get(r.id, "unknown") != "unknown":
            continue
        template = QUESTION_BY_KIND.get(r.kind, "Can you add a fact about this? {text}")
        out.append(
            MissingFact(
                requirement_id=r.id,
                kind=r.kind,
                quote=r.quote,
                question=template.format(text=_sentence(r.text)),
                knockout=r.kind == "knockout",
                soft=r.soft,
            )
        )
    return sorted(out, key=lambda m: not m.knockout)  # stable: call order kept


def checklist(requirements: Sequence[Requirement], verdicts: Sequence[Verdict]) -> Checklist:
    status = {v.requirement_id: v.status for v in verdicts}
    c = Checklist()
    for r in requirements:
        if r.informative:
            c.dates.append(r.id)
            continue
        if r.kind == "document":
            c.documents.append(r.id)
        s = status.get(r.id, "unknown")
        if s == "not_met":
            (c.blocking if r.kind == "knockout" else c.not_met).append(r.id)
        elif s == "unknown":
            c.to_answer.append(r.id)
        else:
            c.met.append(r.id)
    return c


def answers_to_facts(existing: str, answers: Sequence[str]) -> str:
    """The founder's facts text with the new answers added as new lines (empty ones skipped)."""
    new = [" ".join(a.split()) for a in answers if a and a.strip()]
    lines = [existing.rstrip()] if existing.strip() else []
    return "\n".join(lines + new)


__all__ = ["Checklist", "MissingFact", "answers_to_facts", "checklist", "missing_facts"]
