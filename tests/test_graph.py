"""End-to-end graph tests with scripted fake providers (no network).

The scripted failures: a wrong quote, an invented fact id, an invented number in a draft,
malformed JSON that needs repair, and a provider that fails so the fallback takes over.
"""

import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from fundfit.graph import Deps, FundFitRun
from fundfit.providers.base import Services
from fundfit.providers.chain import FallbackChain
from fundfit.providers.errors import ServerError
from fundfit.providers.fake import FakeProvider
from fundfit.providers.limiter import RateLimiter, Window
from fundfit.schemas import Fact, FounderProfile
from fundfit.trace import Trace

CALL = (
    "Eligibility\n"
    "Applicants must be registered companies in an African country.\n"
    "Founders must be at least 18 years old.\n"
    "Startups with more than 50 employees are not eligible.\n"
    "Applications close on March 18, 2026.\n"
)
Q_REG = "Applicants must be registered companies in an African country."
Q_AGE = "Founders must be at least 18 years old."
Q_SIZE = "Startups with more than 50 employees are not eligible."
Q_DATE = "Applications close on March 18, 2026."
Q_FAKE = "Founders must have raised at least $1 million."  # not in the call

PROFILE = FounderProfile(
    country="Senegal",
    team_size=3,
    facts=[
        Fact(id="F1", text="We build a mobile payments app for market traders in Dakar."),
        Fact(id="F2", text="We have 350 paying merchants."),
    ],
)  # typed fields: F3 = Country: Senegal, F4 = Team size: 3 people
QUESTIONS = ["What does your company do?", "What traction do you have?"]


def extraction(*items):
    return json.dumps(
        {"requirements": [{"kind": k, "text": f"about {q[:15]}", "quote": q} for k, q in items]}
    )


def verdicts(*items):
    return json.dumps(
        {
            "verdicts": [
                {"requirement_id": r, "status": s, "fact_ids": f, "reason": "because"}
                for r, s, f in items
            ]
        }
    )


def sentences(*items):
    return json.dumps({"sentences": [{"text": t, "fact_ids": f} for t, f in items]})


GOOD_DRAFT_1 = sentences(("We build a mobile payments app for market traders in Dakar.", ["F1"]))
BAD_DRAFT_2 = sentences(
    ("We have 350 paying merchants.", ["F2"]),
    ("We grew 40% last month.", ["F2"]),  # invented number
)


def scripted_deps(trace=None, drafter_replies=None):
    """Extractor A proposes a wrong quote; extractor B first returns malformed JSON;
    the matcher cites a fact that does not exist; the first drafter is down."""
    a = FakeProvider(
        "groq",
        "a",
        script=[
            extraction(
                ("eligibility", Q_REG), ("eligibility", Q_AGE), ("knockout", Q_SIZE),
                ("knockout", Q_FAKE),
            )
        ],
    )  # fmt: skip
    b = FakeProvider(
        "openrouter",
        "b",
        script=[
            "Sure, here is the JSON!",
            extraction(("eligibility", Q_REG), ("knockout", Q_SIZE)),
        ],
    )
    matcher = FakeProvider(
        "groq",
        "m",
        script=[
            verdicts(
                ("R1", "met", ["F3"]),
                ("R2", "met", ["F99"]),  # invented fact id
                ("R3", "met", ["F4"]),
            )
        ],
    )
    down = FakeProvider("groq", "d1", script=[ServerError("500"), ServerError("500")])
    up = FakeProvider("openrouter", "d2", script=drafter_replies or [GOOD_DRAFT_1, BAD_DRAFT_2])
    drafter = FallbackChain([down, up], sleep=lambda s: None)
    deps = Deps(extractors=[a, b], matcher=matcher, drafter=drafter, trace=trace)
    return deps, {"a": a, "b": b, "matcher": matcher, "down": down, "up": up}


def start(deps, **kw):
    run = FundFitRun(deps, **kw)
    snap = run.start(
        call_text=CALL, profile=PROFILE, call_name="Test call", call_url="https://x.test/call",
        questions=QUESTIONS,
    )  # fmt: skip
    return run, snap


