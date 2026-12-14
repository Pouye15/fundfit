"""Markdown export: approved answers only, plus the decision log."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime

from .checks import exportable
from .dates import date_words, days_label, key_dates
from .readiness import checklist, missing_facts
from .schemas import Decision, Draft, Requirement, Verdict

STATUS_WORD = {"met": "met", "not_met": "not met", "unknown": "unknown"}


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(
    *,
    call_name: str,
    call_url: str,
    requirements: Sequence[Requirement],
    verdicts: Sequence[Verdict],
    drafts: Sequence[Draft],
    decisions: Sequence[Decision],
    usage: dict | None = None,
    now: datetime | None = None,
) -> str:
    """Only approved or edited drafts are exported. Unsupported sentences are left out
    unless the human edited them. The decision log is always included."""
    now = now or datetime.now(UTC)
    lines = [f"# Application answers: {call_name or 'funding call'}", ""]
    if call_url:
        lines += [f"Source of the call: {call_url}", ""]
    lines += [f"Exported on {now:%Y-%m-%d %H:%M} UTC.", ""]

    counts = {s: sum(v.status == s for v in verdicts) for s in ("met", "not_met", "unknown")}
    soft_ids = {r.id for r in requirements if r.soft}
    soft_not_met = sum(v.status == "not_met" and v.requirement_id in soft_ids for v in verdicts)
    lines += [
        "## Eligibility summary",
        "",
        f"{len(verdicts)} requirements compared with the founder's facts: {counts['met']} met, "
        f"{counts['not_met']} not met, {counts['unknown']} unknown.",
        "",
    ]
    if soft_not_met:
        lines += [f"{soft_not_met} of the unmet requirements are preferences, not knockouts.", ""]
    lines += date_lines(requirements, now.date())
    lines += readiness_lines(requirements, verdicts)

    approved = [d for d in drafts if d.status in ("approved", "edited")]
    removed = 0
    lines += ["## Answers", ""]
    if not approved:
        lines += ["_No answer was approved._", ""]
    for draft in approved:
        kept = exportable(draft)
        removed += len(draft.sentences) - len(kept)
        lines += [f"### {draft.question}", "", " ".join(s.text for s in kept) or "_(empty)_", ""]
        if draft.status == "edited":
            lines += ["_Edited by the founder._", ""]
    rejected = [d.question for d in drafts if d.status == "rejected"]
    if rejected:
        lines += ["Rejected by the founder (not exported): " + "; ".join(rejected), ""]
    if removed:
        lines += [
            f"{removed} sentence(s) were left out because they were not supported by the "
            "founder's facts.",
            "",
        ]

    lines += requirement_table(requirements, verdicts)
    lines += ["## Decision log", "", "| Time (UTC) | Checkpoint | About | Choice | Note |",
              "| --- | --- | --- | --- | --- |"]  # fmt: skip
    for d in decisions:
        lines.append(
            f"| {d.timestamp:%Y-%m-%d %H:%M:%S} | {d.checkpoint} | {_cell(d.subject)} | "
            f"{_cell(d.choice)} | {_cell(d.note)} |"
        )
    lines.append("")
    if usage:
        lines += [
            f"Model calls: {usage.get('calls', 0)}, cache hits: {usage.get('cache_hits', 0)}, "
            f"tokens: {usage.get('total_tokens', 0)}.",
            "",
        ]
    return "\n".join(lines)


def date_lines(requirements: Sequence[Requirement], now: date) -> list[str]:
    """Date lines of the call, with the dates code read in them and the days left."""
    found = key_dates(requirements, now)
    lines = []
    for r in requirements:
        read = "; ".join(
            f"{date_words(k)}: {days_label(k.start, k.end, now)}"
            for k in found
            if k.requirement_id == r.id
        )
        if not r.informative and not read:
            continue
        note = f" ({read})" if read else ""
        where = "" if r.informative else f" [in {r.id}]"
        lines.append(f"- {r.quote}{note}{where}")
    if not lines:
        return []
    return ["Key dates (informative; days counted from the export date):", "", *lines, ""]


def readiness_lines(requirements: Sequence[Requirement], verdicts: Sequence[Verdict]) -> list[str]:
    """Checklist and missing-fact questions. Lists only: the founder decides."""
    c = checklist(requirements, verdicts)
    by_id = {r.id: r for r in requirements}
    lines = ["## Before applying: checklist", ""]

    def group(title: str, ids: list[str]) -> None:
        if ids:
            lines.extend([f"{title}:", ""])
            lines.extend(f"- {i}: {_cell(by_id[i].quote)}" for i in ids)
            lines.append("")

    group("Knockout requirements judged not met", c.blocking)
    group("Other requirements judged not met", c.not_met)
    group("Documents to prepare", c.documents)
    questions = missing_facts(requirements, verdicts)
    if questions:
        lines += ["Facts to add (each one is a requirement FundFit could not decide):", ""]
        lines += [
            f"- {m.requirement_id}{' (knockout)' if m.knockout else ''}: {m.question}"
            for m in questions
        ]
        lines.append("")
    lines += [f"{len(c.met)} requirement(s) judged met.", ""]
    return lines


def requirement_table(
    requirements: Sequence[Requirement], verdicts: Sequence[Verdict]
) -> list[str]:
    """Every requirement with its exact quote, the verdict and the facts it cites."""
    by_req = {v.requirement_id: v for v in verdicts}
    lines = ["## Requirements and evidence", "",
             "| Id | Kind | Exact quote from the call | Verdict | Facts cited |",
             "| --- | --- | --- | --- | --- |"]  # fmt: skip
    for r in requirements:
        v = by_req.get(r.id)
        status = v.status if v else "unknown"
        verdict = "informative" if r.informative else STATUS_WORD[status]
        cited = ", ".join(v.fact_ids) if v and v.fact_ids else ""
        kind = r.kind + (", preference" if r.soft else "")
        lines.append(f"| {r.id} | {kind} | {_cell(r.quote)} | {verdict} | {cited} |")
    return [*lines, ""]
