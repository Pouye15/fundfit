"""Pure functions that turn stored results and gold lists into numbers."""

from __future__ import annotations

import re
from collections import Counter

from fundfit.citations import find_quote

MIN_OVERLAP = 0.5  # share of the shorter quote that must be common to call two spans the same


_EXCLUSION = re.compile(
    r"not eligible|non-eligible|ineligible|not accepted|excluded|disqualif", re.I
)


def is_exclusion(requirement: dict) -> bool:
    """True when the requirement says who is left out (its quote or its paraphrase)."""
    text = f"{requirement['quote']} {requirement.get('text', '')}".replace("\u2011", "-")
    return bool(_EXCLUSION.search(text))


def pct(part: int, whole: int) -> str:
    """'3/4 (75%)', or 'not measurable' when there is nothing to divide by."""
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "not measurable"


def overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    shortest = min(a[1] - a[0], b[1] - b[0])
    return inter / shortest if shortest > 0 else 0.0


def match_gold(call_text: str, gold: list[dict], found: list[dict]) -> dict[str, str]:
    """One-to-one pairing {gold id: FundFit id} of requirements quoting the same passage."""
    pairs = []
    for g in gold:
        hit = find_quote(call_text, str(g.get("quote") or ""))
        if hit is None:
            continue
        for r in found:
            ratio = overlap((hit.start, hit.end), (r["start"], r["end"]))
            if ratio >= MIN_OVERLAP:
                union = max(hit.end, r["end"]) - min(hit.start, r["start"])
                inter = min(hit.end, r["end"]) - max(hit.start, r["start"])
                pairs.append((ratio, inter / union, str(g["id"]), r["id"]))
    matched: dict[str, str] = {}
    for _, _, gid, rid in sorted(pairs, reverse=True):
        if gid not in matched and rid not in matched.values():
            matched[gid] = rid
    return matched


def citation_validity(call_text: str, extraction: dict) -> dict:
    """Quotes found in the call before filtering (per model) and after (must be all)."""
    stats = extraction["stats"]
    reqs = extraction["requirements"]
    return {
        "proposed": sum(s["proposed"] for s in stats.values()),
        "located": sum(s["located"] for s in stats.values()),
        "approx": sum(s["approx"] for s in stats.values()),
        "kept": len(reqs),
        "kept_exact": sum(call_text[r["start"] : r["end"]] == r["quote"] for r in reqs),
    }


def agreement(extraction: dict) -> tuple[int, int] | None:
    """(found by two models, total); None when fewer than two models answered."""
    if len(extraction["stats"]) < 2:
        return None
    reqs = extraction["requirements"]
    return sum(r["confidence"] == "high" for r in reqs), len(reqs)


def outcome(requirements: list[dict], verdicts: list[dict]) -> str:
    """Case outcome derived from the verdicts, for the evaluation only (the app never shows it).
    Preferences and dates do not count."""
    hard = {r["id"] for r in requirements if r["kind"] != "deadline" and not r.get("soft")}
    statuses = [v["status"] for v in verdicts if v["requirement_id"] in hard]
    if "not_met" in statuses:
        return "not_eligible"
    if "unknown" in statuses or not statuses:
        return "unclear"
    return "eligible"


def compare_verdicts(
    matched: dict[str, str], gold_case: dict, verdicts: list[dict]
) -> Counter[tuple[str, str]]:
    """Counts of (human status, FundFit status) on the requirements both lists have."""
    by_id = {v["requirement_id"]: v["status"] for v in verdicts}
    table: Counter[tuple[str, str]] = Counter()
    for gid, human in (gold_case.get("verdicts") or {}).items():
        found = by_id.get(matched.get(str(gid), ""))
        if found:
            table[(human, found)] += 1
    return table


def draft_counts(drafts: list[dict]) -> dict:
    sentences = [s for d in drafts for s in d["sentences"]]
    return {
        "sentences": len(sentences),
        "flagged": sum(bool(s.get("unsupported")) for s in sentences),
        "gaps": sum(s["text"].lstrip().startswith("[MISSING:") for s in sentences),
    }


def time_saved(manual: list[float | None], assisted: list[float | None]) -> float | None:
    """Minutes saved, or None when any of the times was not measured."""
    if any(v is None for v in [*manual, *assisted]):
        return None
    return sum(manual) - sum(assisted)


def checker_quality(rows: list[dict]) -> dict | None:
    """Compare the automatic flag with a person's judgement on the reviewed sentences."""
    reviewed = [r for r in rows if r.get("human_supported", "").strip().lower() in ("yes", "no")]
    if not reviewed:
        return None
    bad = [r for r in reviewed if r["human_supported"].strip().lower() == "no"]
    good = [r for r in reviewed if r["human_supported"].strip().lower() == "yes"]
    return {
        "reviewed": len(reviewed),
        "unsupported_by_human": len(bad),
        "caught": sum(r["flagged"] == "yes" for r in bad),
        "false_alarms": sum(r["flagged"] == "yes" for r in good),
        "supported_by_human": len(good),
    }
