"""Evaluation maths and forms, offline: fake results, no model call."""

import pytest
import yaml

from eval import metrics, report
from eval.gold import KINDS, check_gold, is_filled, quote_notes, template
from eval.report import build_report

TEXT = "Applicants must be registered in Kenya. Teams should ideally include a woman founder."


def req(rid, quote, **kw):
    start = TEXT.index(quote)
    base = {"id": rid, "kind": "eligibility", "soft": False, "start": start}
    return {**base, "end": start + len(quote), "quote": quote, **kw}


GOLD = [
    {"id": "G1", "quote": "Applicants must be registered in Kenya", "kind": "knockout"},
    {"id": "G2", "quote": "Teams should ideally include a woman founder", "kind": "eligibility"},
]


def test_gold_matching_is_one_to_one_and_tolerates_a_shorter_quote():
    found = [req("R1", "must be registered in Kenya")]
    assert metrics.match_gold(TEXT, GOLD, found) == {"G1": "R1"}


def test_outcome_ignores_preferences_and_dates():
    reqs = [
        req("R1", "must be registered in Kenya"),
        req("R2", "ideally include a woman founder", soft=True),
    ]
    verdicts = [
        {"requirement_id": "R1", "status": "met"},
        {"requirement_id": "R2", "status": "not_met"},
    ]
    assert metrics.outcome(reqs, verdicts) == "eligible"
    verdicts[0]["status"] = "unknown"
    assert metrics.outcome(reqs, verdicts) == "unclear"
    verdicts[0]["status"] = "not_met"
    assert metrics.outcome(reqs, verdicts) == "not_eligible"


def test_one_sentence_can_hold_several_gold_items():
    gold = [
        {"id": "G1", "quote": "registered"},
        {"id": "G2", "quote": "in Kenya"},
        {"id": "G3", "quote": "a woman founder"},
    ]
    found = [req("R1", "Applicants must be registered in Kenya")]
    cover = metrics.coverage(TEXT, gold, found)
    assert cover == {"G1": ["R1"], "G2": ["R1"]}  # G3 is missed
    assert len(metrics.match_gold(TEXT, gold, found)) == 1  # one-to-one finds only one
    verdicts = [{"requirement_id": "R1", "status": "met", "reason": "F1"}]
    rows = metrics.compare_grouped(cover, {"verdicts": {"G1": "met", "G2": "not_met"}}, verdicts)
    assert [(r["human"], r["fundfit"]) for r in rows] == [("not_met", "met")]


def test_combined_verdict():
    assert metrics.combine(["met", "unknown", "not_met"]) == "not_met"
    assert metrics.combine(["met", "unknown"]) == "unknown"
    assert metrics.combine(["met", "met"]) == "met"


def test_time_saved_needs_every_time():
    assert metrics.time_saved([10, 5], [1, 4]) == 10
    assert metrics.time_saved([10, None], [1, 4]) is None
    assert metrics.time_saved([10], [1, None]) is None


def test_checker_quality_uses_only_judged_rows():
    rows = [
        {"flagged": "no", "human_supported": "no"},
        {"flagged": "yes", "human_supported": "yes"},
        {"flagged": "yes", "human_supported": ""},
    ]
    q = metrics.checker_quality(rows)
    assert (q["reviewed"], q["caught"], q["false_alarms"]) == (2, 0, 1)
    assert metrics.checker_quality([{"flagged": "no", "human_supported": ""}]) is None


def test_empty_form_is_valid_yaml_and_not_filled():
    form = yaml.safe_load(template("some_call", ["a_founder"]))
    assert not is_filled(form)
    assert form["founders"]["a_founder"]["manual_minutes"] is None


def test_form_checks_find_mistakes():
    bad = {
        "requirements": [{"id": "G1", "quote": "not in the text at all here", "kind": "x"}],
        "founders": {"a": {"verdicts": {"G9": "maybe"}, "overall": "yes"}},
    }
    assert len(check_gold(bad, TEXT)) == 5


def test_report_says_not_measured_without_gold():
    report = build_report()
    assert "Extraction and citations" in report
    if "Gold lists filled and valid: **0 of" in report:
        assert "not measured" in report


def test_form_lists_the_kinds_the_app_uses():
    assert "criterion" in KINDS and "scoring" not in KINDS
    assert " | ".join(KINDS) in template("c", ["f"])


