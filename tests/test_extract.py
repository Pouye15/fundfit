import json
from pathlib import Path

import pytest

from fundfit.extract import extract_requirements, split_text
from fundfit.providers.base import CallBudget, Services
from fundfit.providers.chain import FallbackChain
from fundfit.providers.errors import CallLimitReached, ServerError
from fundfit.providers.fake import FakeProvider

CALL = (
    "Eligibility\n"
    "Applicants must be registered companies in an African country.\n"
    "Founders must be at least 18 years old.\n"
    "Startups with more than 50 employees are not eligible.\n"
    "Applications close on March 18, 2026.\n"
    "Please provide a pitch deck of at most 10 slides.\n"
)

Q_REG = "Applicants must be registered companies in an African country."
Q_AGE = "Founders must be at least 18 years old."
Q_SIZE = "Startups with more than 50 employees are not eligible."
Q_DATE = "Applications close on March 18, 2026."
Q_DECK = "Please provide a pitch deck of at most 10 slides."


def reply(*items):
    """Model reply: items are (kind, quote) pairs."""
    return json.dumps(
        {"requirements": [{"kind": k, "text": f"about: {q[:20]}", "quote": q} for k, q in items]}
    )


def two_models(a_script, b_script):
    a = FakeProvider("groq", "model-a", script=a_script)
    b = FakeProvider("openrouter", "model-b", script=b_script)
    return a, b


def by_quote(result, quote):
    return next(r for r in result.requirements if r.quote == quote)


def test_agreement_gives_high_confidence_and_exact_spans():
    a, b = two_models(
        [reply(("eligibility", Q_REG), ("deadline", Q_DATE))],
        [reply(("eligibility", Q_REG), ("deadline", Q_DATE))],
    )
    res = extract_requirements(CALL, [a, b])
    assert [r.id for r in res.requirements] == ["R1", "R2"]
    reg = by_quote(res, Q_REG)
    assert reg.confidence == "high" and reg.found_by == ["groq:model-a", "openrouter:model-b"]
    assert CALL[reg.start : reg.end] == Q_REG and not reg.approx
    assert res.warnings == [] and res.rejected == []


def test_found_by_one_model_is_medium():
    a, b = two_models(
        [reply(("eligibility", Q_REG), ("criterion", Q_DECK))], [reply(("eligibility", Q_REG))]
    )
    res = extract_requirements(CALL, [a, b])
    assert by_quote(res, Q_REG).confidence == "high"
    deck = by_quote(res, Q_DECK)
    assert deck.confidence == "medium" and deck.found_by == ["groq:model-a"]


def test_invented_quote_is_rejected_with_reason_and_never_a_requirement():
    fake = "Founders must be younger than 30 and live in Kenya."
    a, b = two_models([reply(("knockout", fake), ("eligibility", Q_REG))], [reply()])
    res = extract_requirements(CALL, [a, b])
    assert [r.quote for r in res.requirements] == [Q_REG]
    (rej,) = res.rejected
    assert rej.quote == fake and rej.found_by == ["groq:model-a"] and "not found" in rej.reason
    assert res.stats["groq:model-a"].proposed == 2 and res.stats["groq:model-a"].rejected == 1


def test_same_invented_quote_from_two_models_is_listed_once():
    fake = "Founders must be younger than 30 and live in Kenya."
    a, b = two_models([reply(("knockout", fake))], [reply(("knockout", fake))])
    res = extract_requirements(CALL, [a, b])
    assert len(res.rejected) == 1 and len(res.rejected[0].found_by) == 2


def test_quote_with_small_typo_is_kept_and_marked_approx():
    typo = "Applicants must be registered companies in an Africn country."
    a, b = two_models([reply(("eligibility", typo))], [reply(("eligibility", Q_REG))])
    res = extract_requirements(CALL, [a, b])
    (req,) = res.requirements
    assert req.confidence == "high" and not req.approx  # the exact location wins
    assert req.quote == Q_REG
    a, b = two_models([reply(("eligibility", typo))], [reply()])
    (req,) = extract_requirements(CALL, [a, b]).requirements
    assert req.approx and req.quote == Q_REG and req.confidence == "medium"


def test_quote_returned_is_the_call_text_not_the_model_text():
    shouted = "APPLICANTS MUST BE REGISTERED   COMPANIES IN AN AFRICAN COUNTRY."
    a, b = two_models([reply(("eligibility", shouted))], [reply()])
    (req,) = extract_requirements(CALL, [a, b]).requirements
    assert req.quote == Q_REG and not req.approx


