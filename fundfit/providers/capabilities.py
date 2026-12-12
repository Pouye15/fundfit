"""What each model is known to accept for structured output.

Provider-side structured output is never trusted: every reply is validated with
Pydantic anyway. This table only decides which request option to send.
Unknown models get ``NONE`` (schema in the prompt, lenient parsing, repair loop).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class JsonMode(StrEnum):
    SCHEMA = "json_schema"  # strict JSON schema enforced by the provider
    OBJECT = "json_object"  # provider guarantees syntactically valid JSON only
    NONE = "none"  # no structured output option


@dataclass(frozen=True)
class Capability:
    json_mode: JsonMode
    note: str = ""


CAPABILITIES: dict[tuple[str, str], Capability] = {
    ("groq", "openai/gpt-oss-120b"): Capability(JsonMode.OBJECT, "measured OK 2026-12-11"),
    ("groq", "openai/gpt-oss-20b"): Capability(
        JsonMode.NONE, "json_object rejected its output twice on 2026-12-11 (HTTP 400)"
    ),
    ("groq", "qwen/qwen3.8-27b"): Capability(JsonMode.NONE, "1,000 output tokens/min: too small"),
    ("gemini", "gemini-2.5-flash"): Capability(
        JsonMode.OBJECT, "documented; not measured (free tier refused for this key)"
    ),
    ("gemini", "gemini-3.5-flash"): Capability(
        JsonMode.OBJECT, "documented; not measured (free tier refused for this key)"
    ),
    ("openrouter", "nvidia/nemotron-3.5-super-vl:free"): Capability(
        JsonMode.OBJECT, "measured OK 2026-12-11"
    ),
    ("openrouter", "google/gemma-4-31b-it:free"): Capability(
        JsonMode.NONE, "not measured yet (rate-limited upstream on 2026-12-11)"
    ),
}

DEFAULT = Capability(JsonMode.NONE, "unknown model")


def capability_for(provider: str, model: str) -> Capability:
    return CAPABILITIES.get((provider, model), DEFAULT)
