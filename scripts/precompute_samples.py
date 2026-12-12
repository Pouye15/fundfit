"""Run the real pipeline on the sample calls and fictional founders, and store the results
in samples/precomputed/ for sample mode.

Usage:
    python scripts/precompute_samples.py [call_name ...]

The run is stopped where the human must decide. An automatic "apply" is sent to checkpoint 1
only to get the drafts computed; that decision is NOT stored (the stored values contain no
decision). In sample mode the human still decides at both checkpoints.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fundfit.graph import FundFitRun  # noqa: E402
from fundfit.sample_mode import (  # noqa: E402
    list_calls,
    list_founders,
    load_call,
    load_founder,
    save_precomputed,
)
from fundfit.trace import Trace  # noqa: E402
from fundfit.wiring import deps_from_env  # noqa: E402


def main(argv: list[str]) -> int:
    calls = argv[1:] or list_calls()
    trace = Trace(ROOT / "traces" / f"precompute-{datetime.now(UTC):%Y%m%d-%H%M%S}.jsonl")
    deps = deps_from_env(trace=trace)
    results = []
    for call in calls:
        text, url = load_call(call)
        for founder in list_founders():
            run = FundFitRun(deps)
            snap = run.start(
                call_text=text, profile=load_founder(founder), call_name=call, call_url=url
            )
            n_req = len(snap.values["requirements"])
            snap = run.resume({"choice": "apply", "note": "precompute only"})
            values = snap.values
            results.append((call, founder, values))
            flagged = sum(s["unsupported"] for d in values["drafts"] for s in d["sentences"])
            total = sum(len(d["sentences"]) for d in values["drafts"])
            statuses = [v["status"] for v in values["verdicts"]]
            print(
                f"{call} x {founder}: {n_req} requirements, "
                f"met {statuses.count('met')} / not_met {statuses.count('not_met')} / "
                f"unknown {statuses.count('unknown')}, drafts {len(values['drafts'])}, "
                f"unsupported sentences {flagged} of {total}"
            )
    # Models that really answered (a configured provider can be refused and never answer).
    models = sorted({f"{e['provider']}:{e['model']}" for e in trace.events if e.get("provider")
                     and not e.get("error")})  # fmt: skip
    for call, founder, values in results:
        path = save_precomputed(
            call, founder, values, models=models, usage=trace.summary(),
            generated=f"{datetime.now(UTC):%Y-%m-%d}",
        )  # fmt: skip
        print("stored", path.relative_to(ROOT))
    print("Usage of the batch:", trace.summary(), "(cache hits cost no call)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