def test_overlapping_spans_are_the_same_requirement():
    clause = "Founders must be at least 18 years old"  # one model drops the final dot
    longer = Q_AGE
    a, b = two_models([reply(("eligibility", clause))], [reply(("eligibility", longer))])
    res = extract_requirements(CALL, [a, b])
    assert len(res.requirements) == 1 and res.requirements[0].confidence == "high"


def test_different_requirements_are_not_merged():
    a, b = two_models([reply(("eligibility", Q_AGE))], [reply(("knockout", Q_SIZE))])
    res = extract_requirements(CALL, [a, b])
    assert len(res.requirements) == 2
    assert {r.confidence for r in res.requirements} == {"medium"}


def test_kind_disagreement_keeps_knockout():
    a, b = two_models([reply(("eligibility", Q_SIZE))], [reply(("knockout", Q_SIZE))])
    (req,) = extract_requirements(CALL, [a, b]).requirements
    assert req.kind == "knockout"


def test_requirements_are_ordered_by_position_in_the_call():
    a, b = two_models(
        [reply(("criterion", Q_DECK), ("deadline", Q_DATE), ("eligibility", Q_REG))], [reply()]
    )
    res = extract_requirements(CALL, [a, b])
    assert [r.quote for r in res.requirements] == [Q_REG, Q_DATE, Q_DECK]
    assert [r.id for r in res.requirements] == ["R1", "R2", "R3"]


def test_duplicates_from_the_same_model_do_not_make_it_high():
    a, b = two_models([reply(("eligibility", Q_REG), ("eligibility", Q_REG))], [reply()])
    (req,) = extract_requirements(CALL, [a, b]).requirements
    assert req.found_by == ["groq:model-a"] and req.confidence == "medium"


def test_same_model_answering_twice_is_not_agreement():
    # Both chains fell back on the same model: that is one opinion, not two.
    a = FakeProvider("groq", "same", script=[reply(("eligibility", Q_REG))])
    b = FakeProvider("groq", "same", script=[reply(("eligibility", Q_REG))])
    res = extract_requirements(CALL, [a, b])
    assert res.requirements[0].confidence == "medium"
    assert any("Fewer than two" in w for w in res.warnings)


def test_a_failing_model_is_skipped_with_a_warning():
    dead = FallbackChain(
        [FakeProvider("groq", "a", script=[ServerError("500"), ServerError("500")])],
        sleep=lambda s: None,
    )
    ok = FakeProvider("openrouter", "b", script=[reply(("eligibility", Q_REG))])
    res = extract_requirements(CALL, [dead, ok])
    assert res.requirements[0].confidence == "medium"
    assert any("did not answer" in w for w in res.warnings)


def test_no_model_answering_is_an_error_not_an_empty_list():
    """A used-up quota must not look like a call with no requirement."""
    from fundfit.providers.errors import AllProvidersFailed, RateLimited, quota_used_up

    quota = RateLimited("groq: HTTP 429: tokens per day (TPD)", 3600)
    dead = FallbackChain([FakeProvider("groq", "a", script=[quota])], sleep=lambda s: None)
    with pytest.raises(AllProvidersFailed) as info:
        extract_requirements(CALL, [dead])
    assert quota_used_up(info.value)


def test_fallback_answer_is_credited_to_the_model_that_answered():
    chain = FallbackChain(
        [
            FakeProvider("groq", "a", script=[ServerError("x"), ServerError("x")]),
            FakeProvider("openrouter", "b", script=[reply(("eligibility", Q_REG))]),
        ],
        sleep=lambda s: None,
    )
    (req,) = extract_requirements(CALL, [chain]).requirements
    assert req.found_by == ["openrouter:b"]


def test_malformed_json_is_repaired_before_extraction():
    a = FakeProvider("groq", "a", script=["Sure! here you go", reply(("eligibility", Q_REG))])
    b = FakeProvider("openrouter", "b", script=[reply(("eligibility", Q_REG))])
    res = extract_requirements(CALL, [a, b])
    assert res.requirements[0].confidence == "high" and len(a.calls) == 2


def test_session_call_limit_stops_extraction():
    services = Services(budget=CallBudget(0))
    a = FakeProvider("groq", "a", script=[reply()], services=services)
    with pytest.raises(CallLimitReached):
        extract_requirements(CALL, [a])


def test_prompt_contains_the_call_and_the_verbatim_rule():
    a, b = two_models([reply()], [reply()])
    extract_requirements(CALL, [a, b])
    user = a.calls[0][-1]["content"]
    assert Q_REG in user and "EXACTLY" in user
    assert a.calls[0][0]["role"] == "system"


