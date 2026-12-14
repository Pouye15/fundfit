"""Limiter, cache, repair loop, call budget and fallback chain (no network)."""

import json

import pytest
from pydantic import BaseModel

from fundfit.providers.base import CallBudget, Services
from fundfit.providers.cache import DiskCache, prompt_key
from fundfit.providers.chain import FallbackChain
from fundfit.providers.errors import (
    AllProvidersFailed,
    AuthError,
    CallLimitReached,
    InvalidStructuredReply,
    ProviderTimeout,
    RateLimited,
    RequestTooLarge,
    ServerError,
)
from fundfit.providers.fake import FakeProvider
from fundfit.providers.limiter import RateLimiter, Window


class Item(BaseModel):
    name: str
    n: int


GOOD = json.dumps({"name": "a", "n": 1})
MSGS = [{"role": "system", "content": "be brief"}, {"role": "user", "content": "give an item"}]


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def limiter(windows, clock, **kw):
    return RateLimiter(windows, clock=clock.now, sleep=clock.sleep, **kw)


# ----------------------------------------------------------------- rate limiter


def test_limiter_waits_for_token_window():
    clock = Clock()
    lim = limiter([Window(60, max_tokens=1000)], clock)
    lim.acquire(600)
    lim.acquire(600)  # does not fit: must wait for the first one to leave the window
    assert clock.slept and 59 < clock.slept[0] < 61


def test_limiter_uses_real_token_count_after_settle():
    clock = Clock()
    lim = limiter([Window(60, max_tokens=1000)], clock)
    first = lim.acquire(600)
    lim.settle(first, 100)  # the call used far less than estimated
    lim.acquire(600)
    assert clock.slept == []


def test_limiter_request_window():
    clock = Clock()
    lim = limiter([Window(60, max_requests=2)], clock)
    lim.acquire(1)
    lim.acquire(1)
    lim.acquire(1)
    assert len(clock.slept) == 1 and clock.slept[0] > 59


def test_limiter_rejects_request_that_can_never_fit():
    lim = limiter([Window(60, max_tokens=8000)], Clock())
    with pytest.raises(RequestTooLarge):
        lim.acquire(9000)


def test_limiter_refuses_very_long_waits():
    clock = Clock()
    lim = limiter([Window(86400, max_requests=1)], clock)
    lim.acquire(1)
    with pytest.raises(RateLimited) as err:
        lim.acquire(1)
    assert err.value.retry_after > 80000
    assert clock.slept == []


def test_limiter_penalize_blocks_for_retry_after():
    clock = Clock()
    lim = limiter([Window(60, max_requests=100)], clock)
    lim.penalize(5)
    lim.acquire(1)
    assert 5 <= clock.slept[0] < 6


# ------------------------------------------------------------------------ cache


def test_cache_roundtrip_and_key_depends_on_model(tmp_path):
    cache = DiskCache(tmp_path)
    k1, k2 = prompt_key("groq:a", MSGS, 0), prompt_key("groq:b", MSGS, 0)
    assert k1 != k2
    assert cache.get(k1) is None
    cache.put(k1, "reply", "groq:a")
    assert cache.get(k1) == "reply" and cache.get(k2) is None


def test_cache_ignores_corrupt_file_and_never_stores_prompt(tmp_path):
    cache = DiskCache(tmp_path)
    key = prompt_key("x:y", MSGS, 0)
    cache.put(key, "reply")
    assert "give an item" not in (tmp_path / f"{key}.json").read_text()
    (tmp_path / f"{key}.json").write_text("{not json")
    assert cache.get(key) is None


def test_cache_disabled_and_from_env(tmp_path):
    assert DiskCache(tmp_path, enabled=False).get("k") is None
    off = DiskCache.from_env({"FUNDFIT_CACHE": "off", "FUNDFIT_CACHE_DIR": str(tmp_path)})
    assert not off.enabled


def test_cache_is_off_on_a_hosted_app_and_on_locally(tmp_path):
    base = {"FUNDFIT_CACHE_DIR": str(tmp_path)}
    assert DiskCache.from_env(base).enabled
    assert not DiskCache.from_env({**base, "FUNDFIT_HOSTED": "1"}).enabled
    assert not DiskCache.from_env({**base, "FUNDFIT_HOSTED": "true"}).enabled
    assert DiskCache.from_env({**base, "FUNDFIT_HOSTED": "0"}).enabled
    hosted = DiskCache.from_env({**base, "FUNDFIT_HOSTED": "1"})
    hosted.put("k", "reply")
    assert hosted.get("k") is None and list(tmp_path.iterdir()) == []


# ------------------------------------------------------ chat, repair, budget


def test_chat_returns_parsed_model_and_adds_schema_to_system_message():
    p = FakeProvider(script=[GOOD])
    parsed, usage = p.chat(MSGS, Item)
    assert parsed == Item(name="a", n=1)
    assert (usage.provider, usage.model, usage.calls) == ("fake", "fake-1", 1)
    assert (usage.prompt_tokens, usage.completion_tokens) == (100, 50)
    system = p.calls[0][0]["content"]
    assert system.startswith("be brief") and "JSON Schema" in system and '"name"' in system


