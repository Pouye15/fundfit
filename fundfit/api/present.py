"""What the interface shows, computed from a run's values by the same functions as the
Streamlit app (readiness, dates, injection, ui_helpers). No decision is taken here."""

from __future__ import annotations

import time
from datetime import date

from fundfit import dates
from fundfit.graph import review_items
from fundfit.injection import find_instructions
from fundfit.readiness import missing_facts
from fundfit.schemas import Decision, Draft, FounderProfile, Requirement, Verdict
from fundfit.ui_helpers import insight_text, requirement_labels

from .schemas import (
    BudgetOut,
    CostModelOut,
    CostOut,
    DecisionOut,
    DraftOut,
    FactOut,
    ItemOut,
    JobInfo,
    KeyDateOut,
    MetricOut,
    MissingFactOut,
    RejectedOut,
    ReqOut,
    SampleInfo,
    SegmentOut,
    SentenceOut,
    StateOut,
    SuspiciousOut,
    TraceRow,
    VerdictOut,
)
from .sessions import Session

# Same wording as the Streamlit app (its dict is in app.py, which cannot be imported).
INSTRUCTION = "looks like an instruction to an AI"
INSTRUCTION_WARNING = "look like instructions to an AI"
TRACE_COLUMNS = ("ts", "step", "provider", "model", "latency_s", "prompt_tokens",
                 "completion_tokens", "cache_hit", "error")  # fmt: skip


def req_out(r: Requirement) -> ReqOut:
    return ReqOut(
        **r.model_dump(),
        informative=r.informative,
        labels=requirement_labels(r),
    )


def segments(text: str, reqs: list[Requirement]) -> list[SegmentOut]:
    """The call text cut into plain pieces and highlighted quotes. Same cutting as
    ``ui_helpers.highlight_html``: overlapping quotes are trimmed so none is lost or doubled."""
    out: list[SegmentOut] = []
    pos = 0
    for r in sorted(reqs, key=lambda r: (r.start, r.end)):
        start = max(r.start, pos)
        if start >= r.end or r.end > len(text):
            continue
        if start > pos:
            out.append(SegmentOut(text=text[pos:start]))
        label = f"{r.id}, {r.kind}, " + (
            "two models agree" if r.confidence == "high" else "to confirm"
        )
        if r.soft:
            label += ", preference"
        out.append(
            SegmentOut(
                text=text[start : r.end],
                requirement_id=r.id,
                label=label,
                confidence=r.confidence,
                soft=r.soft,
            )
        )
        pos = r.end
    if pos < len(text):
        out.append(SegmentOut(text=text[pos:]))
    return out


def metrics(v: dict, reqs: list[Requirement]) -> list[MetricOut]:
    unknown = sum(x["status"] == "unknown" for x in v.get("verdicts", []))
    compared = sum(not r.informative for r in reqs)
    agreed = sum(r.confidence == "high" for r in reqs)
    rejected = len(v.get("rejected", []))
    return [
        MetricOut(
            label="Requirements found", value=len(reqs), hint=f"{compared} compared with your facts"
        ),
        MetricOut(
            label="Agreed by both models",
            value=agreed,
            hint=f"{len(reqs) - agreed} found by one model",
        ),
        MetricOut(
            label="Quotes verified",
            value=len(reqs),
            hint=f"found word for word in the call; {rejected} not found, dropped",
        ),
        MetricOut(label="Unknown verdicts", value=unknown, hint=f"of {compared} compared"),
    ]


def key_date_out(k: dates.KeyDate, now: date) -> KeyDateOut:
    return KeyDateOut(
        requirement_id=k.requirement_id,
        quote=k.quote,
        deadline=k.deadline,
        start=k.start.isoformat(),
        end=k.end.isoformat() if k.end else None,
        recurring=k.recurring,
        words=dates.date_words(k),
        days_label=dates.days_label(k.start, k.end, now),
        days=(k.start - now).days,
        upcoming=(k.end or k.start) >= now,
    )


def cost(s: Session) -> CostOut:
    trace = s.job.trace if s.busy and s.job and s.job.trace else s.trace
    counters = trace.summary() if trace else {}
    per_model: dict[tuple[str, str], list[int]] = {}
    for e in trace.events if trace else []:
        if e.get("provider"):
            row = per_model.setdefault((e["provider"], e["model"]), [0, 0])
            row[1 if e.get("cache_hit") else 0] += 1
    elapsed = s.elapsed_s
    if s.busy and s.job:
        elapsed += time.monotonic() - s.job.started
    budget = None
    if s.budget is not None:
        budget = BudgetOut(
            max_calls=s.budget.max_calls, used=s.budget.used, remaining=s.budget.remaining
        )
    return CostOut(
        calls=counters.get("calls", 0),
        prompt_tokens=counters.get("prompt_tokens", 0),
        completion_tokens=counters.get("completion_tokens", 0),
        total_tokens=counters.get("total_tokens", 0),
        cache_hits=counters.get("cache_hits", 0),
        errors=counters.get("errors", 0),
        models=[
            CostModelOut(provider=p, model=m, calls=c[0], cache_hits=c[1])
            for (p, m), c in sorted(per_model.items())
        ],
        elapsed_s=None if s.sample else round(elapsed, 1),
        sample=s.sample is not None,
        budget=budget,
    )


