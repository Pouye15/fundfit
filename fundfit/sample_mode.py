"""Sample calls, fictional founders and precomputed results (sample mode).

Precomputed results were produced by a real run of the pipeline and are always shown as
"precomputed". They stop where the human must decide: the two checkpoints are still real.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from .schemas import FounderProfile

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
PRECOMPUTED_KEYS = (
    "call_name",
    "call_url",
    "profile",
    "questions",
    "requirements",
    "rejected",
    "extraction",
    "verdicts",
    "match_warnings",
    "drafts",
    "draft_warnings",
)


def list_calls(root: Path = SAMPLES_DIR) -> list[str]:
    return sorted(p.stem for p in (root / "calls").glob("*.txt"))


def load_call(name: str, root: Path = SAMPLES_DIR) -> tuple[str, str]:
    """Return ``(text, source_url)`` of a stored public call."""
    text = (root / "calls" / f"{name}.txt").read_text(encoding="utf-8")
    url_file = root / "calls" / f"{name}.url"
    return text, url_file.read_text(encoding="utf-8").strip() if url_file.exists() else ""


def list_founders(root: Path = SAMPLES_DIR) -> list[str]:
    return sorted(p.stem for p in (root / "founders").glob("*.yaml"))


def load_founder(name: str, root: Path = SAMPLES_DIR) -> FounderProfile:
    data = yaml.safe_load((root / "founders" / f"{name}.yaml").read_text(encoding="utf-8"))
    return FounderProfile.model_validate(data)


def precomputed_path(call: str, founder: str, root: Path = SAMPLES_DIR) -> Path:
    return root / "precomputed" / f"{call}__{founder}.json"


def list_precomputed(root: Path = SAMPLES_DIR) -> list[tuple[str, str]]:
    pairs = []
    for p in sorted((root / "precomputed").glob("*__*.json")):
        call, _, founder = p.stem.partition("__")
        pairs.append((call, founder))
    return pairs


def save_precomputed(
    call: str,
    founder: str,
    values: dict,
    *,
    models: list[str],
    usage: dict,
    generated: str,
    root: Path = SAMPLES_DIR,
) -> Path:
    """Store a run stopped at the second checkpoint (drafts ready, no human decision)."""
    payload = {
        "precomputed": True,
        "generated": generated,
        "call": call,
        "founder": founder,
        "models": models,  # models that really answered during the batch
        "batch_usage": usage,  # total of the whole batch that produced all the files
        "values": {k: values[k] for k in PRECOMPUTED_KEYS if k in values},
    }
    path = precomputed_path(call, founder, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_precomputed(call: str, founder: str, root: Path = SAMPLES_DIR) -> dict | None:
    """The stored run, ready for ``FundFitRun.seed``, or None when there is none."""
    path = precomputed_path(call, founder, root)
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    text, _ = load_call(call, root)
    payload["values"]["call_text"] = text
    return payload
