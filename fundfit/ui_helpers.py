"""Pure helpers for the Streamlit app (no Streamlit import, so they are easy to test)."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence

from .providers.errors import (
    AllProvidersFailed,
    CallLimitReached,
    InvalidStructuredReply,
    ProviderError,
    quota_used_up,
)
from .schemas import Fact, Requirement
from .ui import theme

BANNER = (
    "Demo data only. Free AI providers may use inputs to improve their models. "
    "Do not enter personal data."
)
STEPS = ["Call", "Founder facts", "Requirements", "Eligibility", "Drafts", "Export"]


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
        cls = "ff-high" if r.confidence == "high" else "ff-medium"
        if r.soft:
            cls += " ff-soft"
        out.append(
            f'<mark class="{cls}" title="{html.escape(label)}">'
            f"{html.escape(text[start : r.end])}"
            f"<sup> {html.escape(r.id)}</sup></mark>"
        )
        pos = r.end
    out.append(html.escape(text[pos:]))
    return '<div class="ff-call">' + "".join(out) + "</div>"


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
        return (
            "This session reached its limit of model calls. The examples still work: switch on "
            "Sample mode."
        )
    if quota_used_up(exc):
        return (
            "The free AI quota of this demo is used up for today (free providers limit the "
            "tokens per day). Open an example instead (no key needed), add your own free key in "
            "the sidebar, or come back tomorrow."
        )
    if isinstance(exc, AllProvidersFailed):
        return (
            "The free AI providers did not answer (busy, or limit reached). Wait a minute and "
            "try again, add your own free key in the sidebar, or use the sample mode."
        )
    if isinstance(exc, InvalidStructuredReply):
        return "The model's answer could not be read. Try again."
    if isinstance(exc, ProviderError):
        return "A model call failed. Try again in a minute."
    if isinstance(exc, ValueError):  # our own checks raise ValueError with a plain message
        return str(exc)
    return "Something went wrong on our side. Try again, or use the sample mode."


def trace_table(events: Sequence[dict]) -> list[dict]:
    """Rows for the Trace tab."""
    cols = ["ts", "step", "provider", "model", "latency_s", "prompt_tokens", "completion_tokens",
            "cache_hit", "error"]  # fmt: skip
    return [{c: e.get(c) for c in cols} for e in events]


def requirement_badges(r: Requirement) -> str:
    """HTML badges for a requirement: kind, informative / preference, confidence. Icon and word."""
    parts = [theme.tag(r.kind.capitalize())]
    if r.informative:
        parts.append(theme.badge("informative", "Informative: not compared with your facts"))
    if r.soft:
        parts.append(theme.badge("preference", "Preference, not a knockout"))
    agree = r.confidence == "high"
    parts.append(theme.tag("Two models agree" if agree else "To confirm (one model)"))
    if r.approx:
        parts.append(theme.tag("Approximate quote"))
    return "".join(parts)


def status_badge(status: str) -> str:
    return theme.badge(status)


def insight_text(values: dict) -> str:
    """A plain count summary written by code. It states numbers and never advises a decision."""
    reqs = [Requirement.model_validate(r) for r in values.get("requirements", [])]
    if not reqs:
        return "No requirement was found in this call."
    compared = [r for r in reqs if not r.informative]
    informative = len(reqs) - len(compared)
    soft = sum(r.soft for r in compared)
    agreed = sum(r.confidence == "high" for r in reqs)
    parts = [
        f"{len(reqs)} requirements found; {agreed} confirmed by both models, "
        f"{len(reqs) - agreed} by one model."
    ]
    parts.append(
        f"{len(compared)} compared with your facts ({soft} of them preferences)"
        + (f", {informative} informative (not compared)." if informative else ".")
    )
    counts = {"met": 0, "not_met": 0, "unknown": 0}
    for v in values.get("verdicts", []):
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    if values.get("verdicts"):
        parts.append(
            f"Verdicts: {counts['met']} met, {counts['not_met']} not met, "
            f"{counts['unknown']} unknown."
        )
    drafts = values.get("drafts", [])
    if drafts:
        sentences = [s for d in drafts for s in d.get("sentences", [])]
        flagged = sum(bool(s.get("unsupported")) for s in sentences)
        parts.append(
            f"Drafts: {len(drafts)} answers, {len(sentences)} sentences, "
            f"{flagged} flagged as unsupported."
        )
    return " ".join(parts)


# Settings a hosting service may give as "secrets" instead of environment variables.
SERVER_SETTINGS = (
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "FUNDFIT_HOSTED",
    "FUNDFIT_CACHE",
    "FUNDFIT_MAX_CALLS",
)


def merge_env(environ: Mapping[str, str], secrets: Mapping[str, object]) -> dict[str, str]:
    """The environment, completed with the known settings found in the host's secrets."""
    env = dict(environ)
    for name in SERVER_SETTINGS:
        if not env.get(name) and name in secrets:
            env[name] = str(secrets[name])
    return env
