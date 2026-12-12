import json

import pytest

from fundfit.match import apply_hard_rules, build_messages, match_requirements, sort_for_review
from fundfit.providers.base import CallBudget, Services
from fundfit.providers.errors import CallLimitReached, ServerError
from fundfit.providers.fake import FakeProvider
from fundfit.providers.limiter import RateLimiter, Window
from fundfit.schemas import Fact, FounderProfile, RawVerdict, Requirement

PROFILE = FounderProfile(
    country="Senegal",
    facts=[Fact(id="F1", text="We are a registered company in Dakar."), Fact(id="F2", text="x")],
)  # typed field "Country: Senegal" becomes F3


def req(i, kind="eligibility", start=0):
    return Requirement(
        id=f"R{i}",
        kind=kind,
        text=f"text {i}",
        quote=f"quote {i}",
        start=start,
        end=start + 5,
        found_by=["a:m"],
        confidence="high",
    )


def reply(*verdicts):
    return json.dumps(
        {
            "verdicts": [
                {"requirement_id": r, "status": s, "fact_ids": f, "reason": why}
                for r, s, f, why in verdicts
            ]
        }
    )


def by_id(result):
    return {v.requirement_id: v for v in result.verdicts}


def test_valid_verdicts_are_kept():
    chat = FakeProvider(script=[reply(("R1", "met", ["F1"], "Registered in Dakar."))])
    res = match_requirements([req(1)], PROFILE, chat)
    v = by_id(res)["R1"]
    assert (v.status, v.fact_ids, v.forced) == ("met", ["F1"], False)


def test_no_fact_cited_forces_unknown():
    chat = FakeProvider(script=[reply(("R1", "met", [], "Looks fine."))])
    v = by_id(match_requirements([req(1)], PROFILE, chat))["R1"]
    assert v.status == "unknown" and v.forced and v.fact_ids == []
    assert "No fact was cited" in v.reason


def test_invented_fact_id_forces_unknown():
    chat = FakeProvider(script=[reply(("R1", "not_met", ["F1", "F99"], "Too young."))])
    v = by_id(match_requirements([req(1)], PROFILE, chat))["R1"]
    assert v.status == "unknown" and v.forced and v.fact_ids == []
    assert "F99" in v.reason


def test_typed_field_facts_can_be_cited():
    chat = FakeProvider(script=[reply(("R1", "met", ["F3"], "Country is Senegal."))])
    assert by_id(match_requirements([req(1)], PROFILE, chat))["R1"].status == "met"


def test_honest_unknown_without_facts_is_not_marked_forced():
    chat = FakeProvider(script=[reply(("R1", "unknown", [], "No fact about revenue."))])
    v = by_id(match_requirements([req(1)], PROFILE, chat))["R1"]
    assert v.status == "unknown" and not v.forced


def test_missing_verdict_and_stray_verdicts():
    verdicts, warnings = apply_hard_rules(
        ["R1", "R2"],
        [
            RawVerdict(requirement_id="R1", status="met", fact_ids=["F1"]),
            RawVerdict(requirement_id="R1", status="not_met", fact_ids=["F1"]),
            RawVerdict(requirement_id="R9", status="met", fact_ids=["F1"]),
        ],
        {"F1"},
    )
    assert [(v.requirement_id, v.status) for v in verdicts] == [("R1", "met"), ("R2", "unknown")]
    assert verdicts[1].forced
    assert len(warnings) == 2


def test_repeated_fact_ids_are_deduplicated_in_order():
    verdicts, _ = apply_hard_rules(
        ["R1"],
        [RawVerdict(requirement_id="R1", status="met", fact_ids=["F2", "F1", "F2"])],
        {"F1", "F2"},
    )
    assert verdicts[0].fact_ids == ["F2", "F1"]


def test_knockouts_are_listed_first_then_call_order():
    reqs = [req(1), req(2, "knockout"), req(3), req(4, "knockout")]
    chat = FakeProvider(script=[reply(*[(f"R{i}", "unknown", [], "") for i in (1, 2, 3, 4)])])
    res = match_requirements(reqs, PROFILE, chat)
    assert [v.requirement_id for v in res.verdicts] == ["R2", "R4", "R1", "R3"]
    assert [v.requirement_id for v in sort_for_review(reqs, res.verdicts)][:2] == ["R2", "R4"]


def test_requirements_are_matched_in_batches():
    reqs = [req(i) for i in range(1, 6)]
    chat = FakeProvider(
        script=[
            reply(*[(f"R{i}", "unknown", [], "") for i in (1, 2)]),
            reply(*[(f"R{i}", "unknown", [], "") for i in (3, 4)]),
            reply(("R5", "unknown", [], "")),
        ]
    )
    res = match_requirements(reqs, PROFILE, chat, batch_size=2)
    assert len(chat.calls) == 3 and len(res.verdicts) == 5 and res.calls == 3