def approve_all(n=2):
    return [{"index": i, "action": "approve", "note": "ok"} for i in range(n)]


def test_run_stops_at_checkpoint_1_with_everything_the_human_needs():
    deps, parts = scripted_deps()
    run, snap = start(deps)
    assert snap.pending["checkpoint"] == 1 and not snap.done
    reqs = {r["id"]: r for r in snap.values["requirements"]}
    assert reqs["R1"]["confidence"] == "high" and reqs["R2"]["confidence"] == "medium"
    # wrong quote: dropped and listed
    assert [r["quote"] for r in snap.pending["rejected"]] == [Q_FAKE]
    assert all(Q_FAKE not in r["quote"] for r in reqs.values())
    # malformed JSON was repaired
    assert len(parts["b"].calls) == 2
    # knockout first
    assert snap.pending["items"][0]["requirement"]["id"] == "R3"
    assert [i["requirement"]["id"] for i in snap.pending["knockouts"]] == ["R3"]
    # invented fact id: forced unknown, and listed as unknown
    r2 = next(i for i in snap.pending["items"] if i["requirement"]["id"] == "R2")
    assert r2["verdict"]["status"] == "unknown" and r2["verdict"]["forced"]
    assert [i["requirement"]["id"] for i in snap.pending["unknowns"]] == ["R2"]
    # nothing was drafted before the human decided
    assert "drafts" not in snap.values and parts["up"].calls == []


def test_the_agent_never_decides_checkpoint_1_alone():
    deps, parts = scripted_deps()
    run, snap = start(deps)
    assert snap.values.get("decisions") == [] and parts["down"].calls == []


def test_invalid_answers_at_checkpoint_1_keep_the_run_waiting():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    for bad in [None, {"choice": "maybe", "note": "x y z"}, {"choice": "apply", "note": " "}]:
        with pytest.raises(ValueError):
            run.resume(bad)
        assert run.snapshot().pending["checkpoint"] == 1
    snap = run.resume({"choice": "apply", "note": "We meet the knockout."})
    assert snap.pending["checkpoint"] == 2


def test_a_run_that_is_not_waiting_refuses_answers():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "do_not_apply", "note": "Not now."})
    with pytest.raises(ValueError, match="not waiting"):
        run.resume({"choice": "apply", "note": "Changed my mind."})


def test_do_not_apply_ends_the_run_without_drafting():
    deps, parts = scripted_deps()
    run, _ = start(deps)
    snap = run.resume({"choice": "do_not_apply", "note": "Too early for us."})
    assert snap.done and snap.pending is None and snap.values["status"] == "stopped"
    assert "drafts" not in snap.values and parts["up"].calls == [] and parts["down"].calls == []
    (decision,) = snap.values["decisions"]
    assert (decision["checkpoint"], decision["choice"]) == (1, "do_not_apply")
    assert decision["note"] == "Too early for us." and decision["timestamp"]


def test_fallback_takes_over_and_invented_number_is_flagged():
    deps, parts = scripted_deps()
    run, _ = start(deps)
    snap = run.resume({"choice": "apply", "note": "Fits."})
    assert len(parts["down"].calls) == 2  # tried twice for question 1, then it rests
    assert len(parts["up"].calls) == 2
    d1, d2 = snap.pending["drafts"]
    assert [s["unsupported"] for s in d1["sentences"]] == [False]
    assert [s["unsupported"] for s in d2["sentences"]] == [False, True]
    assert "number '40%'" in d2["flags"][0]


def test_unsupported_sentence_is_left_out_of_the_export_unless_edited():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    snap = run.resume(approve_all())
    md = snap.values["export_markdown"]
    assert snap.done and snap.values["status"] == "done"
    assert "We have 350 paying merchants." in md and "40%" not in md
    assert "1 sentence(s) were left out" in md
    assert "Source of the call: https://x.test/call" in md


