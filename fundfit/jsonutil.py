"""Lenient JSON parsing for model replies."""

from __future__ import annotations

import json
import re


def parse_json_object(text: str) -> dict:
    """Parse a JSON object from a model reply.

    Tolerates a Markdown fence or a short sentence around the object.
    Raises ValueError when no JSON object can be read.
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("the reply is empty")
    candidates = [text]
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        candidates.append(fence.group(1).strip())
    if "{" in text and "}" in text:
        candidates.append(text[text.index("{") : text.rindex("}") + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("the reply is not a valid JSON object")
