"""Run the real pipeline on every stored call and fictional founder, and keep what happened.

Usage:
    python -m eval.run_eval                  # run what is missing or out of date
    # safe to stop and start again: finished items are kept, incomplete ones are not stored
    python -m eval.run_eval --force NAME     # run one call again

The disk cache is off, so times and token counts are real. Times include waiting for the free
rate limits, as a user would. Results go to eval/results/, and the drafts are also stored as
precomputed examples (samples/precomputed/) so people can review exactly what was measured.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from fundfit.checks import check_draft
from fundfit.draft import DEFAULT_QUESTIONS, draft_answers
from fundfit.extract import merge_candidates, run_models
from fundfit.match import match_requirements
from fundfit.sample_mode import (
    list_calls,
    list_founders,
    load_call,
    load_founder,
    save_precomputed,
)
from fundfit.schemas import FounderProfile, Requirement
from fundfit.trace import Trace
from fundfit.wiring import deps_from_env

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
REVIEW = ROOT / "eval" / "review" / "draft_sentences.csv"
ABLATIONS_PER_CASE = 2  # each one costs a model call
MATCHER_VERSION = 2  # 1: the matcher saw only the quote; 2: quote and meaning
REVIEW_FIELDS = [
    "call", "founder", "question", "sentence", "cited_facts", "flagged", "human_supported",
]  # fmt: skip


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def read(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


FAILURE_MARKS = ("did not answer",)  # wording of extract.py, match.py and draft.py


class Incomplete(RuntimeError):
    """A model could not be reached: what we have is not a measurement, so nothing is kept."""


def require_complete(warnings: list[str]) -> None:
    failed = [w for w in warnings if any(mark in w for mark in FAILURE_MARKS)]
    if failed:
        raise Incomplete(failed[0][:300])


def usage_since(trace: Trace, start: int) -> dict:
    """Model calls made since event number ``start``: counts, tokens, model time, who answered."""
    rows = [e for e in trace.events[start:] if e.get("provider")]
    return {
        "calls": sum(not e["cache_hit"] for e in rows),
        "errors": sum(e["error"] is not None for e in rows),
        "prompt_tokens": sum(e["prompt_tokens"] for e in rows),
        "completion_tokens": sum(e["completion_tokens"] for e in rows),
        "model_seconds": round(sum(e["latency_s"] for e in rows), 1),
        "answered_by": sorted({f"{e['provider']}:{e['model']}" for e in rows if not e["error"]}),
    }


def ablation(requirements, verdicts, profile: FounderProfile, chat) -> list[dict]:
    """Remove the facts a verdict cites, ask again: without them it should become unknown."""
    by_id = {r.id: r for r in requirements}
    decided = [v for v in verdicts if v.status != "unknown" and v.fact_ids]
    decided.sort(key=lambda v: (len(v.fact_ids), v.requirement_id))
    out = []
    for v in decided[:ABLATIONS_PER_CASE]:
        left = [f for f in profile.fact_table() if f.id not in v.fact_ids]
        again = match_requirements(
            [by_id[v.requirement_id]], FounderProfile(facts=left), chat, step="ablation"
        ).verdicts[0]
        if again.status == "unknown" and again.forced and "could not be reached" in again.reason:
            continue  # a failed call is not a measurement
        out.append(
            {
                "requirement_id": v.requirement_id,
                "before": v.status,
                "removed": v.fact_ids,
                "after": again.status,
                "after_cites": again.fact_ids,
            }
        )
    return out


def run_call(call: str, deps, trace: Trace) -> dict:
    text, url = load_call(call)
    mark, started = len(trace.events), time.perf_counter()
    result = merge_candidates(text, run_models(text, deps.extractors))
    require_complete(result.warnings)
    if len(result.stats) < 2:
        raise Incomplete("only one model answered: agreement cannot be measured")
    data = {
        "call": call,
        "url": url,
        "date": f"{datetime.now(UTC):%Y-%m-%d}",
        "call_sha": sha(text),
        "characters": len(text),
        "seconds": round(time.perf_counter() - started, 1),
        "usage": usage_since(trace, mark),
        "extraction": result.model_dump(mode="json"),
    }
    for old in RESULTS.glob(f"{call}__*.json"):
        old.unlink()  # they were computed from the previous requirements
    write(RESULTS / f"{call}.json", data)
    return data


def run_case(call: str, founder: str, extraction: dict, deps, trace: Trace) -> dict:
    text, url = load_call(call)
    profile = load_founder(founder)
    requirements = [Requirement.model_validate(r) for r in extraction["extraction"]["requirements"]]
    mark, t0 = len(trace.events), time.perf_counter()
    matched = match_requirements(requirements, profile, deps.matcher)
    t1, match_usage = time.perf_counter(), usage_since(trace, mark)
    mark = len(trace.events)
    drafted = draft_answers(DEFAULT_QUESTIONS, profile, deps.drafter)
    drafts = [check_draft(d, profile.fact_table()) for d in drafted.drafts]
    t2, draft_usage = time.perf_counter(), usage_since(trace, mark)
    require_complete(matched.warnings + drafted.warnings)
    mark = len(trace.events)
    removed = ablation(requirements, matched.verdicts, profile, deps.matcher)
    data = {
        "call": call,
        "founder": founder,
        "date": f"{datetime.now(UTC):%Y-%m-%d}",
        "call_sha": extraction["call_sha"],
        "matcher": MATCHER_VERSION,
        "seconds": {"match": round(t1 - t0, 1), "draft": round(t2 - t1, 1)},
        "usage": {"match": match_usage, "draft": draft_usage},
        "ablation_usage": usage_since(trace, mark),
        "verdicts": [v.model_dump() for v in matched.verdicts],
        "drafts": [d.model_dump() for d in drafts],
        "match_warnings": matched.warnings,
        "draft_warnings": drafted.warnings,
        "ablation": removed,
    }
    store_case(data, extraction, profile, trace)
    return data


def store_case(data: dict, extraction: dict, profile: FounderProfile, trace: Trace) -> None:
    """Keep the measured case, and the same thing as a sample-mode example."""
    call, founder = data["call"], data["founder"]
    write(RESULTS / f"{call}__{founder}.json", data)
    ex = extraction["extraction"]
    usages = (extraction["usage"], data["usage"]["match"], data["usage"]["draft"])
    save_precomputed(
        call,
        founder,
        {
            "call_name": call,
            "call_url": extraction["url"],
            "profile": profile.model_dump(),
            "questions": DEFAULT_QUESTIONS,
            "requirements": ex["requirements"],
            "rejected": ex["rejected"],
            "extraction": {k: v for k, v in ex.items() if k not in ("requirements", "rejected")},
            "verdicts": data["verdicts"],
            "match_warnings": data["match_warnings"],
            "drafts": data["drafts"],
            "draft_warnings": data.get("draft_warnings", []),
        },
        models=sorted({m for u in usages for m in u["answered_by"]}),
        usage=trace.summary(),
        generated=data["date"],
    )


def rematch_case(case: dict, extraction: dict, deps, trace: Trace) -> dict:
    """Matching and the missing-fact test again; requirements and drafts stay as measured."""
    profile = load_founder(case["founder"])
    requirements = [Requirement.model_validate(r) for r in extraction["extraction"]["requirements"]]
    mark, t0 = len(trace.events), time.perf_counter()
    matched = match_requirements(requirements, profile, deps.matcher)
    seconds, usage = round(time.perf_counter() - t0, 1), usage_since(trace, mark)
    require_complete(matched.warnings)
    mark = len(trace.events)
    removed = ablation(requirements, matched.verdicts, profile, deps.matcher)
    data = {
        **case,
        "date": f"{datetime.now(UTC):%Y-%m-%d}",
        "matcher": MATCHER_VERSION,
        "rematch_seconds": seconds,  # "seconds" keeps the times of the first full run
        "usage": {**case["usage"], "match": usage},
        "ablation_usage": usage_since(trace, mark),
        "verdicts": [v.model_dump() for v in matched.verdicts],
        "match_warnings": matched.warnings,
        "ablation": removed,
    }
    store_case(data, extraction, profile, trace)
    return data


def update_review_sheet(cases: list[dict], path: Path | None = None) -> None:
    """Rewrite the sheet, keeping what a person already wrote for unchanged sentences."""
    path = path or REVIEW
    judged = {}
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                key = (row["call"], row["founder"], row["sentence"])
                judged[key] = row.get("human_supported", "")
    rows = []
    for case in cases:
        facts = {f.id: f.text for f in load_founder(case["founder"]).fact_table()}
        for draft in case["drafts"]:
            for s in draft["sentences"]:
                key = (case["call"], case["founder"], s["text"])
                rows.append(
                    {
                        "call": case["call"],
                        "founder": case["founder"],
                        "question": draft["question"],
                        "sentence": s["text"],
                        "cited_facts": " | ".join(
                            f"{i}: {facts.get(i, '?')}" for i in s["fact_ids"]
                        ),
                        "flagged": "yes" if s["unsupported"] else "no",
                        "human_supported": judged.get(key, ""),
                    }
                )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, REVIEW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the evaluation with real models.")
    ap.add_argument("--force", action="append", default=[], help="call name to run again")
    ap.add_argument(
        "--rematch", action="store_true", help="redo matching only, on the stored requirements"
    )
    args = ap.parse_args(argv)
    env = dict(os.environ, FUNDFIT_CACHE="off", FUNDFIT_MAX_CALLS="400")
    trace = Trace(ROOT / "traces" / f"eval-{datetime.now(UTC):%Y%m%d-%H%M%S}.jsonl")
    deps = deps_from_env(env, trace)
    cases, missing = [], []
    for call in list_calls():
        text, _ = load_call(call)
        stored = read(RESULTS / f"{call}.json")
        fresh = bool(stored) and stored["call_sha"] == sha(text) and call not in args.force
        if not fresh:
            print(f"{call}: reading the call...", flush=True)
            try:
                stored = run_call(call, deps, trace)
            except Incomplete as exc:
                print(f"{call}: INCOMPLETE, not stored ({exc})", flush=True)
                missing.append(call)
                continue
        print(
            f"{call}: {len(stored['extraction']['requirements'])} requirements, "
            f"{stored['seconds']} s",
            flush=True,
        )
        for founder in list_founders():
            case = read(RESULTS / f"{call}__{founder}.json")
            current = bool(case) and fresh and case["call_sha"] == sha(text)
            if current and (args.rematch or case.get("matcher") != MATCHER_VERSION):
                try:
                    case = rematch_case(case, stored, deps, trace)
                except Incomplete as exc:
                    print(f"  {founder}: INCOMPLETE, previous result kept ({exc})", flush=True)
                    missing.append(f"{call} x {founder}")
                    cases.append(case)
                    continue
            elif not current:
                try:
                    case = run_case(call, founder, stored, deps, trace)
                except Incomplete as exc:
                    print(f"  {founder}: INCOMPLETE, not stored ({exc})", flush=True)
                    missing.append(f"{call} x {founder}")
                    continue
            cases.append(case)
            print(f"  {founder}: done {case['seconds']}", flush=True)
    update_review_sheet(cases)
    print("Batch usage:", trace.summary())
    if missing:
        print(f"{len(missing)} item(s) still missing: run `make eval` again later.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