def trace_rows(s: Session) -> list[TraceRow]:
    trace = s.trace
    return [
        TraceRow(**{c: e.get(c) for c in TRACE_COLUMNS}) for e in (trace.events if trace else [])
    ]


def build_state(s: Session, now: date | None = None) -> StateOut:
    now = now or dates.today()
    v = dict(s.snap.values) if s.snap else {}
    pending = s.snap.pending if s.snap else None
    reqs = [Requirement.model_validate(r) for r in v.get("requirements", [])]
    verdicts = [Verdict.model_validate(x) for x in v.get("verdicts", [])]
    if s.busy:
        phase = "running"
    elif s.snap is None:
        phase = "empty"
    elif pending and pending.get("checkpoint") == 1:
        phase = "checkpoint1"
    elif pending and pending.get("checkpoint") == 2:
        phase = "checkpoint2"
    else:
        phase = "finished"

    facts = FounderProfile.model_validate(v["profile"]).fact_table() if v.get("profile") else []
    found = dates.key_dates(reqs, now)
    # Sample mode keeps the stored drafts in the run from the start: they are shown only after
    # the founder said "apply" (checkpoint 2) and never after "do not apply".
    show_drafts = phase == "checkpoint2" or (phase == "finished" and v.get("status") == "done")
    drafts = [Draft.model_validate(d) for d in v.get("drafts", [])] if show_drafts else []
    decisions = [Decision.model_validate(d) for d in v.get("decisions", [])]
    rejected = [r for r in v.get("rejected", []) if not r["reason"].startswith(INSTRUCTION)]
    warnings = [
        w for w in v.get("extraction", {}).get("warnings", []) if INSTRUCTION_WARNING not in w
    ]
    suspicious = find_instructions(s.call_text) if s.snap else []
    job = s.job
    return StateOut(
        phase=phase,
        status=v.get("status") if phase == "finished" else None,
        call_name=v.get("call_name") or s.call_name,
        call_url=v.get("call_url") or s.call_url,
        call_characters=len(s.call_text),
        sample=SampleInfo(**s.sample) if s.sample else None,
        job=JobInfo(
            job_id=job.id,
            kind=job.kind,
            state=job.state,
            error=job.error,
            offer_examples=job.offer_examples,
        )
        if job
        else None,
        requirements=[req_out(r) for r in reqs],
        informative=[req_out(r) for r in reqs if r.informative],
        rejected=[RejectedOut(**r) for r in rejected],
        warnings=warnings,
        suspicious=[SuspiciousOut(**x.model_dump()) for x in suspicious],
        segments=segments(s.call_text, reqs) if reqs else [],
        metrics=metrics(v, reqs) if reqs else [],
        summary=insight_text(v) if reqs else "",
        facts=[FactOut(id=f.id, text=f.text) for f in facts],
        items=[
            ItemOut(
                requirement=req_out(Requirement.model_validate(i["requirement"])),
                verdict=VerdictOut(**i["verdict"]),
            )
            for i in review_items(v.get("requirements", []), v.get("verdicts", []))
        ],
        match_warnings=list(v.get("match_warnings", [])),
        key_dates=[key_date_out(k, now) for k in found],
        questions=[MissingFactOut(**m.model_dump()) for m in missing_facts(reqs, verdicts)],
        drafts=[
            DraftOut(
                index=i,
                question=d.question,
                status=d.status,
                flags=d.flags,
                sentences=[
                    SentenceOut(
                        text=x.text,
                        fact_ids=x.fact_ids,
                        unsupported=x.unsupported,
                        issues=x.issues,
                        edited=x.edited,
                        is_gap=x.is_gap,
                    )
                    for x in d.sentences
                ],
            )
            for i, d in enumerate(drafts)
        ],
        draft_warnings=list(v.get("draft_warnings", [])) if show_drafts else [],
        decisions=[
            DecisionOut(
                timestamp=d.timestamp.isoformat()[:19].replace("T", " "),
                checkpoint=d.checkpoint,
                choice=d.choice,
                note=d.note,
                subject=d.subject,
            )
            for d in decisions
        ],
        export_markdown=v.get("export_markdown"),
        checklist_available=v.get("status") == "stopped",
        ics_available=any(k.upcoming for k in map(lambda k: key_date_out(k, now), found)),
        cost=cost(s),
    )
