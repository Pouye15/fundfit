"""On-disk cache of model replies, keyed by (provider:model, prompt hash).

Only the validated reply text is stored, never the prompt. Identical runs are
repeatable and cost no call. The directory is local and ignored by git.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path


def prompt_key(label: str, messages: list[dict], temperature: float, extra: str = "") -> str:
    payload = json.dumps(
        {"label": label, "messages": messages, "temperature": temperature, "extra": extra},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class DiskCache:
    def __init__(self, directory: str | Path | None = ".cache/llm", enabled: bool = True):
        self.directory = Path(directory) if directory else None
        self.enabled = enabled and self.directory is not None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> DiskCache:
        """Cache on locally. Off when ``FUNDFIT_CACHE=off`` or on a hosted app.

        A hosted app is shared by many visitors: a cache there could hand one
        visitor's reply to another, so ``FUNDFIT_HOSTED=1`` turns it off.
        """
        env = os.environ if env is None else env
        falsy = {"off", "0", "false", "no"}
        truthy = {"on", "1", "true", "yes"}
        off = env.get("FUNDFIT_CACHE", "on").lower() in falsy
        hosted = env.get("FUNDFIT_HOSTED", "").lower() in truthy
        return cls(env.get("FUNDFIT_CACHE_DIR", ".cache/llm"), enabled=not (off or hosted))

    def _path(self, key: str) -> Path:
        assert self.directory is not None
        return self.directory / f"{key}.json"

    def get(self, key: str) -> str | None:
        if not self.enabled:
            return None
        try:
            data = json.loads(self._path(key).read_text(encoding="utf-8"))
            text = data["text"]
        except (OSError, ValueError, KeyError, TypeError):
            return None  # missing or corrupt entry: treated as a miss
        return text if isinstance(text, str) else None

    def put(self, key: str, text: str, label: str = "") -> None:
        if not self.enabled:
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"label": label, "text": text}, fh, ensure_ascii=False)
            os.replace(tmp, self._path(key))
        except OSError:
            pass  # a cache that cannot be written must never break a run
