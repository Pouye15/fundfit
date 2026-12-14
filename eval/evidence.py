"""What the report needs from the text of a public call, kept without the text itself.

The texts of the five public calls are not redistributed (they belong to their publishers);
``scripts/fetch_calls.py`` downloads them again. When a text is present, every lookup is computed
from it and recorded in ``eval/text_checks.json``: where a quote is, how many times it appears,
and a short hash of each span. When the text is absent (a fresh clone), the recorded answers are
used, so ``make report`` gives the same numbers. A question that was never recorded (for example
a gold list filled after the last download) raises ``CallTextMissing``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fundfit.citations import find_quote
from fundfit.sample_mode import load_call

CHECKS = Path(__file__).resolve().parent / "text_checks.json"


class CallTextMissing(LookupError):
    """The call text is not downloaded and the answer was not recorded."""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _norm(quote: str) -> str:
    return " ".join(str(quote).split())


class CallEvidence:
    """Answers about one call, from its text or from what was recorded."""

    def __init__(self, call: str, text: str | None, stored: dict | None):
        self.call = call
        self.text = text
        self.record = (
            {"call_sha": digest(text), "spans": {}, "times": {}, "slices": {}}
            if text is not None
            else (stored or {})
        )

    @property
    def sha(self) -> str | None:
        return self.record.get("call_sha")

    def _missing(self, what: str) -> CallTextMissing:
        return CallTextMissing(
            f"`{self.call}`: {what} needs the call text. "
            "Run `make fetch-calls`, then `make report`."
        )

    def span(self, quote: str) -> tuple[int, int] | None:
        key = _norm(quote)
        if self.text is not None:
            hit = find_quote(self.text, str(quote))
            self.record["spans"][key] = [hit.start, hit.end] if hit else None
        elif key not in self.record.get("spans", {}):
            raise self._missing("a new quote")
        found = self.record["spans"][key]
        return tuple(found) if found else None

    def times(self, quote: str) -> int:
        key = _norm(quote)
        if self.text is not None:
            hay = " ".join(self.text.split()).casefold()
            self.record["times"][key] = hay.count(key.casefold()) if key else 0
        elif key not in self.record.get("times", {}):
            raise self._missing("counting a new quote")
        return self.record["times"][key]

    def slice_is(self, start: int, end: int, quote: str) -> bool:
        key = f"{start}:{end}"
        if self.text is not None:
            self.record["slices"][key] = digest(self.text[start:end])
        elif key not in self.record.get("slices", {}):
            raise self._missing("a new span")
        return self.record["slices"][key] == digest(quote)


def _stored(path: Path = CHECKS) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def load(call: str, path: Path = CHECKS) -> CallEvidence:
    try:
        text, _ = load_call(call)
    except FileNotFoundError:
        text = None
    return CallEvidence(call, text, _stored(path).get(call))


def save(evidence: list[CallEvidence], path: Path = CHECKS) -> None:
    """Record what was computed from downloaded texts (never the texts themselves)."""
    data = _stored(path)
    changed = False
    for ev in evidence:
        if ev.text is None:
            continue
        old = data.get(ev.call) or {}
        if old.get("call_sha") == ev.sha:  # same text: keep earlier answers too
            merged = {k: {**old.get(k, {}), **ev.record[k]} for k in ("spans", "times", "slices")}
            new = {"call_sha": ev.sha, **merged}
        else:
            new = ev.record
        if new != old:
            data[ev.call] = new
            changed = True
    if changed:
        path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