def test_exclusions_are_recognised_from_quote_or_meaning():
    bare = {"quote": "pre-revenue concepts", "text": "Pre‑revenue concepts are not eligible."}
    assert metrics.is_exclusion(bare)
    assert not metrics.is_exclusion({"quote": "Be registered in Kenya", "text": "Registration."})


def test_time_section_never_claims_a_saving_without_a_review_time(monkeypatch, tmp_path):
    gold = {"requirements_minutes": 3, "founders": {"a": {"manual_minutes": 4}}}
    monkeypatch.setattr(report, "load_gold", lambda call: gold)
    calls = {"c": {"seconds": 30}}
    cases = {("c", "a"): {"seconds": {"match": 30, "draft": 60}}}
    text = report.section_time(calls, cases)
    assert "measured on 0 of" in text
    assert "7.0" in text and "No saving can be stated" in text


def test_estimated_times_are_noticed(tmp_path):
    (tmp_path / "c.yaml").write_text("manual_minutes: 3.67  # estimated: split equally\n")
    assert report.estimated_times("c", tmp_path)
    assert not report.estimated_times("missing", tmp_path)


def test_repeated_quotes_are_noted_not_refused():
    gold = {"requirements": [{"id": "G1", "quote": "a woman", "kind": "eligibility"}]}
    assert quote_notes(gold, "a woman and a woman") == [
        "G1: the quote appears 2 times; the first one is used"
    ]


def test_changes_between_two_versions_of_a_form_are_listed():
    first = {"founders": {"a": {"overall": "unclear", "verdicts": {"G1": "unknown"}}}}
    second = {"founders": {"a": {"overall": "not_eligible", "verdicts": {"G1": "not_met"}}}}
    assert report.gold_changes(first, second) == [
        "a: G1 unknown -> not_met, overall unclear -> not_eligible"
    ]
    assert report.gold_changes(first, first) == []


def test_report_shows_the_first_pass_next_to_a_corrected_list():
    """Holds for every call that has a copy of its first pass in eval/blind/."""
    built = build_report()
    for path in (report.ROOT / "blind").glob("*.yaml"):
        current = report.load_gold(path.stem)
        if report.gold_changes(report.first_pass(path.stem), current):
            assert "First pass" in built and "no longer blind" in built


def test_saving_is_given_per_founder_and_never_added_up(monkeypatch, tmp_path):
    gold = {
        "requirements_minutes": 3,
        "founders": {
            "a": {"manual_minutes": 4, "assisted_review_minutes": 1},
            "b": {"manual_minutes": 4, "assisted_review_minutes": 2},
        },
    }
    monkeypatch.setattr(report, "load_gold", lambda call: gold)
    calls = {"c": {"seconds": 30}}
    cases = {("c", f): {"seconds": {"match": 30, "draft": 60}} for f in "ab"}
    text = report.section_time(calls, cases, tmp_path)
    assert "4.0 to 5.0 minutes saved** out of 7.0 (57 to 71%)" in text
    assert "9.0" not in text and "14.0" not in text
    assert "Drafting time saved is **not measured**" in text


def test_a_time_added_later_is_not_reported_as_a_correction():
    first = {"founders": {"a": {"overall": "unclear", "assisted_review_minutes": None}}}
    later = {"founders": {"a": {"overall": "unclear", "assisted_review_minutes": 1.5}}}
    assert report.gold_changes(first, later) == []
    assert report.gold_changes(later, first) == ["a: assisted_review_minutes 1.5 -> None"]


def test_recorded_evidence_answers_like_the_text_and_never_stores_it(tmp_path):
    from eval import evidence

    text = "Applicants must be based in Kenya. Teams of two or more. Based in Kenya."
    gold = [{"id": "G1", "quote": "based in Kenya"}]
    found = [{"id": "R1", "start": 0, "end": 34, "quote": text[0:34]}]
    live = evidence.CallEvidence("c", text, None)
    before = (metrics.coverage(live, gold, found), live.times("based in Kenya"))
    assert live.slice_is(0, 34, text[0:34])
    path = tmp_path / "checks.json"
    evidence.save([live], path)
    assert "Applicants" not in path.read_text()  # positions and hashes only
    offline = evidence.CallEvidence("c", None, evidence._stored(path)["c"])
    assert (metrics.coverage(offline, gold, found), offline.times("based in Kenya")) == before
    assert offline.slice_is(0, 34, text[0:34]) and not offline.slice_is(0, 34, "other")
    with pytest.raises(evidence.CallTextMissing):
        offline.span("a quote never recorded")
