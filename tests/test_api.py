"""Tests of the web API: same results as the Streamlit path, human gates, safety.

No network and no key: sample mode and scripted fake providers only.
"""

from __future__ import annotations

import datetime
import html as htmllib
import json
import logging
import re
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

import fundfit.dates  # noqa: E402
from fundfit.api import create_app  # noqa: E402
from fundfit.api.app import MAX_PDF_BYTES  # noqa: E402
from fundfit.api.sessions import SessionStore  # noqa: E402
from fundfit.graph import Deps, FundFitRun  # noqa: E402
from fundfit.providers.base import Services  # noqa: E402
from fundfit.providers.chain import FallbackChain  # noqa: E402
from fundfit.providers.errors import RateLimited, ServerError  # noqa: E402
from fundfit.providers.fake import FakeProvider  # noqa: E402
from fundfit.sample_mode import list_precomputed, load_call, load_precomputed  # noqa: E402
from fundfit.schemas import Fact, FounderProfile  # noqa: E402
from fundfit.trace import Trace  # noqa: E402
from fundfit.ui_helpers import highlight_html  # noqa: E402
from fundfit.wiring import offline_deps  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KEY_ENV = {"GROQ_API_KEY": "test-key-not-real-0001"}


def stored_pairs():
    out = []
    for call, founder in list_precomputed():
        try:
            load_call(call)
        except FileNotFoundError:
            continue
        out.append((call, founder))
    return out


PAIRS = stored_pairs()
pytestmark = pytest.mark.skipif(not PAIRS, reason="no precomputed example stored")


def make(env=None, **kw):
    app = create_app(env=KEY_ENV if env is None else env, **kw)
    return TestClient(app, raise_server_exceptions=False), app


def new_session(client) -> str:
    return client.post("/api/sessions").json()["id"]


