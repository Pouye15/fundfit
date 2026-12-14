import json

import pytest

from fundfit.graph import Deps, FundFitRun
from fundfit.providers.fake import FakeProvider
from fundfit.sample_mode import (
    PRECOMPUTED_KEYS,
    list_calls,
    list_founders,
    list_precomputed,
    load_call,
    load_founder,
    load_precomputed,
    save_precomputed,
)
from fundfit.wiring import NoProviderError, deps_from_env, offline_deps


def test_sample_calls_and_founders_load():
    assert "google_startups_africa" in list_calls()  # listed with its URL, text not stored
    text, url = load_call("zevaro_founders_grant")
    assert text.startswith("FICTIONAL CALL") and url == ""
    assert set(list_founders()) >= {"dakar_amina", "nairobi_brian", "paris_claire"}


def test_a_public_call_not_downloaded_says_how_to_get_it(tmp_path):
    with pytest.raises(FileNotFoundError, match="make fetch-calls"):
        load_call("google_startups_africa", root=tmp_path)


def test_demo_calls_come_first_and_are_stored_for_every_founder():
    pairs = list_precomputed()
    assert pairs[0][0] == "zevaro_founders_grant"
    assert {f for c, f in pairs if c == "zevaro_founders_grant"} == set(list_founders())


@pytest.mark.parametrize("name", ["dakar_amina", "nairobi_brian", "paris_claire"])
def test_founders_are_fictional_and_valid(name):
    profile = load_founder(name)
    assert "(fictional)" in profile.name
    ids = [f.id for f in profile.facts]
    assert ids == [f"F{i}" for i in range(1, len(ids) + 1)]
    assert profile.country and profile.company_age_months is not None
    raw = (load_founder.__globals__["SAMPLES_DIR"] / "founders" / f"{name}.yaml").read_text()
    assert raw.startswith("# FICTIONAL founder")


def test_every_stored_result_loads_and_can_seed_a_run(tmp_path):
    pairs = list_precomputed()
    for call, founder in pairs:
        payload = load_precomputed(call, founder)
        assert payload["precomputed"] is True and payload["generated"]
        assert not any(m.startswith("gemini") for m in payload["models"])  # it never answered
        values = payload["values"]
        assert values["call_text"] and "decisions" not in values  # no stored human decision
        assert set(PRECOMPUTED_KEYS) >= set(values) - {"call_text"}
        silent = FakeProvider("none", "none", script=[])
        run = FundFitRun(Deps(extractors=[silent], matcher=silent, drafter=silent))
        snap = run.seed(values)
        assert snap.pending["checkpoint"] == 1 and silent.calls == []


def test_save_and_load_roundtrip(tmp_path):
    (tmp_path / "calls").mkdir()
    (tmp_path / "calls" / "c.txt").write_text("call text")
    (tmp_path / "calls" / "c.url").write_text("https://x.test\n")
    values = {"requirements": [], "decisions": [{"x": 1}], "status": "running", "extra": 1}
    save_precomputed("c", "f", values, models=["a:m"], usage={"calls": 1}, generated="2026-12-12",
                     root=tmp_path)  # fmt: skip
    stored = json.loads((tmp_path / "precomputed" / "c__f.json").read_text())
    assert set(stored["values"]) == {"requirements"}  # decisions and extras are never stored
    loaded = load_precomputed("c", "f", tmp_path)
    assert loaded["values"]["call_text"] == "call text" and loaded["models"] == ["a:m"]
    assert loaded["batch_usage"] == {"calls": 1}
    assert load_precomputed("c", "missing", tmp_path) is None
    assert list_precomputed(tmp_path) == [("c", "f")]


def test_deps_from_env_shares_providers_and_needs_a_key():
    with pytest.raises(NoProviderError):
        deps_from_env({})
    env = {"GROQ_API_KEY": "k" * 12, "OPENROUTER_API_KEY": "k" * 12, "FUNDFIT_CACHE": "off"}
    deps = deps_from_env(env)
    assert [c.providers[0].name for c in deps.extractors] == ["groq", "openrouter"]
    assert deps.matcher is deps.extractors[0] and deps.drafter is deps.extractors[0]
    shared = {id(p) for c in deps.extractors for p in c.providers}
    assert len(shared) == 2  # the same two provider objects serve every step


def test_stored_offsets_still_match_the_call_texts():
    """Fails when a call text changes and its precomputed results were not recomputed."""
    for call, founder in list_precomputed():
        payload = load_precomputed(call, founder)
        text = payload["values"]["call_text"]
        for r in payload["values"]["requirements"]:
            assert text[r["start"] : r["end"]] == r["quote"], (call, founder, r["id"])


def test_every_stored_example_reaches_both_checkpoints():
    for call, founder in list_precomputed():
        run = FundFitRun(offline_deps())
        snap = run.seed(load_precomputed(call, founder)["values"])
        assert snap.pending["checkpoint"] == 1, (call, founder)
        snap = run.resume({"choice": "apply", "note": "test only"})
        assert snap.pending["checkpoint"] == 2, (call, founder)


def test_stored_drafts_are_checked_again_when_loaded():
    from fundfit.graph import FundFitRun
    from fundfit.wiring import offline_deps

    for call, founder in list_precomputed():
        payload = load_precomputed(call, founder)
        draft = dict(payload["values"]["drafts"][0])
        draft["sentences"] = [{"text": "The program's focus suits us.", "fact_ids": ["F1"]}]
        values = {**payload["values"], "drafts": [draft]}
        snap = FundFitRun(offline_deps()).seed(values)
        sentence = snap.values["drafts"][0]["sentences"][0]
        assert sentence["unsupported"] and "program" in sentence["issues"][0]
        break


def test_one_call_budget_serves_a_whole_visitor_session():
    from fundfit.providers.registry import session_budget

    env = {"GROQ_API_KEY": "k" * 12, "FUNDFIT_CACHE": "off", "FUNDFIT_MAX_CALLS": "7"}
    budget = session_budget(env)
    first, second = deps_from_env(env, budget=budget), deps_from_env(env, budget=budget)
    assert first.matcher.providers[0].services.budget is budget
    assert second.matcher.providers[0].services.budget is budget and budget.max_calls == 7
