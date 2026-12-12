import pytest
from pydantic import ValidationError

from fundfit.schemas import (
    Decision,
    ExtractionOutput,
    Fact,
    FounderProfile,
    Requirement,
    Verdict,
)


def test_fact_id_format():
    assert Fact(id="F1", text="We have 3 employees").id == "F1"
    with pytest.raises(ValidationError):
        Fact(id="1", text="x")
    with pytest.raises(ValidationError):
        Fact(id="F", text="x")


def test_requirement_kind_and_confidence_are_closed_sets():
    base = dict(id="R1", text="t", quote="q", start=0, end=1, found_by=["a"])
    assert Requirement(kind="knockout", confidence="high", **base)
    with pytest.raises(ValidationError):
        Requirement(kind="other", confidence="high", **base)
    with pytest.raises(ValidationError):
        Requirement(kind="knockout", confidence="low", **base)


def test_requirement_needs_a_finder():
    with pytest.raises(ValidationError):
        Requirement(
            id="R1",
            kind="criterion",
            text="t",
            quote="q",
            start=0,
            end=1,
            found_by=[],
            confidence="medium",
        )


def test_verdict_status_is_closed():
    assert Verdict(requirement_id="R1", status="unknown").fact_ids == []
    with pytest.raises(ValidationError):
        Verdict(requirement_id="R1", status="maybe")


def test_decision_checkpoint_and_timestamp():
    d = Decision(checkpoint=1, choice="apply", note="fits")
    assert d.timestamp.tzinfo is not None
    with pytest.raises(ValidationError):
        Decision(checkpoint=3, choice="apply")


def test_fact_table_adds_typed_fields_after_the_free_facts():
    p = FounderProfile(
        country="Senegal",
        company_age_months=14,
        team_size=1,
        facts=[Fact(id="F1", text="a"), Fact(id="F2", text="b")],
    )
    table = {f.id: f.text for f in p.fact_table()}
    assert table == {
        "F1": "a",
        "F2": "b",
        "F3": "Country: Senegal",
        "F4": "Company age: 14 months",
        "F5": "Team size: 1 person",
    }
    assert p.fact_ids() == set(table)


def test_fact_table_without_free_facts_or_typed_fields():
    assert FounderProfile().fact_table() == []
    assert [f.id for f in FounderProfile(sector="Fintech").fact_table()] == ["F1"]


def test_extraction_output_rejects_empty_quote():
    with pytest.raises(ValidationError):
        ExtractionOutput.model_validate(
            {"requirements": [{"kind": "criterion", "text": "t", "quote": ""}]}
        )