def settle(client, sid, timeout=10.0) -> dict:
    """Wait until the session's background job is over; return the state."""
    end = time.time() + timeout
    while time.time() < end:
        state = client.get(f"/api/sessions/{sid}/state").json()
        if state["job"] is None or state["job"]["state"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("the job did not finish")


def normalize(md: str) -> str:
    md = re.sub(r"Exported on \d{4}-\d\d-\d\d \d\d:\d\d UTC", "Exported on <time>", md)
    return re.sub(r"\| \d{4}-\d\d-\d\d \d\d:\d\d:\d\d \|", "| <time> |", md)


def approve_all(n):
    return [{"index": i, "action": "approve", "note": "ok"} for i in range(n)]


# ---------------------------------------------------------------- the same result as today


@pytest.mark.parametrize("call,founder", PAIRS)
def test_sample_flow_gives_the_same_results_as_the_graph(call, founder):
    payload = load_precomputed(call, founder)
    run = FundFitRun(offline_deps(Trace()))
    first = run.seed(payload["values"])

    client, _ = make()
    sid = new_session(client)
    state = client.post(
        f"/api/sessions/{sid}/sample", json={"call": call, "founder": founder}
    ).json()
    assert state["phase"] == "checkpoint1" and state["sample"]["generated"]
    assert [r["quote"] for r in state["requirements"]] == [
        r["quote"] for r in first.values["requirements"]
    ]
    assert [(i["verdict"]["requirement_id"], i["verdict"]["status"], i["verdict"]["fact_ids"])
            for i in state["items"]] == [
        (i["verdict"]["requirement_id"], i["verdict"]["status"], i["verdict"]["fact_ids"])
        for i in first.pending["items"]
    ]  # fmt: skip

    note = {"choice": "apply", "note": "Looks right."}
    run.resume(note)
    assert client.post(f"/api/sessions/{sid}/checkpoint1", json=note).status_code == 202
    drafting = settle(client, sid)
    assert drafting["phase"] == "checkpoint2"
    assert [d["question"] for d in drafting["drafts"]] == [
        d["question"] for d in run.snapshot().values["drafts"]
    ]
    assert [[s["text"] for s in d["sentences"]] for d in drafting["drafts"]] == [
        [s["text"] for s in d["sentences"]] for d in run.snapshot().values["drafts"]
    ]

    answers = approve_all(len(drafting["drafts"]))
    direct = run.resume(answers)
    done = client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": answers}).json()
    assert done["phase"] == "finished" and done["status"] == "done"
    assert normalize(done["export_markdown"]) == normalize(direct.values["export_markdown"])
    assert [(d["checkpoint"], d["choice"]) for d in done["decisions"]] == [
        (d["checkpoint"], d["choice"]) for d in direct.values["decisions"]
    ]
    assert client.get(f"/api/sessions/{sid}/export.md").text == done["export_markdown"]
    assert done["cost"]["calls"] == 0 and done["cost"]["sample"] is True


def test_do_not_apply_stops_and_offers_the_checklist():
    call, founder = PAIRS[0]
    client, _ = make()
    sid = new_session(client)
    client.post(f"/api/sessions/{sid}/sample", json={"call": call, "founder": founder})
    assert client.get(f"/api/sessions/{sid}/checklist.md").status_code == 404
    client.post(
        f"/api/sessions/{sid}/checkpoint1", json={"choice": "do_not_apply", "note": "Not now."}
    )
    state = settle(client, sid)
    assert state["phase"] == "finished" and state["status"] == "stopped" and not state["drafts"]
    assert state["checklist_available"]
    md = client.get(f"/api/sessions/{sid}/checklist.md").text
    assert "## Before applying: checklist" in md and "do_not_apply" in md
    assert client.get(f"/api/sessions/{sid}/export.md").status_code == 404


def test_metrics_summary_and_dates_match_the_streamlit_screen(monkeypatch, tmp_path):
    """The numbers the API sends are the ones the Streamlit app puts on its screen."""
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(fundfit.dates, "today", lambda: datetime.date(2026, 12, 14))
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT))
    at = AppTest.from_file(str(ROOT / "app.py"))
    at.default_timeout = 30
    at.run()
    call, founder = PAIRS[0]
    # "Try an example" loads the first stored pair, the same one the API lists first
    next(b for b in at.button if b.key == "try_example").click().run()
    next(b for b in at.button if b.key == "to_eligibility").click().run()
    page = "\n".join(m.value for m in (*at.markdown, *at.warning, *at.info, *at.get("html")))

    client, _ = make()
    sid = new_session(client)
    state = client.post(
        f"/api/sessions/{sid}/sample", json={"call": call, "founder": founder}
    ).json()
    for m in state["metrics"]:
        card = (
            f'<div class="ff-metric-label">{htmllib.escape(m["label"])}</div>'
            f'<div class="ff-metric-value">{m["value"]}</div>'
            f'<div class="ff-metric-hint">{htmllib.escape(m["hint"])}</div>'
        )
        assert card in page, m
    assert htmllib.escape(" ".join(state["summary"].split())) in page
    assert state["key_dates"], "the demo call has dates"
    for k in state["key_dates"]:
        line = f"<b>{htmllib.escape(k['words'])}</b> · {htmllib.escape(k['days_label'])}"
        assert line in page, k


def test_highlighted_pieces_cover_the_call_and_match_the_html_marks():
    call, founder = PAIRS[0]
    client, _ = make()
    sid = new_session(client)
    state = client.post(
        f"/api/sessions/{sid}/sample", json={"call": call, "founder": founder}
    ).json()
    text = load_call(call)[0]
    assert "".join(s["text"] for s in state["segments"]) == text
    marked = [s["text"] for s in state["segments"] if s["requirement_id"]]
    from fundfit.schemas import Requirement

    reqs = [Requirement.model_validate(r) for r in state["requirements"]]
    html_marks = re.findall(r"<mark[^>]*>(.*?)<sup>", highlight_html(text, reqs), flags=re.S)
    assert [htmllib.unescape(m) for m in html_marks] == marked


# ---------------------------------------------------------------- live path, scripted models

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
Q_FAKE = "Founders must have raised at least $1 million."
PROFILE = FounderProfile(
    country="Senegal",
    team_size=3,
    facts=[
        Fact(id="F1", text="We build a mobile payments app for market traders in Dakar."),
        Fact(id="F2", text="We have 350 paying merchants."),
    ],
)
FORM = {
    "country": "Senegal",
    "team_size": 3,
    "facts_text": (
        "We build a mobile payments app for market traders in Dakar.\nWe have 350 paying merchants."
    ),
}
QUESTIONS = ["What does your company do?", "What traction do you have?"]


def _extraction(*items):
    return json.dumps(
        {"requirements": [{"kind": k, "text": f"about {q[:15]}", "quote": q} for k, q in items]}
    )


