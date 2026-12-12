"""Client-side rate limiter: sliding windows on tokens and requests.

Each provider gets its own limiter (for example Groq: 8,000 tokens per minute and
1,000 requests per day on the free tier). ``acquire`` reserves an estimated number of
tokens and sleeps until the request fits. ``settle`` replaces the estimate with the real
count. Counters live in memory only.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from .errors import RateLimited, RequestTooLarge


@dataclass(frozen=True)
class Window:
    seconds: float
    max_tokens: int | None = None
    max_requests: int | None = None


class Reservation:
    __slots__ = ("t", "tokens")

    def __init__(self, t: float, tokens: int):
        self.t = t
        self.tokens = tokens


class RateLimiter:
    def __init__(
        self,
        windows: list[Window],
        *,
        max_wait: float = 90.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.windows = windows
        self.max_wait = max_wait
        self._clock = clock
        self._sleep = sleep
        self._entries: deque[Reservation] = deque()
        self._blocked_until = 0.0
        self._lock = threading.Lock()

    def _wait_needed(self, now: float, tokens: int) -> float:
        wait = max(0.0, self._blocked_until - now)
        for w in self.windows:
            inside = [e for e in self._entries if e.t > now - w.seconds]
            if w.max_tokens is not None:
                excess = sum(e.tokens for e in inside) + tokens - w.max_tokens
                acc = 0
                for e in inside:  # oldest first
                    acc += e.tokens
                    if acc >= excess > 0:
                        wait = max(wait, e.t + w.seconds - now)
                        break
            if w.max_requests is not None and len(inside) + 1 > w.max_requests:
                oldest_to_expire = inside[len(inside) - w.max_requests]
                wait = max(wait, oldest_to_expire.t + w.seconds - now)
        return wait

    def acquire(self, tokens: int) -> Reservation:
        for w in self.windows:
            if w.max_tokens is not None and tokens > w.max_tokens:
                raise RequestTooLarge(
                    f"request needs about {tokens} tokens, the limit is {w.max_tokens} "
                    f"per {w.seconds:g} s"
                )
        while True:
            with self._lock:
                now = self._clock()
                horizon = max(w.seconds for w in self.windows) if self.windows else 0
                while self._entries and self._entries[0].t <= now - horizon:
                    self._entries.popleft()
                wait = self._wait_needed(now, tokens)
                if wait <= 0:
                    entry = Reservation(now, tokens)
                    self._entries.append(entry)
                    return entry
            if wait > self.max_wait:
                raise RateLimited(f"client-side limit: wait of {wait:.0f} s needed", wait)
            self._sleep(wait + 0.01)

    def settle(self, reservation: Reservation, actual_tokens: int | None) -> None:
        """Replace the estimate by the real token count (0 when the call failed)."""
        if actual_tokens is not None:
            with self._lock:
                reservation.tokens = actual_tokens

    def penalize(self, seconds: float) -> None:
        """The provider asked us to wait (HTTP 429 with Retry-After)."""
        with self._lock:
            self._blocked_until = max(self._blocked_until, self._clock() + seconds)
