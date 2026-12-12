"""Fallback chain: try providers in order, with backoff on temporary errors."""

from __future__ import annotations

import time
from collections.abc import Callable

from pydantic import BaseModel

from .base import Provider, Usage
from .errors import (
    AllProvidersFailed,
    AuthError,
    CallLimitReached,
    ProviderError,
)


class FallbackChain:
    """Same ``chat`` signature as a provider. ``usage`` tells which provider answered.

    - 429, 5xx and timeouts: retry the same provider after a pause (exponential
      backoff), then move to the next provider.
    - A refused key or free tier (``AuthError``): the provider is disabled for the
      rest of the session.
    - A provider that kept failing (429, 5xx, timeouts) rests for ``cooldown`` seconds: it is
      tried last, so the next questions do not wait for it again.
    - Any other provider error: move to the next provider.
    - The session call limit is never swallowed.
    """

    def __init__(
        self,
        providers: list[Provider],
        *,
        attempts: int = 2,
        base_delay: float = 1.0,
        max_delay: float = 20.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        cooldown: float = 30.0,
    ):
        if not providers:
            raise ValueError("a fallback chain needs at least one provider")
        self.providers = providers
        self.attempts = attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self._sleep = sleep
        self._clock = clock
        self.cooldown = cooldown
        self._resting: dict[str, float] = {}  # label -> time until which it is tried last
        self.errors: list[tuple[str, str]] = []  # (label, message) of every failure

    @property
    def label(self) -> str:
        return self.providers[0].label

    def chat(
        self,
        messages: list[dict],
        schema: type[BaseModel] | None = None,
        temperature: float = 0,
        *,
        max_tokens: int | None = None,
        step: str = "",
    ) -> tuple[BaseModel | str, Usage]:
        failures: list[tuple[str, str]] = []
        for provider in self._ordered():
            for attempt in range(self.attempts):
                try:
                    return provider.chat(
                        messages, schema, temperature, max_tokens=max_tokens, step=step
                    )
                except CallLimitReached:
                    raise
                except AuthError as exc:
                    provider.disabled = True
                    failures.append((provider.label, str(exc)))
                    break
                except ProviderError as exc:
                    failures.append((provider.label, str(exc)))
                    if not exc.retryable:
                        break
                    if attempt + 1 >= self.attempts:
                        self._resting[provider.label] = self._clock() + self.cooldown
                        break
                    delay = self._delay(exc, attempt)
                    if delay is None:  # the provider asks for a very long pause
                        break
                    self._sleep(delay)
        self.errors.extend(failures)
        raise AllProvidersFailed(failures)

    def _ordered(self) -> list[Provider]:
        """Usable providers: those not resting first, then the resting ones."""
        now = self._clock()
        usable = [p for p in self.providers if not p.disabled]
        ready = [p for p in usable if self._resting.get(p.label, 0) <= now]
        return ready + [p for p in usable if p not in ready]

    def _delay(self, exc: ProviderError, attempt: int) -> float | None:
        asked = getattr(exc, "retry_after", None)
        if asked:
            return asked if asked <= self.max_delay else None
        return min(self.base_delay * (2**attempt), self.max_delay)