def _verdicts(*items):
    rows = [
        {"requirement_id": r, "status": s, "fact_ids": f, "reason": "because"} for r, s, f in items
    ]
    return json.dumps({"verdicts": rows})


def _sentences(*items):
    return json.dumps({"sentences": [{"text": t, "fact_ids": f} for t, f in items]})


def scripted_deps(trace=None):
    """Extractor A proposes a wrong quote, B returns malformed JSON first, the matcher cites a
    fact that does not exist, the first drafter is down and an invented number is drafted."""
    services = Services(observer=trace)  # the trace and the cost panel see every fake call
    a = FakeProvider(
        "groq", "a", services=services,
        script=[_extraction(("eligibility", Q_REG), ("eligibility", Q_AGE),
                            ("knockout", Q_SIZE), ("knockout", Q_FAKE))],
    )  # fmt: skip
    b = FakeProvider(
        "openrouter", "b", services=services,
        script=[
            "Sure, here is the JSON!",
            _extraction(("eligibility", Q_REG), ("knockout", Q_SIZE)),
        ],
    )  # fmt: skip
    m = FakeProvider(
        "groq", "m", services=services,
        script=[_verdicts(("R1", "met", ["F3"]), ("R2", "met", ["F99"]), ("R3", "met", ["F4"]))],
    )  # fmt: skip
    down = FakeProvider(
        "groq", "d1", script=[ServerError("500"), ServerError("500")], services=services
    )
    up = FakeProvider(
        "openrouter", "d2", services=services,
        script=[
            _sentences(("We build a mobile payments app for market traders in Dakar.", ["F1"])),
            _sentences(
                ("We have 350 paying merchants.", ["F2"]), ("We grew 40% last month.", ["F2"])
            ),
            *[_sentences(("We are based in Senegal.", ["F3"]))] * 3,  # five default questions
        ],
    )  # fmt: skip
    drafter = FallbackChain([down, up], sleep=lambda s: None)
    return Deps(extractors=[a, b], matcher=m, drafter=drafter, trace=trace)


def factory(env, trace, **kwargs):
    return scripted_deps(trace)


def put_form_and_call(client, sid):
    assert (
        client.post(
            f"/api/sessions/{sid}/call/text", json={"text": CALL, "name": "Test call"}
        ).status_code
        == 200
    )
    facts = client.put(f"/api/sessions/{sid}/profile", json=FORM).json()["facts"]
    assert [f["id"] for f in facts] == ["F1", "F2", "F3", "F4"]  # typed fields follow the facts


def test_live_path_gives_the_same_results_as_the_graph():
    run = FundFitRun(scripted_deps(Trace()))
    run.start(call_text=CALL, profile=PROFILE, call_name="Test call")
    run.resume({"choice": "apply", "note": "Fits."})
    direct = run.resume(approve_all(5))

    client, _ = make(deps_factory=factory)
    sid = new_session(client)
    put_form_and_call(client, sid)
    job = client.post(f"/api/sessions/{sid}/analyse", json={})
    assert job.status_code == 202
    state = settle(client, sid)
    assert state["phase"] == "checkpoint1"
    assert [r["quote"] for r in state["rejected"]] == [Q_FAKE]  # a wrong quote is shown dropped
    forced = [i for i in state["items"] if i["verdict"]["forced"]]
    assert [i["requirement"]["id"] for i in forced] == ["R2"]  # invented fact id: unknown
    client.post(f"/api/sessions/{sid}/checkpoint1", json={"choice": "apply", "note": "Fits."})
    drafting = settle(client, sid)
    assert drafting["phase"] == "checkpoint2"
    flagged = [s for d in drafting["drafts"] for s in d["sentences"] if s["unsupported"]]
    assert [s["text"] for s in flagged] == ["We grew 40% last month."]
    n = len(drafting["drafts"])
    done = client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": approve_all(n)}).json()
    assert "We grew 40%" not in done["export_markdown"]
    assert [r["quote"] for r in done["requirements"]] == [
        r["quote"] for r in direct.values["requirements"]
    ]
    assert normalize(done["export_markdown"]) == normalize(direct.values["export_markdown"])


