"""Missing-fact questions, checklist and the export sections built from them (no model)."""

from __future__ import annotations

from fundfit.export import render_markdown
from fundfit.readiness import answers_to_facts, checklist, missing_facts
from fundfit.schemas import Decision, Requirement, Verdict


def req(i, kind="eligibility", text=None, soft=False):
    return Requirement(
        id=f"R{i}",
        kind=kind,
        text=text or f"text {i}",
        quote=f"quote {i}",
        start=0,
        end=5,
        found_by=["a:m"],
        confidence="high",
        soft=soft,
    )


def verdict(i, status, facts=()):
    return Verdict(requirement_id=f"R{i}", status=status, fact_ids=list(facts))


REQS = [
    req(1, "criterion", "the team has built a product before"),
    req(2, "knockout", "registered in Kenya"),
    req(3, "document", "a pitch deck"),
    req(4, "deadline", "apply before 1 March"),
    req(5, "eligibility", "company younger than 5 years"),
    req(6, "knockout", "revenue under 1M USD"),
]
VERDICTS = [
    verdict(1, "unknown"),
    verdict(2, "unknown"),
    verdict(3, "met", ["F2"]),
    verdict(5, "not_met", ["F1"]),
    verdict(6, "not_met", ["F4"]),
]


def test_one_question_per_unknown_knockouts_first():
    qs = missing_facts(REQS, VERDICTS)
    assert [q.requirement_id for q in qs] == ["R2", "R1"]
    assert qs[0].knockout and qs[0].question == "Do you meet this condition? Registered in Kenya."
    assert qs[1].question.startswith("What fact shows this about your company?")
    assert qs[1].quote == "quote 1"


def test_dates_are_never_questions_and_no_verdict_counts_as_unknown():
    qs = missing_facts([req(1, "deadline"), req(2, "document")], [])
    assert [q.requirement_id for q in qs] == ["R2"]
    assert qs[0].question.startswith("Can you provide this?")


def test_checklist_sorts_without_advice():
    c = checklist(REQS, VERDICTS)
    assert c.blocking == ["R6"]
    assert c.not_met == ["R5"]
    assert c.to_answer == ["R1", "R2"]
    assert c.documents == ["R3"]
    assert c.met == ["R3"]
    assert c.dates == ["R4"]


def test_answers_become_new_fact_lines():
    assert answers_to_facts("We are in Dakar.\n", ["", " Registered  in Kenya ", "  "]) == (
        "We are in Dakar.\nRegistered in Kenya"
    )
    assert answers_to_facts("", ["One"]) == "One"


def test_export_has_checklist_and_evidence_table_even_without_drafts():
    md = render_markdown(
        call_name="Demo call",
        call_url="",
        requirements=REQS,
        verdicts=VERDICTS,
        drafts=[],
        decisions=[Decision(checkpoint=1, choice="stop", note="Not a fit.")],
    )
    assert "## Before applying: checklist" in md
    assert "- R6: quote 6" in md
    assert "- R2 (knockout): Do you meet this condition? Registered in Kenya." in md
    assert "## Requirements and evidence" in md
    assert "| R3 | document | quote 3 | met | F2 |" in md
    assert "| R4 | deadline | quote 4 | informative |  |" in md
    assert md.index("## Requirements and evidence") < md.index("## Decision log")
    assert "Not a fit." in md
