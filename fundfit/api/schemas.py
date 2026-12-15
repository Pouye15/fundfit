"""Request and response models of the web API.

They are also the source of the TypeScript types of the web interface (see
``scripts/export_openapi.py``). Dates are ISO strings; texts from a call are plain strings that
the interface must render as text, never as markup.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, SecretStr

Confidence = Literal["high", "medium"]
Phase = Literal["empty", "running", "checkpoint1", "checkpoint2", "finished"]


class Message(BaseModel):
    message: str


class SessionOut(BaseModel):
    id: str
    expires_in_s: int
    max_calls: int


class ConfigOut(BaseModel):
    banner: str
    steps: list[str]
    max_call_chars: int
    max_pdf_bytes: int
    max_calls: int
    hosted: bool
    live_available: bool = Field(description="A provider key is set on the server")
    providers: list[str] = Field(description="Providers that accept a visitor's own key")


class SampleOut(BaseModel):
    call: str
    founder: str
    label: str
    default: bool


class SamplesOut(BaseModel):
    samples: list[SampleOut]
    founders: list[str]


class ProfileForm(BaseModel):
    """The founder form: typed fields and one fact per line."""

    country: str | None = None
    legal_status: str | None = None
    company_age_months: int | None = Field(default=None, ge=0)
    sector: str | None = None
    stage: str | None = None
    team_size: int | None = Field(default=None, ge=0)
    facts_text: str = Field(default="", max_length=20_000)


class FactOut(BaseModel):
    id: str
    text: str


class FactsOut(BaseModel):
    facts: list[FactOut]


class CallTextIn(BaseModel):
    text: str = Field(max_length=500_000)
    name: str | None = Field(default=None, max_length=200)


class CallUrlIn(BaseModel):
    url: str = Field(max_length=2_000)
    name: str | None = Field(default=None, max_length=200)


class CallOut(BaseModel):
    name: str
    url: str
    characters: int
    too_long: bool
    preview: str
    max_chars: int


class SampleIn(BaseModel):
    call: str
    founder: str


class AnalyseIn(BaseModel):
    own_provider: str | None = None
    own_key: SecretStr | None = Field(default=None, description="Used for this run only")


class JobOut(BaseModel):
    job_id: str
    kind: Literal["analyse", "draft"]


class Checkpoint1In(BaseModel):
    choice: str | None = Field(default=None, description="apply or do_not_apply")
    note: str | None = None


class SentenceEdit(BaseModel):
    text: str
    fact_ids: list[str] = Field(default_factory=list)


class Checkpoint2Item(BaseModel):
    index: int
    action: str | None = Field(default=None, description="approve, edit or reject")
    note: str | None = None
    sentences: list[SentenceEdit] | None = None


class Checkpoint2In(BaseModel):
    answers: list[Checkpoint2Item]


class MissingFactsIn(BaseModel):
    answers: dict[str, str] = Field(description="Requirement id -> the founder's answer")


# ------------------------------------------------------------------------------- state


class ReqOut(BaseModel):
    id: str
    kind: str
    text: str
    quote: str
    start: int
    end: int
    found_by: list[str]
    confidence: Confidence
    approx: bool
    soft: bool
    informative: bool
    labels: list[str] = Field(description="Words shown next to the requirement")


class RejectedOut(BaseModel):
    kind: str
    text: str
    quote: str
    found_by: list[str]
    reason: str


class SuspiciousOut(BaseModel):
    sentence: str
    reason: str
    start: int
    end: int


class SegmentOut(BaseModel):
    """A piece of the call text; ``requirement_id`` is set when it is a highlighted quote."""

    text: str
    requirement_id: str | None = None
    label: str | None = None
    confidence: Confidence | None = None
    soft: bool = False


class MetricOut(BaseModel):
    label: str
    value: int
    hint: str


class VerdictOut(BaseModel):
    requirement_id: str
    status: Literal["met", "not_met", "unknown"]
    reason: str
    fact_ids: list[str]
    forced: bool


class ItemOut(BaseModel):
    requirement: ReqOut
    verdict: VerdictOut


class KeyDateOut(BaseModel):
    requirement_id: str
    quote: str
    deadline: bool
    start: str
    end: str | None
    recurring: bool
    words: str
    days_label: str
    days: int
    upcoming: bool


class MissingFactOut(BaseModel):
    requirement_id: str
    kind: str
    quote: str
    question: str
    knockout: bool
    soft: bool


class SentenceOut(BaseModel):
    text: str
    fact_ids: list[str]
    unsupported: bool
    issues: list[str]
    edited: bool
    is_gap: bool


class DraftOut(BaseModel):
    index: int
    question: str
    status: str
    sentences: list[SentenceOut]
    flags: list[str]


class DecisionOut(BaseModel):
    timestamp: str
    checkpoint: int
    choice: str
    note: str
    subject: str


class BudgetOut(BaseModel):
    max_calls: int
    used: int
    remaining: int


class CostModelOut(BaseModel):
    provider: str
    model: str
    calls: int
    cache_hits: int


class CostOut(BaseModel):
    """What this session used. The plans are free: a run costs 0 EUR while the limits hold."""

    calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cache_hits: int
    errors: int
    models: list[CostModelOut]
    elapsed_s: float | None = Field(
        description="Wall-clock time of the model steps; none in sample"
    )
    sample: bool
    free: bool = True
    budget: BudgetOut | None = None


class SampleInfo(BaseModel):
    generated: str
    models: list[str]


class JobInfo(BaseModel):
    job_id: str
    kind: Literal["analyse", "draft"]
    state: Literal["running", "done", "error"]
    error: str | None = None
    offer_examples: bool = False


class StateOut(BaseModel):
    phase: Phase
    status: str | None = Field(description="done or stopped once the run is finished")
    call_name: str
    call_url: str
    call_characters: int
    sample: SampleInfo | None
    job: JobInfo | None
    requirements: list[ReqOut]
    informative: list[ReqOut]
    rejected: list[RejectedOut]
    warnings: list[str]
    suspicious: list[SuspiciousOut]
    segments: list[SegmentOut]
    metrics: list[MetricOut]
    summary: str = Field(description="Counts only, written by code; it gives no advice")
    facts: list[FactOut]
    items: list[ItemOut] = Field(description="Verdicts, in the order of the matching step")
    match_warnings: list[str]
    key_dates: list[KeyDateOut]
    questions: list[MissingFactOut]
    drafts: list[DraftOut]
    draft_warnings: list[str]
    decisions: list[DecisionOut]
    export_markdown: str | None
    checklist_available: bool
    ics_available: bool
    cost: CostOut


class TraceRow(BaseModel):
    ts: str | None = None
    step: str | None = None
    provider: str | None = None
    model: str | None = None
    latency_s: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cache_hit: bool | None = None
    error: str | None = None


class TraceOut(BaseModel):
    """Metadata only: never a prompt, a call text or a founder fact."""

    cost: CostOut
    rows: list[TraceRow]