def test_progress_is_streamed_as_server_sent_events():
    client, _ = make(deps_factory=factory)
    sid = new_session(client)
    put_form_and_call(client, sid)
    client.post(f"/api/sessions/{sid}/analyse", json={})
    with client.stream("GET", f"/api/sessions/{sid}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())
    names = re.findall(r"^event: (\w+)$", body, flags=re.M)
    assert names[0] == "step" and names[-1] == "done"
    assert "Both readings are done." in body and "Every quote was checked" in body
    # a finished job does not ask the browser to reconnect
    last = re.findall(r"^id: (\d+)$", body, flags=re.M)[-1]
    again = client.get(f"/api/sessions/{sid}/events", headers={"Last-Event-ID": last})
    assert again.status_code == 204


def test_a_used_up_quota_is_said_plainly_and_the_examples_are_offered():
    def no_quota(env, trace, **kwargs):
        quota = RateLimited("groq: HTTP 429: tokens per day (TPD)", 3600)
        chain = FallbackChain([FakeProvider("groq", script=[quota])], sleep=lambda s: None)
        return Deps(extractors=[chain], matcher=chain, drafter=chain, trace=trace)

    client, _ = make(deps_factory=no_quota)
    sid = new_session(client)
    put_form_and_call(client, sid)
    client.post(f"/api/sessions/{sid}/analyse", json={})
    with client.stream("GET", f"/api/sessions/{sid}/events") as response:
        body = "".join(response.iter_text())
    error = json.loads(re.search(r"event: error\ndata: (.*)", body).group(1))
    assert "quota of this demo is used up" in error["message"] and error["offer_examples"] is True
    assert "Traceback" not in body
    assert settle(client, sid)["phase"] == "empty"  # nothing was half stored; data is kept


# ---------------------------------------------------------------- the human decides


def sample_session(client):
    call, founder = PAIRS[0]
    sid = new_session(client)
    client.post(f"/api/sessions/{sid}/sample", json={"call": call, "founder": founder})
    return sid


def test_checkpoint_1_needs_an_explicit_choice_and_a_reason():
    client, _ = make()
    sid = sample_session(client)
    for body in [{}, {"choice": "apply"}, {"choice": "apply", "note": " a "},
                 {"choice": "maybe", "note": "because"}, {"note": "because"}]:  # fmt: skip
        r = client.post(f"/api/sessions/{sid}/checkpoint1", json=body)
        assert r.status_code == 422 and "short reason" in r.json()["message"], body
    state = client.get(f"/api/sessions/{sid}/state").json()
    assert state["phase"] == "checkpoint1" and not state["decisions"] and not state["drafts"]


def test_checkpoint_2_cannot_be_reached_or_skipped():
    client, _ = make()
    sid = sample_session(client)
    r = client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": []})
    assert r.status_code == 409  # the run waits for checkpoint 1
    client.post(
        f"/api/sessions/{sid}/checkpoint1", json={"choice": "apply", "note": "Looks right."}
    )
    state = settle(client, sid)
    n = len(state["drafts"])
    assert n > 1
    for answers in (
        [],
        approve_all(n)[:-1],  # one answer missing
        approve_all(n)[:-1] + [{"index": n - 1, "action": None}],
        approve_all(n)[:-1] + [{"index": n - 1, "action": "maybe"}],
        approve_all(n)[:-1] + [{"index": n - 1, "action": "edit", "sentences": []}],
    ):
        r = client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": answers})
        assert r.status_code == 422, answers
        assert client.get(f"/api/sessions/{sid}/state").json()["phase"] == "checkpoint2"
    assert (
        "Nothing is automatic"
        in client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": []}).json()["message"]
    )
    assert client.get(f"/api/sessions/{sid}/export.md").status_code == 404


def test_edit_and_reject_are_logged_and_exported_correctly():
    client, _ = make()
    sid = sample_session(client)
    client.post(
        f"/api/sessions/{sid}/checkpoint1", json={"choice": "apply", "note": "Looks right."}
    )
    drafts = settle(client, sid)["drafts"]
    answers = approve_all(len(drafts))
    answers[0] = {"index": 0, "action": "reject", "note": "too vague"}
    first = drafts[1]["sentences"]
    answers[1] = {
        "index": 1,
        "action": "edit",
        "note": "my words",
        "sentences": [
            {"text": "Edited by hand during the test.", "fact_ids": first[0]["fact_ids"]}
        ],
    }
    done = client.post(f"/api/sessions/{sid}/checkpoint2", json={"answers": answers}).json()
    md = done["export_markdown"]
    assert "Edited by hand during the test." in md and "_Edited by the founder._" in md
    assert f"Rejected by the founder (not exported): {drafts[0]['question']}" in md
    assert [(d["checkpoint"], d["choice"]) for d in done["decisions"]][:3] == [
        (1, "apply"), (2, "reject"), (2, "edit"),
    ]  # fmt: skip


def test_missing_facts_become_questions_and_answers_go_back_to_the_facts():
    client, _ = make()
    sid = sample_session(client)
    state = client.get(f"/api/sessions/{sid}/state").json()
    assert state["questions"], "the stored example has unknown verdicts"
    r = client.post(f"/api/sessions/{sid}/missing-facts", json={"answers": {}})
    assert r.status_code == 422 and "at least one answer" in r.json()["message"]
    rid = state["questions"][0]["requirement_id"]
    form = client.post(
        f"/api/sessions/{sid}/missing-facts",
        json={"answers": {rid: "We are registered in Senegal."}},
    ).json()
    assert form["facts_text"].endswith("We are registered in Senegal.")
    assert client.get(f"/api/sessions/{sid}/state").json()["phase"] == "empty"


def test_going_back_to_the_facts_keeps_them():
    client, _ = make()
    sid = sample_session(client)
    form = client.post(f"/api/sessions/{sid}/edit-facts").json()
    assert form["facts_text"].strip()
    assert client.get(f"/api/sessions/{sid}/state").json()["phase"] == "empty"


def test_reset_keeps_the_call_budget_and_drops_the_rest():
    client, app = make(deps_factory=factory)
    sid = new_session(client)
    put_form_and_call(client, sid)
    client.post(f"/api/sessions/{sid}/analyse", json={})
    settle(client, sid)
    budget = app.state.ctx.store.get(sid).budget
    assert budget is not None
    state = client.post(f"/api/sessions/{sid}/reset").json()
    assert state["phase"] == "empty" and state["call_characters"] == 0
    assert app.state.ctx.store.get(sid).budget is budget


def test_only_one_slow_step_per_session():
    gate = threading.Event()

    def slow(env, trace, **kwargs):
        gate.wait(5)
        return scripted_deps(trace)

    client, _ = make(deps_factory=slow)
    sid = new_session(client)
    put_form_and_call(client, sid)
    assert client.post(f"/api/sessions/{sid}/analyse", json={}).status_code == 202
    assert client.post(f"/api/sessions/{sid}/analyse", json={}).status_code == 409
    assert client.get(f"/api/sessions/{sid}/state").json()["phase"] == "running"
    gate.set()
    assert settle(client, sid)["phase"] == "checkpoint1"


def test_the_server_limits_how_many_analyses_run_at_once():
    gate = threading.Event()

    def slow(env, trace, **kwargs):
        gate.wait(5)
        return scripted_deps(trace)

    client, _ = make(deps_factory=slow, max_analyses=1)
    first, second = new_session(client), new_session(client)
    for sid in (first, second):
        put_form_and_call(client, sid)
    assert client.post(f"/api/sessions/{first}/analyse", json={}).status_code == 202
    busy = client.post(f"/api/sessions/{second}/analyse", json={})
    assert busy.status_code == 429 and "Several analyses" in busy.json()["message"]
    gate.set()
    settle(client, first)


# ---------------------------------------------------------------- inputs and safety


def test_analyse_needs_a_call_facts_and_a_key():
    client, _ = make(env={})
    sid = new_session(client)
    assert (
        "Give at least one fact"
        in client.post(f"/api/sessions/{sid}/analyse", json={}).json()["message"]
    )
    client.put(f"/api/sessions/{sid}/profile", json=FORM)
    assert (
        "Add the text of the call"
        in client.post(f"/api/sessions/{sid}/analyse", json={}).json()["message"]
    )
    client.post(f"/api/sessions/{sid}/call/text", json={"text": CALL})
    r = client.post(f"/api/sessions/{sid}/analyse", json={})
    assert r.status_code == 422 and "No AI provider key" in r.json()["message"]
    r = client.post(f"/api/sessions/{sid}/analyse", json={"own_key": "abc"})
    assert r.status_code == 422 and "provider of your key" in r.json()["message"]


def test_a_visitor_key_is_used_for_the_run_and_never_shown_or_kept(caplog):
    seen = {}
    secret = "gsk_visitor_secret_value_123"

    def spy(env, trace, *, own_key_providers, **kwargs):
        seen["key"] = env.get("GROQ_API_KEY")
        seen["own"] = own_key_providers
        return scripted_deps(trace)

    caplog.set_level(logging.DEBUG)
    client, app = make(env={}, deps_factory=spy)
    sid = new_session(client)
    put_form_and_call(client, sid)
    r = client.post(
        f"/api/sessions/{sid}/analyse", json={"own_provider": "groq", "own_key": secret}
    )
    assert r.status_code == 202 and secret not in r.text
    state = settle(client, sid)
    assert seen == {"key": secret, "own": frozenset({"groq"})}
    outputs = [
        json.dumps(state),
        client.get(f"/api/sessions/{sid}/trace").text,
        client.get("/api/config").text,
        caplog.text,
    ]
    assert not any(secret in o for o in outputs)
    assert "GROQ_API_KEY" not in app.state.ctx.env  # the server's own settings were not changed


def test_a_pdf_is_checked_for_size_and_type(monkeypatch):
    client, _ = make()
    sid = new_session(client)
    big = client.post(
        f"/api/sessions/{sid}/call/pdf", content=b"%PDF-" + b"0" * (MAX_PDF_BYTES + 1)
    )
    assert big.status_code == 413 and big.json()["message"] == "This PDF is larger than 5 MB."
    not_pdf = client.post(f"/api/sessions/{sid}/call/pdf", content=b"MZ not a pdf")
    assert not_pdf.status_code == 422 and "could not be read as a PDF" in not_pdf.json()["message"]
    monkeypatch.setattr(
        "fundfit.api.app.text_from_pdf", lambda data: "Applicants must live in Dakar."
    )
    ok = client.post(f"/api/sessions/{sid}/call/pdf?name=A%20call", content=b"%PDF-1.4 tiny")
    assert ok.status_code == 200 and ok.json()["characters"] == 30 and ok.json()["name"] == "A call"


def test_a_web_address_goes_through_the_safe_reader(monkeypatch):
    from fundfit.ingest import IngestError

    def fake(url):
        if "private" in url:
            raise IngestError("This address is not public.")
        return "Applicants must live in Dakar.", url

    monkeypatch.setattr("fundfit.api.app.fetch_url_text", fake)
    client, _ = make()
    sid = new_session(client)
    ok = client.post(f"/api/sessions/{sid}/call/url", json={"url": "https://example.org/call"})
    assert ok.status_code == 200 and ok.json()["url"] == "https://example.org/call"
    bad = client.post(f"/api/sessions/{sid}/call/url", json={"url": "http://private.local/x"})
    assert bad.status_code == 422 and bad.json()["message"] == "This address is not public."
    for _ in range(12):
        last = client.post(f"/api/sessions/{sid}/call/url", json={"url": "https://example.org/c"})
    assert last.status_code == 429


def test_a_long_call_is_flagged_and_cannot_be_analysed():
    client, _ = make()
    sid = new_session(client)
    out = client.post(f"/api/sessions/{sid}/call/text", json={"text": "x" * 60_001}).json()
    assert out["too_long"] and out["max_chars"] == 60_000
    client.put(f"/api/sessions/{sid}/profile", json=FORM)
    r = client.post(f"/api/sessions/{sid}/analyse", json={})
    assert r.status_code == 422 and "too long" in r.json()["message"]


def test_oversized_and_invalid_requests_get_plain_answers():
    client, _ = make()
    sid = new_session(client)
    big = b'{"text":"' + b"a" * 3_000_000 + b'"}'
    r = client.post(f"/api/sessions/{sid}/call/text", content=big,
                    headers={"content-type": "application/json"})  # fmt: skip
    assert r.status_code == 413 and r.json()["message"] == "This request is too large."
    r = client.put(f"/api/sessions/{sid}/profile", json={"team_size": -4})
    assert r.status_code == 422 and "team_size" in r.json()["message"] and "Traceback" not in r.text


def test_an_unexpected_error_shows_no_stack_trace(caplog):
    def broken(env, trace, **kwargs):
        raise RuntimeError("secret internal detail /srv/app.py line 3")

    client, _ = make(deps_factory=broken)
    sid = new_session(client)
    put_form_and_call(client, sid)
    client.post(f"/api/sessions/{sid}/analyse", json={})
    with client.stream("GET", f"/api/sessions/{sid}/events") as response:
        body = "".join(response.iter_text())
    assert "internal detail" not in body and "Something went wrong on our side" in body


def test_sessions_expire_and_their_number_is_limited():
    now = [0.0]
    store = SessionStore(ttl_s=60, max_sessions=2, clock=lambda: now[0])
    client, _ = make(store=store)
    a, b = new_session(client), new_session(client)
    full = client.post("/api/sessions")
    assert full.status_code == 503 and "busy" in full.json()["message"]
    now[0] = 61
    assert client.get(f"/api/sessions/{a}/state").status_code == 404
    assert (
        client.get(f"/api/sessions/{b}/state").json()["message"]
        == "This session has ended. Start again."
    )
    assert client.post("/api/sessions").status_code == 201
    assert client.get("/api/sessions/does-not-exist/state").status_code == 404


def test_samples_and_founders_are_checked_against_the_stored_lists():
    client, _ = make()
    sid = new_session(client)
    bad = client.post(
        f"/api/sessions/{sid}/sample", json={"call": "../../etc/passwd", "founder": "x"}
    )
    assert bad.status_code == 404
    assert client.get("/api/founders/..%2f..%2fREADME").status_code == 404
    listing = client.get("/api/samples").json()
    assert listing["samples"][0]["default"] is True and listing["founders"]
    founder = client.get(f"/api/founders/{listing['founders'][0]}").json()
    assert founder["facts_text"]


def test_same_origin_only_and_strict_headers():
    client, _ = make()
    r = client.get("/api/config", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    assert (
        client.options("/api/config", headers={"Origin": "https://evil.example"}).status_code == 405
    )
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert (
        r.headers["x-content-type-options"] == "nosniff"
        and r.headers["cache-control"] == "no-store"
    )
    assert client.get("/docs").status_code == 404 and client.get("/openapi.json").status_code == 404


def test_the_built_interface_is_served_with_a_fallback_to_the_home_page(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>FundFit</title>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path.parent / "outside.txt").write_text("secret")
    client, _ = make(web_dir=tmp_path)
    assert "FundFit" in client.get("/").text and "FundFit" in client.get("/some/route").text
    js = client.get("/assets/app.js")
    assert js.status_code == 200 and "immutable" in js.headers["cache-control"]
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert "secret" not in client.get("/..%2foutside.txt").text
    assert "secret" not in client.get("/%2e%2e/outside.txt").text
    missing = client.get("/api/nope")
    assert missing.status_code == 404 and missing.json()["message"]


def test_the_export_files_exist_only_when_they_should():
    client, _ = make()
    sid = sample_session(client)
    assert client.get(f"/api/sessions/{sid}/export.md").status_code == 404
    ics = client.get(f"/api/sessions/{sid}/dates.ics")
    assert ics.status_code in (200, 404)
    if ics.status_code == 200:
        assert (
            ics.text.startswith("BEGIN:VCALENDAR")
            and "attachment" in ics.headers["content-disposition"]
        )


def test_a_failed_job_keeps_its_message_in_the_state_for_pages_that_lost_the_stream():
    def no_quota(env, trace, **kwargs):
        quota = RateLimited("groq: HTTP 429: tokens per day (TPD)", 3600)
        chain = FallbackChain([FakeProvider("groq", script=[quota])], sleep=lambda s: None)
        return Deps(extractors=[chain], matcher=chain, drafter=chain, trace=trace)

    client, _ = make(deps_factory=no_quota)
    sid = new_session(client)
    put_form_and_call(client, sid)
    client.post(f"/api/sessions/{sid}/analyse", json={})
    job = settle(client, sid)["job"]
    assert job["state"] == "error" and job["offer_examples"] is True
    assert "quota of this demo is used up" in job["error"]


def test_the_checked_in_api_description_and_tokens_are_up_to_date():
    """``make web-types`` and ``make web-tokens`` rewrite these files from the code."""
    import importlib.util

    def load(name):
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    assert (ROOT / "web" / "openapi.json").read_text() == load("export_openapi").render()
    assert (ROOT / "web" / "src" / "tokens.css").read_text() == load("export_tokens").render()
