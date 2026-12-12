"""Scripted fake provider for tests (no network)."""

from __future__ import annotations

from collections.abc import Callable

from .base import Provider, RawReply
from .capabilities import Capability, JsonMode

Step = str | Exception | Callable[[list[dict]], str]


class FakeProvider(Provider):
    """Plays a list of replies in order. An exception in the list is raised.

    ``calls`` keeps every message list it received, so tests can check prompts.
    """

    def __init__(
        self,
        name: str = "fake",
        model: str = "fake-1",
        script: list[Step] | None = None,
        *,
        tokens: tuple[int, int] = (100, 50),
        json_mode: JsonMode = JsonMode.OBJECT,
        **kwargs,
    ):
        self.name = name
        super().__init__(model, Capability(json_mode, "fake"), **kwargs)
        self.script: list[Step] = list(script or [])
        self.tokens = tokens
        self.calls: list[list[dict]] = []
        self.json_modes: list[JsonMode] = []

    def _send(self, messages, *, json_mode, schema_json, temperature, max_tokens) -> RawReply:
        self.calls.append([dict(m) for m in messages])
        self.json_modes.append(json_mode)
        if not self.script:
            raise AssertionError(f"{self.label}: script exhausted")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        text = step(messages) if callable(step) else step
        return RawReply(text, *self.tokens)
