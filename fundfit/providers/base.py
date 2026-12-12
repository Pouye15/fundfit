"""Provider base class.

An adapter only implements ``_send`` (one HTTP call, raw text back). The base
class adds what every adapter shares: session call limit, rate limiter, disk
cache, JSON schema instruction, Pydantic validation, repair loop and trace events.
"""

from __future__ import annotations

import json
import math
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from fundfit.jsonutil import parse_json_object

from .cache import DiskCache, prompt_key
from .capabilities import Capability, JsonMode
from .errors import (
    CallLimitReached,
    InvalidStructuredReply,
    JsonModeRejected,
    ProviderError,
    RateLimited,
)
from .limiter import RateLimiter

DEFAULT_OUTPUT_TOKENS = 2500  # assumed reply size when the caller gives no max_tokens
CHARS_PER_TOKEN = 3.5  # deliberately low: over-estimating is safer than under-estimating


def estimate_tokens(messages: list[dict]) -> int:
    chars = sum(len(m.get("content", "")) for m in messages)
    return math.ceil(chars / CHARS_PER_TOKEN) + 4 * len(messages)


@dataclass
class RawReply:
    text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_s: float = 0.0


@dataclass
class Usage:
    """What one ``chat`` call used. Repair rounds are added together."""

    provider: str = ""
    model: str = ""
    calls: int = 0  # real model calls (0 on a cache hit)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    cache_hit: bool = False
    repairs: int = 0

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass(frozen=True)
class CallEvent:
    """One model call (or cache hit), sent to the observer for the trace."""

    step: str
    provider: str
    model: str
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    cache_hit: bool
    error: str | None = None


class CallBudget:
    """Per-session limit on real model calls (cache hits are free)."""

    def __init__(self, max_calls: int = 120):
        self.max_calls = max_calls
        self.used = 0
        self._lock = threading.Lock()

    def consume(self) -> None:
        with self._lock:
            if self.used >= self.max_calls:
                raise CallLimitReached(f"session limit of {self.max_calls} model calls reached")
            self.used += 1

    @property
    def remaining(self) -> int:
        return self.max_calls - self.used


@dataclass
class Services:
    """Shared helpers handed to every provider of a session."""

    cache: DiskCache = field(default_factory=lambda: DiskCache(None))
    budget: CallBudget | None = None
    observer: Callable[[CallEvent], None] | None = None


