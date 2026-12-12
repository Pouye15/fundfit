"""JSONL trace of one run, plus usage counters.

One JSON line per step: step name, provider, model, latency, prompt and completion
tokens, cache hit, error. No prompt, no reply and no founder text is ever written.
The Streamlit "Trace" tab reads the file with ``read_trace``.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from .providers.base import CallEvent


@dataclass
class Counters:
    calls: int = 0  # real model calls, failed ones included
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hits: int = 0
    errors: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class Trace:
    """Collects events in memory and appends them to a JSONL file when a path is given."""

    def __init__(self, path: str | Path | None = None, run_id: str | None = None):
        self.path = Path(path) if path else None
        self.run_id = run_id or uuid.uuid4().hex[:8]
        self.events: list[dict] = []
        self.counters = Counters()
        self._lock = threading.Lock()

    def _write(self, event: dict) -> None:
        with self._lock:
            self.events.append(event)
            if self.path:
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    with self.path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
                except OSError:
                    pass  # a trace that cannot be written must never stop a run

    def _base(self, step: str) -> dict:
        return {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), "run_id": self.run_id,
                "step": step}  # fmt: skip

    # Model calls: pass ``trace`` as the ``observer`` of the provider services.
    def __call__(self, event: CallEvent) -> None:
        row = self._base(event.step or "model")
        row.update(
            provider=event.provider,
            model=event.model,
            latency_s=event.latency_s,
            prompt_tokens=event.prompt_tokens,
            completion_tokens=event.completion_tokens,
            cache_hit=event.cache_hit,
            error=event.error,
        )
        with self._lock:
            c = self.counters
            if event.cache_hit:
                c.cache_hits += 1
            else:
                c.calls += 1
            c.prompt_tokens += event.prompt_tokens
            c.completion_tokens += event.completion_tokens
            c.errors += int(event.error is not None)
        self._write(row)

    def record(self, step: str, **fields) -> None:
        """A step that is not a model call (decision, export...). Keep fields free of text."""
        row = self._base(step)
        row.update(
            provider=None, model=None, latency_s=0.0, prompt_tokens=0, completion_tokens=0,
            cache_hit=False, error=None,
        )  # fmt: skip
        row.update(fields)
        self._write(row)

    @contextmanager
    def step(self, name: str, clock: Callable[[], float] = time.perf_counter) -> Iterator[None]:
        """Time a non-model step. An exception is recorded, then raised again."""
        started = clock()
        error = None
        try:
            yield
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            self.record(name, latency_s=round(clock() - started, 3), error=error)
            if error:
                with self._lock:
                    self.counters.errors += 1

    def summary(self) -> dict:
        return asdict(self.counters) | {"total_tokens": self.counters.total_tokens}


def read_trace(path: str | Path) -> list[dict]:
    """Read a trace file. Lines that are not valid JSON are skipped."""
    rows: list[dict] = []
    try:
        with Path(path).open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    return rows
