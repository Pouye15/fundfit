"""Quote normalization and span lookup.

A model must copy quotes verbatim from the call text. Models still change
spaces, quotes, dashes or case, so a quote is matched after normalization.
The span returned is always a span of the ORIGINAL text, so the UI can
highlight exactly what the call says.

Order of attempts:
1. exact match after normalization (hyphenation joined, then kept);
2. fuzzy match with similarity >= FUZZY_THRESHOLD, marked ``approx``;
3. no match: the caller drops the requirement and lists it as rejected.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

FUZZY_THRESHOLD = 0.92
MIN_FUZZY_CHARS = 20

_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'"}
_QUOTES |= {"“": '"', "”": '"', "„": '"', "‟": '"', "″": '"'}
_QUOTES |= {"«": '"', "»": '"'}
_DASHES = {c: "-" for c in "‐‑‒–—―−"}
_DROPPED = {"­", "​", "‌", "‍", "⁠", "﻿"}
# A hyphen at the end of a line, inside a word: "inno-\nvation".
_HYPHENATION = re.compile(r"(?<=\w)[-­‐‑][ \t]*\r?\n\s*(?=\w)")


@dataclass(frozen=True)
class Normalized:
    """Normalized text and, for each normalized character, its original index."""

    text: str
    index: list[int]


@dataclass(frozen=True)
class QuoteMatch:
    start: int  # offsets in the original text, end exclusive
    end: int
    approx: bool
    similarity: float


def normalize(text: str, join_hyphenation: bool = True) -> Normalized:
    """Normalize whitespace, hyphenation, quotes, dashes, accents and case."""
    skip: set[int] = set()
    for m in _HYPHENATION.finditer(text):
        # Joined: "inno-\nvation" -> "innovation". Kept: "well-\nknown" -> "well-known".
        skip.update(range(m.start() if join_hyphenation else m.start() + 1, m.end()))
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        if i in skip or ch in _DROPPED:
            continue
        ch = _QUOTES.get(ch, ch)
        ch = _DASHES.get(ch, ch)
        if ch.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                index.append(i)
            continue
        # NFKD splits accents and ligatures; accents are dropped, case folded.
        for c in unicodedata.normalize("NFKD", ch):
            if unicodedata.category(c) == "Mn":
                continue
            for folded in c.casefold():
                out.append(folded)
                index.append(i)
    # Trim the edges (a leading or trailing space has no meaning).
    while out and out[-1] == " ":
        out.pop()
        index.pop()
    while out and out[0] == " ":
        out.pop(0)
        index.pop(0)
    return Normalized("".join(out), index)


def _span(norm: Normalized, i: int, j: int) -> tuple[int, int]:
    """Original span for the normalized slice [i, j)."""
    return norm.index[i], norm.index[j - 1] + 1


def _fuzzy(source: Normalized, quote: str) -> tuple[int, int, float] | None:
    """Best approximate window of ``source`` for ``quote`` (normalized indices)."""
    n = len(quote)
    if n < MIN_FUZZY_CHARS or not source.text:
        return None
    matcher = SequenceMatcher(None, source.text, quote, autojunk=False)
    anchor = matcher.find_longest_match(0, len(source.text), 0, n)
    # With similarity >= 0.92 at most ~8% of the characters differ, so a long
    # enough common block must exist. This avoids useless work.
    if anchor.size < max(3, int(n / (0.08 * n + 2))):
        return None
    pad = max(4, n // 8)
    lo = max(0, anchor.a - anchor.b - pad)
    hi = min(len(source.text), anchor.a - anchor.b + n + pad)
    window = source.text[lo:hi]
    blocks = [
        b
        for b in SequenceMatcher(None, window, quote, autojunk=False).get_matching_blocks()
        if b.size
    ]
    if not blocks:
        return None
    first, last = blocks[0], blocks[-1]
    start = max(lo, lo + first.a - first.b)
    end = min(hi, lo + last.a + last.size + (n - last.b - last.size))
    if end <= start:
        return None
    ratio = SequenceMatcher(None, source.text[start:end], quote, autojunk=False).ratio()
    return start, end, ratio


def find_quote(source: str, quote: str) -> QuoteMatch | None:
    """Locate ``quote`` in ``source``. Returns None when it cannot be found."""
    if not quote or not quote.strip():
        return None
    for join in (True, False):
        src = normalize(source, join_hyphenation=join)
        q = normalize(quote).text
        if not q or not src.text:
            continue
        pos = src.text.find(q)
        if pos >= 0:
            start, end = _span(src, pos, pos + len(q))
            return QuoteMatch(start, end, approx=False, similarity=1.0)
    src = normalize(source)
    q = normalize(quote).text
    hit = _fuzzy(src, q)
    if hit is None:
        return None
    i, j, ratio = hit
    if ratio < FUZZY_THRESHOLD:
        return None
    start, end = _span(src, i, j)
    return QuoteMatch(start, end, approx=True, similarity=round(ratio, 4))


def similarity(a: str, b: str) -> float:
    """Similarity of two texts after normalization (0 to 1)."""
    na, nb = normalize(a).text, normalize(b).text
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb, autojunk=False).ratio()
