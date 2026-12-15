"""Visitor sessions and background jobs, kept in memory.

A session holds one visitor's call, facts and run. It expires after a time without use and the
number of sessions is limited, so a free server cannot be filled up. A job is one slow step
(analysis, drafting) that runs in a thread and reports its progress as events.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from fundfit.graph import FundFitRun, Snapshot
from fundfit.providers.base import CallBudget
from fundfit.schemas import FounderProfile
from fundfit.trace import Trace


class ApiError(Exception):
    """An error with a plain message that may be shown to the visitor."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Job:
    id: str
    kind: str  # analyse | draft
    started: float
    trace: Trace | None = None
    events: list[dict] = field(default_factory=list)
    state: str = "running"  # running | done | error
    finished: float | None = None
    error: str | None = None
    offer_examples: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def emit(self, type_: str, **data) -> None:
        with self._lock:
            self.events.append({"id": len(self.events) + 1, "type": type_, "data": data})

    def after(self, last_id: int) -> list[dict]:
        with self._lock:
            return list(self.events[last_id:])

    def finish(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.finished = clock()
        self.state = "done"
        self.emit("done")

    def fail(self, message: str, *, offer_examples: bool = False, clock=time.monotonic) -> None:
        self.finished = clock()
        self.error, self.offer_examples = message, offer_examples
        self.state = "error"
        self.emit("error", message=message, offer_examples=offer_examples)


@dataclass
class Session:
    id: str
    touched: float
    budget: CallBudget | None = None  # kept across "start over"
    call_text: str = ""
    call_url: str = ""
    call_name: str = "My funding call"
    profile: FounderProfile | None = None
    run: FundFitRun | None = None
    snap: Snapshot | None = None
    trace: Trace | None = None
    sample: dict | None = None
    job: Job | None = None
    generation: int = 0  # a job that finishes after "start over" must not write its result
    elapsed_s: float = 0.0
    fetches: int = 0
    lock: threading.RLock = field(default_factory=threading.RLock)

    @property
    def busy(self) -> bool:
        return self.job is not None and self.job.state == "running"

    def reset(self) -> None:
        """Like the Streamlit "Start over": the call budget stays, the rest goes."""
        self.call_text, self.call_url, self.call_name = "", "", "My funding call"
        self.profile = self.run = self.snap = self.trace = self.sample = self.job = None
        self.elapsed_s = 0.0
        self.fetches = 0
        self.generation += 1


class SessionStore:
    def __init__(
        self,
        *,
        ttl_s: int = 3600,
        max_sessions: int = 200,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions
        self.clock = clock
        self._items: dict[str, Session] = {}
        self._lock = threading.Lock()

    def _sweep(self) -> None:
        now = self.clock()
        for sid in [k for k, s in self._items.items() if now - s.touched > self.ttl_s]:
            if not self._items[sid].busy:
                del self._items[sid]

    def create(self) -> Session:
        with self._lock:
            self._sweep()
            if len(self._items) >= self.max_sessions:
                raise ApiError(503, "This free demo is busy right now. Try again in a few minutes.")
            session = Session(id=secrets.token_urlsafe(18), touched=self.clock())
            self._items[session.id] = session
            return session

    def get(self, sid: str) -> Session:
        with self._lock:
            self._sweep()
            session = self._items.get(sid)
            if session is None:
                raise ApiError(404, "This session has ended. Start again.")
            session.touched = self.clock()
            return session

    def drop(self, sid: str) -> None:
        with self._lock:
            self._items.pop(sid, None)

    def __len__(self) -> int:
        return len(self._items)
