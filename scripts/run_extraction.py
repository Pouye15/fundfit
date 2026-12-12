"""Run the dual-model extraction on a stored call with the providers found in the environment.

Usage:
    python scripts/run_extraction.py [samples/calls/google_startups_africa.txt]

Prints the requirements, the rejected quotes, the usage and the models that answered.
Replies are cached on disk (.cache/llm), so a second run makes no model call.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fundfit.extract import extract_requirements  # noqa: E402
from fundfit.providers.registry import (  # noqa: E402
    build_providers,
    default_services,
    extraction_chains,
)

DEFAULT_CALL = ROOT / "samples" / "calls" / "google_startups_africa.txt"


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else DEFAULT_CALL
    text = path.read_text(encoding="utf-8")
    events = []
    services = default_services(observer=events.append)
    providers = build_providers(services=services)
    if not providers:
        print("No provider key found in the environment (see .env.example).")
        return 1
    print("Providers:", ", ".join(p.label for p in providers))
    started = time.perf_counter()
    result = extract_requirements(text, extraction_chains(providers))
    elapsed = time.perf_counter() - started

    print(f"\n{len(result.requirements)} requirements ({elapsed:.1f} s)")
    for r in result.requirements:
        who = "+".join(m.split(":")[0] for m in r.found_by)
        flag = " approx" if r.approx else ""
        print(f"  {r.id:<4} {r.kind:<11} {r.confidence:<6} {who:<16}{flag} {r.quote[:80]!r}")
    print(f"\nRejected: {len(result.rejected)}")
    for r in result.rejected:
        print(f"  {r.found_by} {r.quote[:80]!r} -> {r.reason}")
    print("\nPer model:")
    for label, s in result.stats.items():
        print(f"  {label}: {s.model_dump()}")
    high = sum(r.confidence == "high" for r in result.requirements)
    print(f"\nHigh confidence: {high} of {len(result.requirements)}")
    print(
        f"Model calls: {result.calls}, cache hits: {result.cache_hits}, "
        f"tokens in/out: {result.prompt_tokens}/{result.completion_tokens}"
    )
    errors = [e for e in events if e.error]
    for e in errors:
        print(f"  error on {e.provider}:{e.model}: {e.error}")
    for w in result.warnings:
        print("Warning:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