def test_empty_call_text_is_an_error_and_no_requirement_is_fine():
    with pytest.raises(ValueError):
        extract_requirements("  \n", [FakeProvider()])
    a, b = two_models([reply()], [reply()])
    res = extract_requirements(CALL, [a, b])
    assert res.requirements == [] and res.calls == 2


def test_usage_is_counted():
    a, b = two_models([reply()], [reply()])
    res = extract_requirements(CALL, [a, b])
    assert (res.calls, res.prompt_tokens, res.completion_tokens) == (2, 200, 100)


def test_long_call_is_split_and_duplicates_across_chunks_merge():
    text = CALL + "\n" + ("Filler sentence about the programme. " * 3 + "\n") * 5 + Q_DATE + "\n"
    size = len(text) // 2
    n = len(split_text(text, size))
    assert n >= 2
    both = reply(("eligibility", Q_REG), ("deadline", Q_DATE))
    script = [reply(("eligibility", Q_REG))] + [both] * (n - 1)
    a = FakeProvider("groq", "a", script=script)
    res = extract_requirements(text, [a], max_chunk_chars=size)
    assert len(a.calls) == n
    assert len([r for r in res.requirements if r.quote == Q_REG]) == 1
    assert res.stats["groq:a"].proposed == 1 + 2 * (n - 1)


def test_split_text():
    assert split_text("short", 100) == ["short"]
    text = "\n".join(f"line number {i}" for i in range(40))
    chunks = split_text(text, 100)
    assert len(chunks) > 1 and all(len(c) <= 100 for c in chunks)
    assert "".join(chunks) == text
    huge = "word " * 100
    parts = split_text(huge, 60)
    assert all(len(p) <= 60 for p in parts) and "".join(parts) == huge


def test_real_sample_call_quotes_are_located():
    path = Path(__file__).resolve().parent.parent / "samples" / "calls"
    text = (path / "google_startups_africa.txt").read_text(encoding="utf-8")
    quotes = [
        "Startups demonstrating traction, ideally growth-stage startups",
        "Commitment from CTO and/or technical roles to participate and engage in required "
        "program sessions",
        "Applications Close",
        "equity-free for all participating startups",
        "Google’s programs",  # curly quote typed by a model, text has a straight or curly one
    ]
    a = FakeProvider("groq", "a", script=[reply(*[("criterion", q) for q in quotes])])
    res = extract_requirements(text, [a])
    assert res.stats["groq:a"].proposed == 5
    assert res.stats["groq:a"].located == 5
    for r in res.requirements:
        assert text[r.start : r.end] == r.quote


def test_list_marker_is_left_out_of_the_highlight():
    text = "Entry criteria\n- Startups demonstrating traction\n- Deeply technical team\n"
    items = [("eligibility", "- Startups demonstrating traction"), ("criterion", "Deeply")]
    a = FakeProvider("groq", "a", script=[reply(*items)])
    res = extract_requirements(text, [a])
    assert [r.quote for r in res.requirements] == ["Startups demonstrating traction", "Deeply"]
    assert all(text[r.start : r.end] == r.quote for r in res.requirements)


def reply_soft(*items):
    """Items are (kind, quote, soft)."""
    return json.dumps(
        {
            "requirements": [
                {"kind": k, "text": "t", "quote": q, "soft": soft} for k, q, soft in items
            ]
        }
    )


def test_soft_flag_is_kept_and_defaults_to_false():
    a = FakeProvider("groq", "a", script=[reply(("eligibility", Q_REG))])  # no "soft" key at all
    assert extract_requirements(CALL, [a]).requirements[0].soft is False
    a = FakeProvider("groq", "a", script=[reply_soft(("criterion", Q_DECK, True))])
    assert extract_requirements(CALL, [a]).requirements[0].soft is True


def test_a_requirement_is_soft_only_if_every_finder_says_so():
    a, b = two_models(
        [reply_soft(("criterion", Q_DECK, True), ("criterion", Q_AGE, True))],
        [reply_soft(("criterion", Q_DECK, True), ("criterion", Q_AGE, False))],
    )
    res = extract_requirements(CALL, [a, b])
    assert by_quote(res, Q_DECK).soft is True
    assert by_quote(res, Q_AGE).soft is False  # when in doubt, the stricter reading


def test_a_knockout_is_never_soft():
    a, b = two_models([reply_soft(("knockout", Q_SIZE, True))], [reply()])
    (req,) = extract_requirements(CALL, [a, b]).requirements
    assert req.kind == "knockout" and req.soft is False


def test_prompt_explains_the_soft_flag():
    a, b = two_models([reply()], [reply()])
    extract_requirements(CALL, [a, b])
    assert '"soft"' in a.calls[0][-1]["content"] and "preferably" in a.calls[0][-1]["content"]
