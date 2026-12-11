"""Pydantic models shared by the whole pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

RequirementKind = Literal["eligibility", "knockout", "document", "criterion", "deadline"]
Confidence = Literal["high", "medium"]
VerdictStatus = Literal["met", "not_met", "unknown"]

FACT_ID_PATTERN = r"^F[0-9]+$"


class RawRequirement(BaseModel):
    """A requirement as returned by a model, before the quote is checked."""

    kind: RequirementKind
    text: str = Field(min_length=1, description="Short paraphrase of the requirement")
    quote: str = Field(min_length=1, description="Exact words copied from the call")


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

    def fact_ids(self) -> set[str]:
        return {f.id for f in self.facts}


class Verdict(BaseModel):
    requirement_id: str
    status: VerdictStatus
    fact_ids: list[str] = Field(default_factory=list)
    reason: str = ""


class DraftSentence(BaseModel):
    text: str
    fact_ids: list[str] = Field(default_factory=list)


class Draft(BaseModel):
    question: str
    text: str = ""
    sentences: list[DraftSentence] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list, description="Unsupported claims")


class Decision(BaseModel):
    """A human decision at a checkpoint. Every decision is stored."""

    checkpoint: Literal[1, 2]
    choice: str
    note: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
