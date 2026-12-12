"""Pure helpers for the Streamlit app (no Streamlit import, so they are easy to test)."""

from __future__ import annotations

import html
import re
from collections.abc import Sequence

from .providers.errors import (
    AllProvidersFailed,
    CallLimitReached,
    InvalidStructuredReply,
    ProviderError,
)
from .schemas import Fact, Requirement

BANNER = (
    "Demo data only. Free AI providers may use inputs to improve their models. "
    "Do not enter personal data."
)
STEPS = ["Call", "Founder facts", "Requirements", "Eligibility", "Drafts", "Export"]

_COLORS = {"high": "#b7e0b7", "medium": "#ffe08a"}


def highlight_html(text: str, requirements: Sequence[Requirement]) -> str:
    """The call text with each requirement's quote highlighted. Everything from the call is
    escaped, so a page cannot inject markup. Overlapping quotes are cut so that none is lost
    or doubled."""
    out: list[str] = []
    pos = 0
    for r in sorted(requirements, key=lambda r: (r.start, r.end)):
        start = max(r.start, pos)
        if start >= r.end or r.end > len(text):
            continue
        out.append(html.escape(text[pos:start]))
        label = f"{r.id}, {r.kind}, " + (
            "two models agree" if r.confidence == "high" else "to confirm"
        )
        if r.soft:
            label += ", preference"
        border = "border-bottom:2px dotted #333;" if r.soft else ""
        style = f"background:{_COLORS[r.confidence]};color:#111;padding:0 2px;{border}"
        out.append(
            f'<mark style="{style}" title="{html.escape(label)}">'
            f"{html.escape(text[start : r.end])}"
            f'<sup style="font-size:0.7em"> {html.escape(r.id)}</sup></mark>'
        )
        pos = r.end
    out.append(html.escape(text[pos:]))
    return '<div style="white-space:pre-wrap;line-height:1.5">' + "".join(out) + "</div>"


def requirement_labels(r: Requirement) -> list[str]:
    """Short labels shown next to a requirement (always words, never colour alone)."""
    labels = [r.kind.capitalize()]
    if r.informative:
        labels.append("Informative: not compared with your facts")
    if r.soft:
        labels.append("Preference, not a knockout")
    labels.append("Two models agree" if r.confidence == "high" else "To confirm (one model)")
    if r.approx:
        labels.append("Approximate quote")
    return labels


def md_escape(text: str) -> str:
    """Escape Markdown (and Streamlit's math and colour syntax) in text that comes from a call."""
    return re.sub(r"([\\`*_{}\[\]<>#|$:~])", r"\\\1", text)


STATUS_TEXT = {"met": "Met", "not_met": "Not met", "unknown": "Unknown"}


def facts_from_text(text: str) -> list[Fact]:
    """One fact per non-empty line. A leading bullet or number is removed."""
    facts: list[Fact] = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if line:
            facts.append(Fact(id=f"F{len(facts) + 1}", text=line))
    return facts


def facts_to_text(facts: Sequence[Fact]) -> str:
    return "\n".join(f.text for f in facts)


def friendly_error(exc: BaseException) -> str:
    """A message a founder can act on. Never includes keys or raw provider output."""
    if isinstance(exc, CallLimitReached):
        return "This session reached its limit of model calls. Start over, or use the sample mode."
    if isinstance(exc, AllProvidersFailed):
        return (
            "The free AI providers did not answer (busy, or limit reached). Wait a minute and "
            "try again, add your own free key in the sidebar, or use the sample mode."
        )
    if isinstance(exc, InvalidStructuredReply):
        return "The model's answer could not be read. Try again."
    if isinstance(exc, ProviderError):
        return "A model call failed. Try again in a minute."
    return str(exc)


def trace_table(events: Sequence[dict]) -> list[dict]:
    """Rows for the Trace tab."""
    cols = ["ts", "step", "provider", "model", "latency_s", "prompt_tokens", "completion_tokens",
            "cache_hit", "error"]  # fmt: skip
    return [{c: e.get(c) for c in cols} for e in events]