def test_chat_without_schema_returns_text():
    p = FakeProvider(script=["hello"])
    text, usage = p.chat(MSGS)
    assert text == "hello" and usage.repairs == 0


def test_repair_loop_sends_validation_error_back():
    p = FakeProvider(script=['{"name": "a"}', GOOD])
    parsed, usage = p.chat(MSGS, Item)
    assert parsed.n == 1
    assert usage.calls == 2 and usage.repairs == 1
    assert (usage.prompt_tokens, usage.completion_tokens) == (200, 100)
    repair = p.calls[1][-1]["content"]
    assert "n: Field required" in repair
    assert p.calls[1][-2] == {"role": "assistant", "content": '{"name": "a"}'}


def test_repair_handles_malformed_json_and_markdown_fence():
    p = FakeProvider(script=["not json at all", "```json\n" + GOOD + "\n```"])
    parsed, _ = p.chat(MSGS, Item)
    assert parsed.name == "a"


def test_repair_gives_up_after_two_retries():
    p = FakeProvider(script=["bad", "still bad", "{}"])
    with pytest.raises(InvalidStructuredReply):
        p.chat(MSGS, Item)
    assert len(p.calls) == 3


def test_wrong_types_are_rejected_even_if_provider_says_json_mode():
    p = FakeProvider(script=['{"name": "a", "n": "many"}', GOOD])
    parsed, usage = p.chat(MSGS, Item)
    assert parsed.n == 1 and usage.repairs == 1


def test_cache_hit_makes_no_call(tmp_path):
    services = Services(cache=DiskCache(tmp_path))
    first = FakeProvider(script=[GOOD], services=services)
    first.chat(MSGS, Item)
    second = FakeProvider(script=[], services=services)  # would fail if it were called
    parsed, usage = second.chat(MSGS, Item)
    assert parsed.n == 1 and usage.cache_hit and usage.calls == 0 and second.calls == []


def test_cache_is_per_model(tmp_path):
    services = Services(cache=DiskCache(tmp_path))
    FakeProvider(model="m1", script=[GOOD], services=services).chat(MSGS, Item)
    other = FakeProvider(model="m2", script=[GOOD], services=services)
    _, usage = other.chat(MSGS, Item)
    assert not usage.cache_hit and len(other.calls) == 1


def test_invalid_replies_are_not_cached(tmp_path):
    services = Services(cache=DiskCache(tmp_path))
    p = FakeProvider(script=["bad", "bad", "bad"], services=services)
    with pytest.raises(InvalidStructuredReply):
        p.chat(MSGS, Item)
    assert list(tmp_path.glob("*.json")) == []


def test_budget_limits_real_calls_but_not_cache_hits(tmp_path):
    services = Services(cache=DiskCache(tmp_path), budget=CallBudget(1))
    p = FakeProvider(script=[GOOD, GOOD], services=services)
    p.chat(MSGS, Item)
    p.chat(MSGS, Item)  # cache hit: free
    with pytest.raises(CallLimitReached):
        p.chat([{"role": "user", "content": "another prompt"}], Item)
    assert services.budget.used == 1 and services.budget.remaining == 0


def test_observer_gets_one_event_per_call_and_cache_hit(tmp_path):
    events = []
    services = Services(cache=DiskCache(tmp_path), observer=events.append)
    p = FakeProvider(script=[GOOD], services=services)
    p.chat(MSGS, Item, step="extract")
    p.chat(MSGS, Item, step="extract")
    assert [(e.step, e.cache_hit) for e in events] == [("extract", False), ("extract", True)]
    assert events[0].prompt_tokens == 100 and events[0].error is None


def test_observer_records_errors():
    events = []
    p = FakeProvider(script=[ServerError("boom")], services=Services(observer=events.append))
    with pytest.raises(ServerError):
        p.chat(MSGS, Item)
    assert events[0].error == "ServerError"


def test_provider_uses_limiter_with_estimated_then_real_tokens():
    clock = Clock()
    lim = limiter([Window(60, max_tokens=8000)], clock)
    p = FakeProvider(script=[GOOD, GOOD], limiter=lim, tokens=(300, 200))
    p.chat(MSGS, Item)
    p.chat([{"role": "user", "content": "other"}], Item)
    assert clock.slept == []  # real usage (500 each) is what is counted, not the estimate


# ------------------------------------------------------------- fallback chain


def test_chain_retries_with_backoff_then_falls_back():
    sleeps = []
    a = FakeProvider("groq", "m", script=[RateLimited("429"), RateLimited("429")])
    b = FakeProvider("openrouter", "n", script=[GOOD])
    chain = FallbackChain([a, b], sleep=sleeps.append)
    parsed, usage = chain.chat(MSGS, Item)
    assert parsed.name == "a" and usage.label == "openrouter:n"
    assert sleeps == [1.0]  # one pause between the two attempts on the first provider


def test_chain_retry_succeeds_on_same_provider():
    sleeps = []
    a = FakeProvider("groq", "m", script=[ServerError("500"), GOOD])
    b = FakeProvider("openrouter", "n", script=[])
    _, usage = FallbackChain([a, b], sleep=sleeps.append).chat(MSGS, Item)
    assert usage.provider == "groq" and sleeps == [1.0] and b.calls == []


