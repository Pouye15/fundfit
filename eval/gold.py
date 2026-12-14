"""Gold lists: what a person finds in a call, by hand, with the time it took.

Usage:
    python -m eval.gold template   # create the missing empty forms (never overwrites)
    python -m eval.gold check      # check the filled forms (quotes, ids, values)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import get_args

import yaml

from eval import evidence
from fundfit.citations import find_quote
from fundfit.sample_mode import list_calls, list_founders
from fundfit.schemas import RequirementKind

GOLD_DIR = Path(__file__).resolve().parent / "gold"
KINDS = get_args(RequirementKind)
STATUSES = ("met", "not_met", "unknown")
OVERALL = ("eligible", "not_eligible", "unclear")
CASE_MINUTES = (
    "manual_minutes",
    "manual_drafting_minutes",
    "assisted_review_minutes",
    "assisted_drafts_minutes",
)


def template(call: str, founders: list[str]) -> str:
    blocks = "".join(
        f"""  {name}:
    manual_minutes: null            # decide every verdict below by hand
    overall: null                   # eligible | not_eligible | unclear
    verdicts: {{}}                    # e.g. {{G1: met, G2: unknown}}  (no deadlines)
    manual_drafting_minutes: null   # optional: write the 5 answers by hand
    assisted_review_minutes: null   # later: check FundFit's requirements and verdicts, decide
    assisted_drafts_minutes: null   # later: review FundFit's 5 drafts
"""
        for name in founders
    )
    return f"""# Gold list for one call, filled BY HAND. Read eval/gold/README.md first.
# Fill the "manual" parts BEFORE looking at any FundFit result for this call.
call: {call}
filled_by: ""                       # initials are enough
date: ""                            # YYYY-MM-DD
seen_fundfit_output_before: null    # true or false: it changes how the numbers are read
requirements_minutes: null          # stopwatch: read the call and write the list below
requirements: []
# requirements:
#   - id: G1
#     quote: "one sentence or list item copied from samples/calls/{call}.txt"
#     kind: eligibility             # {" | ".join(KINDS)}
#     soft: false                   # true for a preference ("ideally", "preferably")
founders:
{blocks}"""


def write_templates(folder: Path = GOLD_DIR) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    for call in list_calls():
        path = folder / f"{call}.yaml"
        if not path.exists():  # never overwrite what a person wrote
            path.write_text(template(call, list_founders()), encoding="utf-8")
            created.append(path)
    return created


def load_gold(call: str, folder: Path = GOLD_DIR) -> dict | None:
    path = folder / f"{call}.yaml"
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8")) or None


def is_filled(gold: dict | None) -> bool:
    return bool(gold and gold.get("requirements"))


def check_gold(gold: dict, call_text) -> list[str]:
    """``call_text`` is the text, or an ``eval.evidence`` record when it is not downloaded."""
    """Problems of one filled form, in words. An empty list means it can be used."""
    problems: list[str] = []
    ids: set[str] = set()
    for r in gold.get("requirements") or []:
        rid = str(r.get("id"))
        if rid in ids:
            problems.append(f"{rid}: id used twice")
        ids.add(rid)
        if r.get("kind") not in KINDS:
            problems.append(f"{rid}: kind must be one of {', '.join(KINDS)}")
        quote = str(r.get("quote") or "")
        found = (
            find_quote(call_text, quote) if isinstance(call_text, str) else call_text.span(quote)
        )
        if found is None:
            problems.append(f"{rid}: the quote is not found in the call text")
    for name, case in (gold.get("founders") or {}).items():
        case = case or {}
        if case.get("overall") not in (None, *OVERALL):
            problems.append(f"{name}: overall must be one of {', '.join(OVERALL)}")
        for rid, status in (case.get("verdicts") or {}).items():
            if str(rid) not in ids:
                problems.append(f"{name}: verdict for unknown id {rid}")
            if status not in STATUSES:
                problems.append(f"{name}: {rid} must be one of {', '.join(STATUSES)}")
        for key in CASE_MINUTES:
            if case.get(key) is not None and not isinstance(case[key], int | float):
                problems.append(f"{name}: {key} must be a number of minutes")
    minutes = gold.get("requirements_minutes")
    if minutes is not None and not isinstance(minutes, int | float):
        problems.append("requirements_minutes must be a number")
    return problems


def quote_notes(gold: dict, call_text) -> list[str]:
    """Not errors: quotes found more than once, where only the first place is used."""
    notes = []
    for r in gold.get("requirements") or []:
        quote = " ".join(str(r.get("quote") or "").split()).casefold()
        if isinstance(call_text, str):
            times = " ".join(call_text.split()).casefold().count(quote) if quote else 0
        else:
            times = call_text.times(str(r.get("quote") or ""))
        if times > 1:
            notes.append(f"{r.get('id')}: the quote appears {times} times; the first one is used")
    return notes


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "check"
    if command == "template":
        created = write_templates()
        print(f"Created {len(created)} empty form(s) in eval/gold/.")
        return 0
    bad = filled = 0
    for call in list_calls():
        gold = load_gold(call)
        if not is_filled(gold):
            print(f"{call}: not filled")
            continue
        filled += 1
        ev = evidence.load(call)
        try:
            problems = check_gold(gold, ev)
            notes = quote_notes(gold, ev)
        except evidence.CallTextMissing as exc:
            bad += 1
            print(f"{call}: not checked. {exc}")
            continue
        bad += bool(problems)
        print(f"{call}: " + ("OK" if not problems else "\n  " + "\n  ".join(problems)))
        for note in notes:
            print(f"  note: {note}")
    print(f"{filled} form(s) filled, {bad} with problems.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