def test_prompt_lists_requirements_and_facts_with_ids():
    chat = FakeProvider(script=[reply(("R1", "unknown", [], ""))])
    match_requirements([req(1, "knockout")], PROFILE, chat)
    user = chat.calls[0][-1]["content"]
    assert 'R1 [knockout] "quote 1"' in user
    assert "F1: We are a registered company in Dakar." in user and "F3: Country: Senegal" in user


def test_no_facts_means_no_model_call():
    chat = FakeProvider(script=[])
    res = match_requirements([req(1), req(2, "knockout")], FounderProfile(), chat)
    assert chat.calls == [] and all(v.status == "unknown" for v in res.verdicts)
    assert res.verdicts[0].requirement_id == "R2"


def test_malformed_reply_is_repaired():
    good = reply(("R1", "met", ["F1"], "ok"))
    chat = FakeProvider(script=['{"verdicts": [{"requirement_id": "R1"}]}', good])
    assert by_id(match_requirements([req(1)], PROFILE, chat))["R1"].status == "met"
    assert len(chat.calls) == 2


def test_failed_batch_gives_unknown_not_a_crash():
    chat = FakeProvider(script=[ServerError("down")])
    res = match_requirements([req(1)], PROFILE, chat)
    assert by_id(res)["R1"].status == "unknown" and by_id(res)["R1"].forced
    assert res.warnings and "R1" in res.warnings[0]


def test_session_call_limit_is_not_swallowed():
    services = Services(budget=CallBudget(0))
    chat = FakeProvider(script=[reply(("R1", "met", ["F1"], ""))], services=services)
    with pytest.raises(CallLimitReached):
        match_requirements([req(1)], PROFILE, chat)


def test_matching_shares_limiter_and_cache_with_other_calls(tmp_path):
    """The same provider object (same limiter, same cache) serves every step."""
    from fundfit.providers.cache import DiskCache

    t = {"now": 0.0, "slept": []}

    def sleep(s):
        t["slept"].append(s)
        t["now"] += s

    limiter = RateLimiter([Window(60, max_tokens=8000)], clock=lambda: t["now"], sleep=sleep)
    services = Services(cache=DiskCache(tmp_path))
    ok = reply(("R1", "unknown", [], ""))
    tokens = (3000, 3000)
    chat = FakeProvider(script=[ok, ok, ok], limiter=limiter, services=services, tokens=tokens)
    match_requirements([req(1)], PROFILE, chat)  # uses 6,000 of the 8,000 tokens/minute
    other = FakeProvider(script=[ok], limiter=limiter, services=services, tokens=tokens)
    other.limiter = chat.limiter
    match_requirements([req(2)], PROFILE, other)  # does not fit in the same minute: waits
    assert t["slept"] and t["slept"][0] > 50
    # Same prompt again: served from the cache, no call, no wait.
    before = len(t["slept"])
    res = match_requirements([req(1)], PROFILE, chat)
    assert res.cache_hits == 1 and res.calls == 0 and len(t["slept"]) == before


def test_deadlines_are_informative_and_never_sent_to_the_model():
    reqs = [req(1), req(2, "deadline"), req(3)]
    chat = FakeProvider(script=[reply(("R1", "unknown", [], ""), ("R3", "unknown", [], ""))])
    res = match_requirements(reqs, PROFILE, chat)
    assert [v.requirement_id for v in res.verdicts] == ["R1", "R3"]  # no verdict for R2
    user = chat.calls[0][-1]["content"]
    assert "R2" not in user and "R1" in user and "R3" in user


def test_only_deadlines_means_no_model_call_and_no_verdict():
    chat = FakeProvider(script=[])
    res = match_requirements([req(1, "deadline")], PROFILE, chat)
    assert chat.calls == [] and res.verdicts == []


def test_deadlines_are_skipped_even_when_there_are_no_facts():
    res = match_requirements([req(1), req(2, "deadline")], FounderProfile(), FakeProvider())
    assert [v.requirement_id for v in res.verdicts] == ["R1"]


def test_preference_is_marked_in_the_prompt():
    soft = req(1).model_copy(update={"soft": True})
    chat = FakeProvider(script=[reply(("R1", "unknown", [], ""))])
    match_requirements([soft], PROFILE, chat)
    assert 'R1 [eligibility, preference] "quote 1"' in chat.calls[0][-1]["content"]


def test_the_matcher_is_told_what_a_bare_exclusion_quote_means():
    """'pre-revenue concepts' alone reads like a requirement: the negation must be passed on."""
    quote = "pre-revenue concepts"
    r = Requirement(
        id="R1", kind="knockout", text="Pre-revenue concepts are not eligible.", quote=quote,
        start=0, end=len(quote), confidence="high", found_by=["a:b"],
    )  # fmt: skip
    message = build_messages([r], [Fact(id="F1", text="We have monthly revenue.")])[1]["content"]
    assert "Pre-revenue concepts are not eligible." in message
    assert "NOT in the excluded" in message