def test_an_edit_makes_a_sentence_exportable_and_is_rechecked():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    answers = [
        {"index": 0, "action": "approve"},
        {
            "index": 1,
            "action": "edit",
            "note": "removed growth claim, kept my own wording",
            "sentences": [
                {"text": "We have 350 paying merchants.", "fact_ids": ["F2"]},
                {"text": "We grew 40% last month.", "fact_ids": ["F2"]},  # human insists
            ],
        },
    ]
    snap = run.resume(answers)
    d2 = snap.values["drafts"][1]
    # "Editing" without changing anything is just an approval: the flagged sentence stays out.
    assert d2["status"] == "approved" and [s["edited"] for s in d2["sentences"]] == [False, False]
    assert "40%" not in snap.values["export_markdown"]
    # the human really changed the text:
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    answers[1]["sentences"][1] = {"text": "We grew 41% last month.", "fact_ids": ["F2"]}
    snap = run.resume(answers)
    d2 = snap.values["drafts"][1]
    assert d2["status"] == "edited" and d2["sentences"][1]["edited"]
    assert d2["sentences"][1]["unsupported"]  # still re-checked and still reported
    assert "We grew 41% last month." in snap.values["export_markdown"]  # human responsibility
    assert "_Edited by the founder._" in snap.values["export_markdown"]


def test_every_draft_needs_an_explicit_answer():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    for bad in [
        [{"index": 0, "action": "approve"}],
        approve_all(2) + [{"index": 1, "action": "reject"}],
        [{"index": 0, "action": "approve"}, {"index": 1, "action": "maybe"}],
        [{"index": 0, "action": "approve"}, {"index": 1, "action": "edit", "sentences": []}],
        "approve all",
    ]:
        with pytest.raises(ValueError):
            run.resume(bad)
        assert run.snapshot().pending["checkpoint"] == 2  # still waiting, nothing approved


def test_rejected_drafts_are_not_exported_and_all_decisions_are_logged():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    snap = run.resume(
        [
            {"index": 0, "action": "reject", "note": "too vague"},
            {"index": 1, "action": "reject", "note": "wrong"},
        ]
    )
    md = snap.values["export_markdown"]
    assert "_No answer was approved._" in md
    answers_part = md.split("## Decision log")[0].split("## Answers")[1]
    assert "We build a mobile payments app" not in answers_part
    decisions = snap.values["decisions"]
    pairs = [(d["checkpoint"], d["choice"]) for d in decisions]
    assert pairs == [(1, "apply"), (2, "reject"), (2, "reject")]
    assert all(d["timestamp"] for d in decisions)
    assert "| 1 | Test call | apply | Fits. |" in md
    assert "too vague" in md and QUESTIONS[0] in md


def test_state_survives_a_new_runner_with_the_same_checkpointer():
    saver = InMemorySaver()
    deps, _ = scripted_deps()
    run, _ = start(deps, checkpointer=saver, thread_id="t1")
    thread = run.config["configurable"]["thread_id"]
    again = FundFitRun(deps, checkpointer=saver, thread_id=thread)
    assert again.snapshot().pending["checkpoint"] == 1
    snap = again.resume({"choice": "apply", "note": "Fits."})
    assert snap.pending["checkpoint"] == 2


def test_trace_has_model_steps_and_graph_steps():
    trace = Trace()
    deps, parts = scripted_deps(trace=trace)
    for p in [parts["a"], parts["b"], parts["matcher"], parts["down"], parts["up"]]:
        p.services.observer = trace
    run, _ = start(deps)
    run.resume({"choice": "apply", "note": "Fits."})
    run.resume(approve_all())
    steps = [e["step"] for e in trace.events]
    for expected in ("ingest", "extract", "merge", "match", "draft", "check", "export", "decision"):
        assert expected in steps, expected
    assert trace.counters.calls >= 7 and trace.counters.errors == 2  # two failed drafter calls
    assert steps.index("merge") < steps.index("match") < steps.index("draft")