class Provider(ABC):
    name: str = "provider"

    def __init__(
        self,
        model: str,
        capability: Capability,
        *,
        limiter: RateLimiter | None = None,
        services: Services | None = None,
        max_repairs: int = 2,
        clock: Callable[[], float] = time.perf_counter,
    ):
        self.model = model
        self.capability = capability
        self.limiter = limiter
        self.services = services or Services()
        self.max_repairs = max_repairs
        self.disabled = False  # set by the fallback chain after an AuthError
        self._clock = clock

    @property
    def label(self) -> str:
        return f"{self.name}:{self.model}"

    @abstractmethod
    def _send(
        self,
        messages: list[dict],
        *,
        json_mode: JsonMode,
        schema_json: dict | None,
        temperature: float,
        max_tokens: int | None,
    ) -> RawReply:
        """One call to the provider. Raise a ``ProviderError`` subclass on failure."""

    # ------------------------------------------------------------------ public

    def chat(
        self,
        messages: list[dict],
        schema: type[BaseModel] | None = None,
        temperature: float = 0,
        *,
        max_tokens: int | None = None,
        step: str = "",
    ) -> tuple[BaseModel | str, Usage]:
        """Return ``(parsed_model_or_text, usage)``.

        With a ``schema`` the reply is always validated with Pydantic. On failure
        the validation error is sent back to the model, at most ``max_repairs`` times.
        """
        schema_json = schema.model_json_schema() if schema else None
        convo = _with_schema_instruction(messages, schema_json)
        extra = json.dumps(schema_json, sort_keys=True) if schema_json else ""
        key = prompt_key(self.label, convo, temperature, extra)
        usage = Usage(provider=self.name, model=self.model)

        cached = self.services.cache.get(key)
        if cached is not None:
            parsed = _validate(cached, schema)
            if not isinstance(parsed, Exception):
                usage.cache_hit = True
                self._emit(step, usage, cache_hit=True)
                return parsed, usage

        json_mode = self.capability.json_mode if schema else JsonMode.NONE
        for attempt in range(self.max_repairs + 1):
            try:
                reply = self._call(convo, json_mode, schema_json, temperature, max_tokens, step)
            except JsonModeRejected as exc:
                # The provider refused the model's JSON: use the text it gives back.
                reply = RawReply(exc.text)
                json_mode = JsonMode.NONE
            usage.calls += 1
            usage.prompt_tokens += reply.prompt_tokens or 0
            usage.completion_tokens += reply.completion_tokens or 0
            usage.latency_s += reply.latency_s
            parsed = _validate(reply.text, schema)
            if not isinstance(parsed, Exception):
                self.services.cache.put(key, reply.text, self.label)
                usage.repairs = attempt
                return parsed, usage
            if attempt < self.max_repairs:
                convo = convo + [
                    {"role": "assistant", "content": reply.text or "(empty reply)"},
                    {
                        "role": "user",
                        "content": "Your reply is not valid: "
                        f"{parsed}. Reply again with one corrected JSON object only.",
                    },
                ]
        raise InvalidStructuredReply(
            f"{self.label}: reply still invalid after {self.max_repairs} repairs ({parsed})"
        )

    # ---------------------------------------------------------------- internal

    def _call(self, convo, json_mode, schema_json, temperature, max_tokens, step) -> RawReply:
        if self.services.budget:
            self.services.budget.consume()
        reservation = None
        if self.limiter:
            estimate = estimate_tokens(convo) + (max_tokens or DEFAULT_OUTPUT_TOKENS)
            reservation = self.limiter.acquire(estimate)
        started = self._clock()
        try:
            reply = self._send(
                convo,
                json_mode=json_mode,
                schema_json=schema_json,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except ProviderError as exc:
            latency = self._clock() - started
            if self.limiter and reservation:
                self.limiter.settle(reservation, 0)
                if isinstance(exc, RateLimited) and exc.retry_after:
                    self.limiter.penalize(exc.retry_after)
            usage = Usage(provider=self.name, model=self.model, latency_s=latency)
            self._emit(step, usage, error=type(exc).__name__)
            raise
        latency = self._clock() - started
        if self.limiter and reservation:
            actual = (reply.prompt_tokens or 0) + (reply.completion_tokens or 0)
            self.limiter.settle(reservation, actual or None)
        usage = Usage(
            provider=self.name,
            model=self.model,
            calls=1,
            prompt_tokens=reply.prompt_tokens or 0,
            completion_tokens=reply.completion_tokens or 0,
            latency_s=latency,
        )
        self._emit(step, usage)
        reply.latency_s = latency
        return reply

    def _emit(self, step: str, usage: Usage, *, cache_hit: bool = False, error: str | None = None):
        observer = self.services.observer
        if observer:
            observer(
                CallEvent(
                    step=step,
                    provider=self.name,
                    model=self.model,
                    latency_s=round(usage.latency_s, 3),
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                    cache_hit=cache_hit,
                    error=error,
                )
            )


def _with_schema_instruction(messages: list[dict], schema_json: dict | None) -> list[dict]:
    """Put the JSON schema in the system message (added if missing)."""
    msgs = [dict(m) for m in messages]
    if not schema_json:
        return msgs
    instruction = (
        "Reply with a single JSON object, with no Markdown and no commentary. "
        "It must follow this JSON Schema:\n" + json.dumps(schema_json, separators=(",", ":"))
    )
    if msgs and msgs[0].get("role") == "system":
        msgs[0]["content"] = f"{msgs[0]['content']}\n\n{instruction}"
    else:
        msgs.insert(0, {"role": "system", "content": instruction})
    return msgs


def _validate(text: str, schema: type[BaseModel] | None) -> BaseModel | str | Exception:
    """Return the parsed model, the text (no schema), or the error to send back."""
    if schema is None:
        return text
    try:
        return schema.model_validate(parse_json_object(text))
    except ValueError as exc:  # also covers pydantic ValidationError
        if isinstance(exc, ValidationError):
            errors = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
            )
            return ValueError(f"schema errors: {errors}")
        return exc
