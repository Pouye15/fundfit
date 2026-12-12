"""Pydantic models shared by the whole pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

RequirementKind = Literal["eligibility", "knockout", "document", "criterion", "deadline"]
Confidence = Literal["high", "medium"]
INFORMATIVE_KINDS = ("deadline",)  # displayed as "informative", not matched with facts
VerdictStatus = Literal["met", "not_met", "unknown"]

FACT_ID_PATTERN = r"^F[0-9]+$"


class RawRequirement(BaseModel):
    """A requirement as returned by a model, before the quote is checked."""

    kind: RequirementKind
    text: str = Field(min_length=1, description="Short paraphrase of the requirement")
    quote: str = Field(min_length=1, description="Exact words copied from the call")
    soft: bool = Field(
        default=False,
        description="True for a preference or wish (ideally, preferably, should), "
        "false for an obligation (must, required, only)",
    )


class ExtractionOutput(BaseModel):
    """Schema every extraction model must answer with."""

    requirements: list[RawRequirement]


class Requirement(BaseModel):
    """A requirement whose quote was found in the call text."""

    id: str
    kind: RequirementKind
    text: str
    quote: str
    start: int = Field(ge=0, description="Character offset of the quote in the call text")
    end: int = Field(gt=0)
    found_by: list[str] = Field(min_length=1, description="Models that found it")
    confidence: Confidence
    approx: bool = Field(default=False, description="Quote matched only approximately")
    soft: bool = Field(default=False, description="A preference, not a knockout")

    @property
    def informative(self) -> bool:
        """Shown to the human but never compared with the founder's facts."""
        return self.kind in INFORMATIVE_KINDS


class RejectedRequirement(BaseModel):
    """A requirement dropped because its quote could not be located."""

    kind: RequirementKind
    text: str
    quote: str
    found_by: list[str]
    reason: str


class Fact(BaseModel):
    id: str = Field(pattern=FACT_ID_PATTERN)
    text: str = Field(min_length=1)


class FounderProfile(BaseModel):
    """Fictional founder: a few typed fields plus free facts."""

    name: str = ""
    country: str | None = None
    legal_status: str | None = None
    company_age_months: int | None = Field(default=None, ge=0)
    sector: str | None = None
    stage: str | None = None
    team_size: int | None = Field(default=None, ge=0)
    facts: list[Fact] = Field(default_factory=list)

    def fact_table(self) -> list[Fact]:
        """Every fact a model may cite: the free facts, then the typed fields as facts.

        Typed fields get ids that follow the highest free fact id, so a model can cite
        "Country: Senegal" like any other fact and every citation is a fact id.
        """
        table = list(self.facts)
        next_id = max((int(f.id[1:]) for f in table), default=0) + 1
        typed = [
            ("Country", self.country),
            ("Legal status", self.legal_status),
            ("Company age", None if self.company_age_months is None else _months(self)),
            ("Sector", self.sector),
            ("Stage", self.stage),
            ("Team size", None if self.team_size is None else _people(self.team_size)),
        ]
        for label, value in typed:
            if value not in (None, ""):
                table.append(Fact(id=f"F{next_id}", text=f"{label}: {value}"))
                next_id += 1
        return table

    def fact_ids(self) -> set[str]:
        return {f.id for f in self.fact_table()}


def _people(n: int) -> str:
    return f"{n} person" if n == 1 else f"{n} people"


def _months(profile: FounderProfile) -> str:
    n = profile.company_age_months or 0
    return f"{n} month{'s' if n != 1 else ''}"


class RawVerdict(BaseModel):
    """A verdict as returned by a model, before the hard rules are applied."""

    requirement_id: str
    status: VerdictStatus
    fact_ids: list[str] = Field(default_factory=list)
    reason: str = ""


class MatchOutput(BaseModel):
    """Schema the matching model must answer with."""

    verdicts: list[RawVerdict]


class Verdict(RawVerdict):
    forced: bool = Field(default=False, description="Forced to unknown by a hard rule")


GAP_PREFIX = "[MISSING:"


class RawSentence(BaseModel):
    text: str = Field(min_length=1)
    fact_ids: list[str] = Field(default_factory=list)


class DraftOutput(BaseModel):
    """Schema the drafting model must answer with."""

    sentences: list[RawSentence]


class DraftSentence(RawSentence):
    unsupported: bool = False
    issues: list[str] = Field(default_factory=list)
    edited: bool = Field(default=False, description="Written or changed by the human")

    @property
    def is_gap(self) -> bool:
        return self.text.lstrip().startswith(GAP_PREFIX)


DraftStatus = Literal["pending", "approved", "edited", "rejected"]


class Draft(BaseModel):
    question: str
    status: DraftStatus = "pending"
    text: str = ""
    sentences: list[DraftSentence] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list, description="Unsupported claims")


class Decision(BaseModel):
    """A human decision at a checkpoint. Every decision is stored."""

    checkpoint: Literal[1, 2]
    choice: str
    note: str = ""
    subject: str = Field(default="", description="What was decided on (a question, a call)")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
