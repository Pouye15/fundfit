import json

import pytest

from fundfit.providers.base import Services
from fundfit.providers.errors import ServerError
from fundfit.providers.fake import FakeProvider
from fundfit.trace import Trace, read_trace

REPLY = json.dumps({"sentences": [{"text": "SECRET-FOUNDER-TEXT", "fact_ids": []}]})


def test_model_calls_become_lines_and_counters(tmp_path):
    from fundfit.schemas import DraftOutput

    trace = Trace(tmp_path / "run.jsonl", run_id="r1")
    chat = FakeProvider(script=[REPLY, ServerError("x")], services=Services(observer=trace))
    chat.chat([{"role": "user", "content": "SECRET-PROMPT"}], DraftOutput, step="draft")
    with pytest.raises(ServerError):
        chat.chat([{"role": "user", "content": "other"}], DraftOutput, step="draft")
    rows = read_trace(tmp_path / "run.jsonl")
    assert [r["step"] for r in rows] == ["draft", "draft"]
    assert rows[0]["provider"] == "fake" and rows[0]["model"] == "fake-1"
    assert rows[0]["prompt_tokens"] == 100 and rows[0]["completion_tokens"] == 50
    assert rows[0]["run_id"] == "r1" and rows[0]["cache_hit"] is False and rows[0]["error"] is None
    assert rows[1]["error"] == "ServerError"
    assert trace.summary() == {
        "calls": 2, "prompt_tokens": 100, "completion_tokens": 50, "cache_hits": 0,
        "errors": 1, "total_tokens": 150,
    }  # fmt: skip


def test_trace_never_stores_prompts_or_replies(tmp_path):
    from fundfit.schemas import DraftOutput

    trace = Trace(tmp_path / "run.jsonl")
    chat = FakeProvider(script=[REPLY], services=Services(observer=trace))
    chat.chat([{"role": "user", "content": "SECRET-PROMPT"}], DraftOutput)
    text = (tmp_path / "run.jsonl").read_text()
    assert "SECRET" not in text


def test_cache_hits_are_counted_apart(tmp_path):
    from fundfit.providers.cache import DiskCache
    from fundfit.schemas import DraftOutput

    trace = Trace()
    services = Services(cache=DiskCache(tmp_path / "c"), observer=trace)
    chat = FakeProvider(script=[REPLY], services=services)
    msgs = [{"role": "user", "content": "q"}]
    chat.chat(msgs, DraftOutput, step="draft")
    chat.chat(msgs, DraftOutput, step="draft")
    assert trace.counters.calls == 1 and trace.counters.cache_hits == 1
    assert [e["cache_hit"] for e in trace.events] == [False, True]


def test_step_records_latency_and_errors():
    ticks = iter([10.0, 10.5, 20.0, 21.0])
    trace = Trace()
    with trace.step("merge", clock=lambda: next(ticks)):
        pass
    with pytest.raises(ValueError), trace.step("export", clock=lambda: next(ticks)):
        raise ValueError("boom")
    merge, export = trace.events
    assert merge["step"] == "merge" and merge["latency_s"] == 0.5 and merge["error"] is None
    assert export["error"] == "ValueError" and export["latency_s"] == 1.0
    assert trace.counters.errors == 1


def test_record_adds_free_fields_and_in_memory_trace_has_no_file(tmp_path):
    trace = Trace()
    trace.record("decision", checkpoint=1, choice="apply")
    assert trace.events[0]["checkpoint"] == 1 and trace.path is None


def test_read_trace_skips_bad_lines_and_missing_files(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_text('{"step": "a"}\nnot json\n{"step": "b"}\n')
    assert [r["step"] for r in read_trace(p)] == ["a", "b"]
    assert read_trace(tmp_path / "missing.jsonl") == []
