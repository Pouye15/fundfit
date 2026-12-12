import json

import pytest

from fundfit.checks import check_draft
from fundfit.draft import DEFAULT_QUESTIONS, draft_answers
from fundfit.providers.base import CallBudget, Services
from fundfit.providers.errors import CallLimitReached, ServerError
from fundfit.providers.fake import FakeProvider
from fundfit.schemas import Fact, FounderProfile

PROFILE = FounderProfile(
    country="Senegal",
    facts=[
        Fact(id="F1", text="We build a mobile payments app for market traders in Dakar."),
        Fact(id="F2", text="We have 350 paying merchants."),
    ],
)


def reply(*sentences):
    return json.dumps({"sentences": [{"text": t, "fact_ids": f} for t, f in sentences]})


def test_draft_keeps_sentences_with_their_fact_ids():
    two = reply(("We build a payments app.", ["F1"]), ("We have 350 merchants.", ["F2", "F2"]))
    chat = FakeProvider(script=[two])
    res = draft_answers(["What does your company do?"], PROFILE, chat)
    (draft,) = res.drafts
    assert draft.question == "What does your company do?"
    assert [s.fact_ids for s in draft.sentences] == [["F1"], ["F2"]]  # repeated ids removed
    assert draft.text == "We build a payments app. We have 350 merchants."
    assert res.calls == 1


def test_prompt_has_the_question_and_every_fact_with_its_id():
    chat = FakeProvider(script=[reply(("x", ["F1"]))])
    draft_answers(["Who is on your team?"], PROFILE, chat)
    user = chat.calls[0][-1]["content"]
    assert "Who is on your team?" in user
    assert "F1: We build a mobile payments app" in user and "F3: Country: Senegal" in user
    assert "[MISSING:" in user  # the model is told how to write a gap


def test_missing_information_is_a_marked_gap_and_passes_the_check():
    chat = FakeProvider(script=[reply(("[MISSING: monthly revenue of the last 6 months]", []))])
    (draft,) = draft_answers(["What traction do you have?"], PROFILE, chat).drafts
    assert draft.sentences[0].is_gap
    assert check_draft(draft, PROFILE.fact_table()).flags == []


def test_one_call_per_question():
    chat = FakeProvider(script=[reply(("a", ["F1"]))] * 5)
    res = draft_answers(DEFAULT_QUESTIONS, PROFILE, chat)
    assert len(res.drafts) == 5 and len(chat.calls) == 5


def test_a_failed_question_becomes_a_gap_and_the_others_continue():
    chat = FakeProvider(script=[ServerError("down"), reply(("We build a payments app.", ["F1"]))])
    res = draft_answers(["Q1?", "Q2?"], PROFILE, chat)
    assert res.drafts[0].sentences[0].is_gap and "could not be reached" in res.drafts[0].text
    assert not res.drafts[1].sentences[0].is_gap
    assert len(res.warnings) == 1


def test_empty_model_answer_becomes_a_gap():
    chat = FakeProvider(script=[json.dumps({"sentences": []})])
    (draft,) = draft_answers(["Q?"], PROFILE, chat).drafts
    assert draft.sentences[0].is_gap


def test_no_facts_means_gaps_and_no_model_call():
    chat = FakeProvider(script=[])
    res = draft_answers(["Q1?", "Q2?"], FounderProfile(), chat)
    assert chat.calls == [] and all(d.sentences[0].is_gap for d in res.drafts)


def test_invented_number_in_a_draft_is_caught_by_the_check():
    chat = FakeProvider(script=[reply(("We have 3,500 paying merchants.", ["F2"]))])
    (draft,) = draft_answers(["What traction do you have?"], PROFILE, chat).drafts
    checked = check_draft(draft, PROFILE.fact_table())
    assert checked.sentences[0].unsupported
    assert "number '3500'" in checked.flags[0]


def test_malformed_json_is_repaired():
    chat = FakeProvider(script=["Sure!", reply(("We build a payments app.", ["F1"]))])
    (draft,) = draft_answers(["Q?"], PROFILE, chat).drafts
    assert draft.sentences[0].fact_ids == ["F1"] and len(chat.calls) == 2


def test_session_call_limit_is_not_swallowed():
    chat = FakeProvider(script=[reply(("a", ["F1"]))], services=Services(budget=CallBudget(0)))
    with pytest.raises(CallLimitReached):
        draft_answers(["Q?"], PROFILE, chat)
