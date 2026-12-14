"""Deterministic detector of unsupported claims in drafts.

No model is involved. A draft sentence is flagged ``unsupported`` when:
- it cites no fact (and is not a marked ``[MISSING: ...]`` gap), or
- it cites a fact id that does not exist, or
- it contains a number, percentage, currency, month or capitalized proper noun
  (including acronyms) that does not appear in the facts it cites;
- it speaks about the program or the call ("the program", "accelerator", "grant"...) with words
  that are not in the facts it cites: the drafter never sees the call, so such a claim cannot be
  backed (example: "the program's focus on fintech", invented in a stored sample).

Texts are compared after normalization (case, accents, quotes, spaces). Words that
appear in the question itself may be repeated without being flagged.
Known limits: this is a surface check. It does not understand meaning (a sentence
can reuse the right words and still say something false). A capitalized word at the
start of a sentence is checked only if it is not a common opening word (We, Our, The...)
or a word ending in -ed, -ing or -ly, so some invented names can still slip through.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from decimal import Decimal, InvalidOperation

from .citations import normalize
from .schemas import Draft, DraftSentence, Fact

_MONTHS = {
    "january": "jan",
    "february": "feb",
    "march": "mar",
    "april": "apr",
    "may": "may",
    "june": "jun",
    "july": "jul",
    "august": "aug",
    "september": "sep",
    "october": "oct",
    "november": "nov",
    "december": "dec",
    "jan": "jan",
    "feb": "feb",
    "mar": "mar",
    "apr": "apr",
    "jun": "jun",
    "jul": "jul",
    "aug": "aug",
    "sep": "sep",
    "sept": "sep",
    "oct": "oct",
    "nov": "nov",
    "dec": "dec",
}
_UNITS = {
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_SCALES = {"hundred", "thousand", "million", "billion"}
_CURRENCIES = {
    "$": "usd",
    "usd": "usd",
    "dollar": "usd",
    "dollars": "usd",
    "€": "eur",
    "eur": "eur",
    "euro": "eur",
    "euros": "eur",
    "£": "gbp",
    "gbp": "gbp",
    "xof": "xof",
    "fcfa": "xof",
    "cfa": "xof",
    "kes": "kes",
    "ksh": "kes",
}
_STOPWORDS = {
    "the", "our", "we", "my", "this", "that", "these", "those", "it", "its", "in", "at", "on",
    "for", "with", "by", "from", "as", "and", "but", "or", "so", "since", "because", "while",
    "when", "after", "before", "during", "today", "currently", "also", "however", "please",
    "all", "each", "every", "some", "any", "both", "there", "here", "they", "their", "he",
    "she", "his", "her", "you", "your", "if", "to", "of", "a", "an", "being", "having", "i",
    "over", "within", "through", "between", "many", "more", "most", "first", "together",
    "already", "now", "then", "next", "last", "early", "even", "still", "just", "only", "about",
    "across", "among", "around", "no", "not", "what", "who", "which", "how", "why", "once",
}  # fmt: skip

# Words that speak about the funder's side. The drafter never receives the call text.
_PROGRAM_WORDS = re.compile(
    r"\b(programmes?|programs?|accelerators?|incubators?|cohorts?|fellowships?|funders?|"
    r"grants?|competitions?|organi[sz]ers?|(?:this|the) call)\b",
    re.IGNORECASE,
)

_REF = re.compile(r"\[?\bF\d+(?:\s*,\s*F\d+)*\b\]?")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_PERCENT = re.compile(r"\s*(?:%|per\s?cent\b|percent\b)", re.I)
_NUMBER = re.compile(
    r"(?<![\w.])(?:\d{1,3}(?: \d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,\u202f\u00a0]\d+)*)%?"
)
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_MONTH_ORDER = list(dict.fromkeys(_MONTHS.values()))
_ISO_MONTH = {f"{i + 1:02d}": m for i, m in enumerate(_MONTH_ORDER[:12])}


def _prep(text: str) -> str:
    """Remove fact references, unify percent signs and ISO dates."""
    text = unicodedata.normalize("NFKC", text)
    text = _REF.sub(" ", text)
    text = _PERCENT.sub("%", text)

    def iso(m: re.Match) -> str:
        return f" {_ISO_MONTH.get(m.group(2), 'xxx').title()} {int(m.group(3))} {m.group(1)} "

    return _ISO_DATE.sub(iso, text)


def _canonical_number(raw: str) -> str | None:
    percent = raw.endswith("%")
    raw = raw.rstrip("%")
    if re.fullmatch(r"\d{1,3}(?:[,. \u202f\u00a0]\d{3})+", raw):
        raw = re.sub(r"[,. \u202f\u00a0]", "", raw)  # thousands separators
    else:
        raw = re.sub(r"[ \u202f\u00a0]", "", raw).replace(",", ".")  # decimal comma
    try:
        value = Decimal(raw).normalize()
    except InvalidOperation:
        return None
    text = format(value, "f")
    return text + ("%" if percent else "")


def numbers(text: str) -> set[str]:
    """Canonical numbers: digits, percentages, spelled-out numbers and scale words."""
    text = _prep(text)
    found = set()
    for m in _NUMBER.finditer(text):
        canon = _canonical_number(m.group())
        if canon:
            found.add(canon)
    for m in re.finditer(r"([A-Za-z]+(?:-[A-Za-z]+)*)(%?)", text):
        w, percent = m.group(1).lower(), m.group(2)
        parts = w.split("-")
        if len(parts) == 2 and parts[0] in _TENS and parts[1] in _UNITS:
            found.add(str(_TENS[parts[0]] + _UNITS[parts[1]]) + percent)
            continue
        for part in parts:
            if part in _UNITS:
                found.add(str(_UNITS[part]) + percent)
            elif part in _TENS:
                found.add(str(_TENS[part]) + percent)
            elif part in _SCALES:
                found.add(part)
    return found


def currencies(text: str) -> set[str]:
    text = _prep(text).lower()
    found = {code for sym, code in _CURRENCIES.items() if len(sym) == 1 and sym in text}
    for w in re.findall(r"[a-z]+", text):
        if w in _CURRENCIES:
            found.add(_CURRENCIES[w])
    return found


def months(text: str) -> set[str]:
    """Months written with a capital letter ("May" only next to a number)."""
    text = _prep(text)
    found = set()
    for m in re.finditer(r"\b([A-Z][a-z]+)\.?(?=\W|$)", text):
        name = m.group(1).lower()
        if name not in _MONTHS:
            continue
        if name == "may":
            around = text[max(0, m.start() - 4) : m.end() + 6]
            if not re.search(r"\d", around):
                continue
        found.add(_MONTHS[name])
    return found


def _name_parts(word: str) -> list[str]:
    return [p for p in re.split(r"['’-]", word) if len(p) > 1 or p.isupper()]


def proper_nouns(text: str) -> set[str]:
    """Capitalized words (and acronyms), normalized. Months are handled elsewhere."""
    found: set[str] = set()
    for sentence in _SENTENCE_SPLIT.split(_prep(text)):
        words = _WORD.findall(sentence)
        for i, word in enumerate(words):
            first = word.split("-")[0].split("'")[0].split("’")[0]
            if not first or word.lower() in _MONTHS or first.lower() in _MONTHS:
                continue
            acronym = len(first) >= 2 and first.isupper()
            capital = first[0].isupper()
            if not (acronym or capital):
                continue
            if first == "I":
                continue
            if i == 0 and not acronym:
                nxt = words[1] if len(words) > 1 else ""
                lower = first.lower()
                if lower in _STOPWORDS or lower in _UNITS or lower in _TENS or lower == "one":
                    continue
                # "Founded", "Growing", "Currently": ordinary openings, not names.
                if not nxt[:1].isupper() and lower.endswith(("ed", "ing", "ly")):
                    continue
            for part in _name_parts(word):
                if part[0].isupper() or part.isupper():
                    found.add(normalize(part).text)
    return found


def all_words(text: str) -> set[str]:
    """Every word of a text, normalized (used to look names up in facts)."""
    out = set()
    for w in _WORD.findall(_prep(text)):
        for part in re.split(r"['’-]", w):
            if part:
                out.add(normalize(part).text)
    return out


def check_sentence(
    sentence: DraftSentence, facts_by_id: dict[str, Fact], question: str = ""
) -> tuple[bool, list[str]]:
    """Return ``(unsupported, issues)`` for one sentence."""
    if sentence.is_gap:
        rest = sentence.text.split("]", 1)[1] if "]" in sentence.text else ""
        if not rest.strip(" .;,"):
            return False, []
        # Text after a marked gap is a claim like any other.
        sentence = DraftSentence(text=rest.strip(), fact_ids=sentence.fact_ids)
    issues: list[str] = []
    missing_ids = [f for f in sentence.fact_ids if f not in facts_by_id]
    cited = [facts_by_id[f] for f in sentence.fact_ids if f in facts_by_id]
    if missing_ids:
        issues.append(f"cites fact(s) that do not exist: {', '.join(missing_ids)}")
    if not sentence.fact_ids:
        issues.append("cites no fact")
    if cited:
        evidence = " \n ".join(f.text for f in cited)
        for n in sorted(numbers(sentence.text) - numbers(evidence)):
            issues.append(f"number '{n}' is not in the cited facts")
        for c in sorted(currencies(sentence.text) - currencies(evidence)):
            issues.append(f"currency '{c}' is not in the cited facts")
        for m in sorted(months(sentence.text) - months(evidence)):
            issues.append(f"month '{m}' is not in the cited facts")
        known = all_words(evidence) | all_words(question)
        for name in sorted(proper_nouns(sentence.text) - known):
            issues.append(f"name '{name}' is not in the cited facts")
    evidence_words = all_words(" \n ".join(f.text for f in cited))
    about_call = sorted(
        w
        for w in {m.group(0).lower() for m in _PROGRAM_WORDS.finditer(_prep(sentence.text))}
        if normalize(w).text not in evidence_words
    )
    if about_call:
        issues.append(
            f"speaks about the program ('{about_call[0]}') but the drafter never saw the call: "
            "check it against the call"
        )
    return bool(issues), issues


def check_draft(draft: Draft, facts: Iterable[Fact]) -> Draft:
    """Return a copy of ``draft`` with every sentence checked and ``flags`` filled in."""
    facts_by_id = {f.id: f for f in facts}
    sentences: list[DraftSentence] = []
    flags: list[str] = []
    for i, sentence in enumerate(draft.sentences, start=1):
        unsupported, issues = check_sentence(sentence, facts_by_id, draft.question)
        sentences.append(sentence.model_copy(update={"unsupported": unsupported, "issues": issues}))
        flags += [f"Sentence {i}: {issue}" for issue in issues]
    return draft.model_copy(
        update={
            "sentences": sentences,
            "flags": flags,
            "text": " ".join(s.text for s in sentences),
        }
    )


def exportable(draft: Draft) -> Sequence[DraftSentence]:
    """Sentences allowed in the export: supported ones, and any the human edited."""
    return [s for s in draft.sentences if not s.unsupported or s.edited]