def test_chain_handles_timeouts():
    a = FakeProvider("groq", "m", script=[ProviderTimeout("t"), ProviderTimeout("t")])
    b = FakeProvider("openrouter", "n", script=[GOOD])
    _, usage = FallbackChain([a, b], sleep=lambda s: None).chat(MSGS, Item)
    assert usage.provider == "openrouter"


def test_chain_honors_short_retry_after_and_skips_long_one():
    sleeps = []
    a = FakeProvider("groq", "m", script=[RateLimited("429", retry_after=3), GOOD])
    FallbackChain([a], sleep=sleeps.append).chat(MSGS, Item)
    assert sleeps == [3]
    sleeps.clear()
    a = FakeProvider("groq", "m", script=[RateLimited("429", retry_after=600)])
    b = FakeProvider("openrouter", "n", script=[GOOD])
    _, usage = FallbackChain([a, b], sleep=sleeps.append).chat(MSGS, Item)
    assert usage.provider == "openrouter" and sleeps == []


def test_auth_error_disables_provider_for_the_session():
    a = FakeProvider("gemini", "m", script=[AuthError("403 free tier not available")])
    b = FakeProvider("groq", "n", script=[GOOD, GOOD])
    chain = FallbackChain([a, b], sleep=lambda s: None)
    chain.chat(MSGS, Item)
    assert a.disabled
    chain.chat([{"role": "user", "content": "second"}], Item)
    assert len(a.calls) == 1  # never tried again


def test_chain_moves_on_after_invalid_structured_reply():
    a = FakeProvider("groq", "m", script=["bad", "bad", "bad"])
    b = FakeProvider("openrouter", "n", script=[GOOD])
    _, usage = FallbackChain([a, b], sleep=lambda s: None).chat(MSGS, Item)
    assert usage.provider == "openrouter"


def test_chain_skips_provider_when_request_too_large():
    clock = Clock()
    small = FakeProvider("groq", "m", limiter=limiter([Window(60, max_tokens=50)], clock))
    b = FakeProvider("openrouter", "n", script=[GOOD])
    _, usage = FallbackChain([small, b], sleep=lambda s: None).chat(MSGS, Item)
    assert usage.provider == "openrouter" and small.calls == []


def test_chain_raises_all_failed_with_every_error():
    a = FakeProvider("groq", "m", script=[AuthError("no")])
    b = FakeProvider("openrouter", "n", script=[ServerError("down"), ServerError("down")])
    chain = FallbackChain([a, b], sleep=lambda s: None)
    with pytest.raises(AllProvidersFailed) as err:
        chain.chat(MSGS, Item)
    assert len(err.value.errors) == 3
    assert chain.errors == err.value.errors


def test_chain_does_not_swallow_session_call_limit():
    services = Services(budget=CallBudget(0))
    a = FakeProvider("groq", "m", script=[GOOD], services=services)
    b = FakeProvider("openrouter", "n", script=[GOOD], services=services)
    with pytest.raises(CallLimitReached):
        FallbackChain([a, b], sleep=lambda s: None).chat(MSGS, Item)
    assert b.calls == []


def test_failing_provider_rests_and_is_tried_last_then_again_after_cooldown():
    clock = Clock()
    sleeps = []
    a = FakeProvider("groq", "m", script=[ServerError("x"), ServerError("x"), GOOD])
    b = FakeProvider("openrouter", "n", script=[GOOD, GOOD])
    chain = FallbackChain([a, b], sleep=sleeps.append, clock=clock.now, cooldown=30)
    chain.chat(MSGS, Item)  # a fails twice, b answers
    assert len(a.calls) == 2
    chain.chat([{"role": "user", "content": "second"}], Item)  # a rests: b is tried first
    assert len(a.calls) == 2 and len(b.calls) == 2
    clock.t += 31
    _, usage = chain.chat([{"role": "user", "content": "third"}], Item)
    assert usage.provider == "groq"  # rested long enough: first choice again


def test_resting_provider_is_still_used_when_nothing_else_is_left():
    clock = Clock()
    a = FakeProvider("groq", "m", script=[ServerError("x"), ServerError("x"), GOOD])
    chain = FallbackChain([a], sleep=lambda s: None, clock=clock.now)
    with pytest.raises(AllProvidersFailed):
        chain.chat(MSGS, Item)
    _, usage = chain.chat(MSGS, Item)
    assert usage.provider == "groq"


def test_groq_daily_token_limit_fails_early_with_a_quota_message():
    from fundfit.providers.errors import quota_used_up
    from fundfit.providers.registry import LIMIT_WINDOWS

    now = [0.0]
    lim = RateLimiter(LIMIT_WINDOWS["groq"], clock=lambda: now[0], sleep=lambda s: None)
    for _ in range(25):  # 25 x 8,000 tokens, one minute apart: 200,000 tokens in a day
        lim.acquire(8000)
        now[0] += 61
    with pytest.raises(RateLimited) as info:
        lim.acquire(8000)
    assert quota_used_up(info.value)