def test_sample_mode_seed_skips_models_but_keeps_both_checkpoints():
    deps, _ = scripted_deps()
    run, _ = start(deps)
    snap = run.resume({"choice": "apply", "note": "Fits."})
    seed = {
        k: v for k, v in snap.values.items() if k not in ("decisions", "status", "export_markdown")
    }
    silent = FakeProvider("groq", "none", script=[])  # any call would fail
    replay = FundFitRun(Deps(extractors=[silent], matcher=silent, drafter=silent))
    first = replay.seed(seed)
    assert first.pending["checkpoint"] == 1  # the human still decides
    second = replay.resume({"choice": "apply", "note": "Looks right."})
    assert second.pending["checkpoint"] == 2 and silent.calls == []
    done = replay.resume(approve_all())
    assert done.values["status"] == "done" and len(done.values["decisions"]) == 3


def test_all_steps_share_one_rate_limiter_and_one_cache(tmp_path):
    from fundfit.providers.cache import DiskCache

    class CountingLimiter(RateLimiter):
        acquired = 0

        def acquire(self, tokens):
            type(self).acquired += 1
            return super().acquire(tokens)

    limiter = CountingLimiter([Window(60, max_tokens=8000)], sleep=lambda s: None)
    services = Services(cache=DiskCache(tmp_path))
    one = FakeProvider(
        "groq",
        "x",
        script=[
            extraction(("eligibility", Q_REG)),
            verdicts(("R1", "met", ["F3"])),
            sentences(("We build a mobile payments app for market traders in Dakar.", ["F1"])),
        ],
        limiter=limiter,
        services=services,
        tokens=(500, 300),
    )
    deps = Deps(extractors=[one], matcher=one, drafter=one)
    run = FundFitRun(deps)
    run.start(call_text=CALL, profile=PROFILE, questions=QUESTIONS[:1])
    run.resume({"choice": "apply", "note": "Fits."})
    assert CountingLimiter.acquired == 3  # extraction, matching and drafting
    # Second run with the same inputs: every call is a cache hit, nothing reaches the limiter.
    CountingLimiter.acquired = 0
    again = FakeProvider("groq", "x", script=[], limiter=limiter, services=services)
    run2 = FundFitRun(Deps(extractors=[again], matcher=again, drafter=again))
    run2.start(call_text=CALL, profile=PROFILE, questions=QUESTIONS[:1])
    run2.resume({"choice": "apply", "note": "Fits."})
    assert CountingLimiter.acquired == 0 and again.calls == []


def test_bad_inputs_are_rejected_before_any_model_call():
    deps, parts = scripted_deps()
    with pytest.raises(ValueError, match="empty"):
        FundFitRun(deps).start(call_text="  ", profile=PROFILE)
    with pytest.raises(ValueError, match="too long"):
        FundFitRun(deps).start(call_text="x" * 60_001, profile=PROFILE)
    assert parts["a"].calls == []


def test_deadline_requirements_are_informative_at_checkpoint_1_and_in_the_export():
    a = FakeProvider(
        "groq",
        "a",
        script=[
            json.dumps(
                {
                    "requirements": [
                        {"kind": "deadline", "text": "closing", "quote": Q_DATE},
                        {"kind": "eligibility", "text": "reg", "quote": Q_REG, "soft": True},
                    ]
                }
            )
        ],
    )
    m = FakeProvider("groq", "m", script=[verdicts(("R1", "not_met", ["F3"]))])
    d = FakeProvider("groq", "d", script=[GOOD_DRAFT_1])
    run = FundFitRun(Deps(extractors=[a], matcher=m, drafter=d))
    snap = run.start(
        call_text=CALL, profile=PROFILE, call_name="Soft call", questions=QUESTIONS[:1]
    )
    pending = snap.pending
    assert [r["id"] for r in pending["informative"]] == ["R2"]  # the deadline
    assert [i["requirement"]["id"] for i in pending["items"]] == ["R1"]  # it has no verdict
    assert pending["items"][0]["requirement"]["soft"] is True
    assert "Applications close" not in m.calls[0][-1]["content"]  # never sent to the model
    run.resume({"choice": "apply", "note": "Fine."})
    done = run.resume([{"index": 0, "action": "approve"}])
    md = done.values["export_markdown"]
    assert "1 requirements compared" in md and "preferences, not knockouts" in md
    assert "Key dates (informative" in md and "- Applications close on March 18, 2026." in md
    assert "(18 March 2026: " in md  # read by code from the quote
