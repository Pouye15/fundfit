"""Write eval/REPORT.md from the stored results and the gold lists. No model is called.

Usage: python -m eval.report
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from eval import evidence, metrics
from eval.gold import CASE_MINUTES, check_gold, is_filled, load_gold, quote_notes
from fundfit.sample_mode import list_calls, list_founders

ROOT = Path(__file__).resolve().parent
NOT_MEASURED = "not measured"


def table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _read(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


EVIDENCE: dict[str, evidence.CallEvidence] = {}


def call_evidence(call: str) -> evidence.CallEvidence:
    """The call text when downloaded, else what was recorded from it (``eval/evidence.py``)."""
    if call not in EVIDENCE:
        EVIDENCE[call] = evidence.load(call)
    return EVIDENCE[call]


def load_results(root: Path = ROOT) -> tuple[dict, dict, list[str]]:
    """Calls and cases that match the call texts used, and a note for each one left out."""
    calls, cases, notes = {}, {}, []
    for call in list_calls():
        digest = call_evidence(call).sha
        data = _read(root / "results" / f"{call}.json")
        if not data or data["call_sha"] != digest:
            notes.append(
                f"`{call}`: no result for this text (the page may have changed; run `make eval`)."
                if digest
                else f"`{call}`: text not downloaded and nothing recorded (`make fetch-calls`)."
            )
            continue
        calls[call] = data
        for founder in list_founders():
            case = _read(root / "results" / f"{call}__{founder}.json")
            if case and case["call_sha"] == digest:
                cases[(call, founder)] = case
            else:
                notes.append(f"`{call}` x `{founder}`: no result.")
    return calls, cases, notes


def section_extraction(calls: dict) -> str:
    rows, totals = [], Counter()
    for call, data in calls.items():
        ex = data["extraction"]
        v = metrics.citation_validity(call_evidence(call), ex)
        both = metrics.agreement(ex)
        u = data["usage"]
        totals.update(v)
        if both:
            totals.update({"both": both[0], "both_total": both[1]})
        rows.append(
            [
                call,
                f"{data['characters']:,}",
                v["kept"],
                metrics.pct(*both) if both else "one model only",
                metrics.pct(v["located"], v["proposed"]),
                metrics.pct(v["kept_exact"], v["kept"]),
                v["approx"],
                data["seconds"],
                u["prompt_tokens"] + u["completion_tokens"],
                u["errors"],
            ]
        )
    head = [
        "Call", "Characters", "Requirements kept", "Found by both models",
        "Quotes found, before filtering", "Kept quotes exact in text", "Approximate",
        "Seconds", "Tokens", "Failed model calls",
    ]  # fmt: skip
    summary = (
        f"All calls together: {metrics.pct(totals['located'], totals['proposed'])} of proposed "
        f"quotes exist in the text; {metrics.pct(totals['kept_exact'], totals['kept'])} of kept "
        f"quotes are exact; both models agree on "
        f"{metrics.pct(totals['both'], totals['both_total'])}."
    )
    return table(head, rows) + "\n\n" + summary


FIRST_MODEL = "groq:openai/gpt-oss-120b"  # answered every case of the first run


def matched_by(case: dict) -> str:
    return ", ".join(m.split(":")[0] for m in case["usage"]["match"]["answered_by"]) or "none"


def section_cases(calls: dict, cases: dict) -> str:
    rows = []
    for (call, founder), case in cases.items():
        statuses = Counter(v["status"] for v in case["verdicts"])
        d = metrics.draft_counts(case["drafts"])
        usage = case["usage"]
        tokens = sum(u["prompt_tokens"] + u["completion_tokens"] for u in usage.values())
        rows.append(
            [
                call,
                founder,
                matched_by(case),
                "current" if case.get("matcher") == 2 else "first version (bug below)",
                statuses["met"],
                statuses["not_met"],
                statuses["unknown"],
                sum(v["forced"] for v in case["verdicts"]),
                d["sentences"],
                d["flagged"],
                d["gaps"],
                case["seconds"]["match"],
                case["seconds"]["draft"],
                tokens,
            ]
        )
    head = [
        "Call", "Founder", "Matched by", "Matcher", "Met", "Not met", "Unknown",
        "Forced unknown", "Draft sentences", "Flagged unsupported", "Missing-info gaps",
        "Match s", "Draft s", "Tokens",
    ]  # fmt: skip
    return table(head, rows)


def first_run_ablation(root: Path) -> str:
    before = _read(root / "before_exclusion_fix.json")
    tests = [t for c in (before or {}).get("cases", {}).values() for t in c.get("ablation", [])]
    if not tests:
        return ""
    unknown = sum(t["after"] == "unknown" for t in tests)
    return (
        "\n\nFor comparison, the first run (same model, matcher before the fix of section 4): "
        f"{metrics.pct(unknown, len(tests))} became unknown. The verdicts tested are not the same "
        "in both runs, so a difference can come from the fix, from the choice of tests or from "
        "chance. It is not explained yet."
    )


def section_ablation(cases: dict, root: Path = ROOT) -> str:
    tests = [t for case in cases.values() for t in case["ablation"]]
    if not tests:
        return f"{NOT_MEASURED}: no verdict could be tested."
    unknown = sum(t["after"] == "unknown" for t in tests)
    same = sum(t["after"] == t["before"] for t in tests)
    other = len(tests) - unknown - same
    per_model: dict[str, list] = {}
    for case in cases.values():
        per_model.setdefault(matched_by(case), []).extend(case["ablation"])
    split = "; ".join(
        f"{m}: {metrics.pct(sum(t['after'] == 'unknown' for t in ts), len(ts))} became unknown"
        for m, ts in per_model.items()
        if ts
    )
    return (
        f"{len(tests)} verdicts tested (at most 2 per case). The facts they cited were removed "
        f"and the question asked again. By model: {split}.\n\n"
        + table(
            ["After removing the cited facts", "Count"],
            [
                ["became unknown", metrics.pct(unknown, len(tests))],
                ["same verdict, citing other facts", metrics.pct(same, len(tests))],
                ["opposite verdict", metrics.pct(other, len(tests))],
            ],
        )
        + "\n\nA verdict that stays can be right (another fact supports it) or a guess. A person "
        "has to read those to tell which." + first_run_ablation(root)
    )


def section_exclusions(calls: dict, cases: dict, root: Path = ROOT) -> str:
    """The bug found in the first run, and how far its fix has been measured."""
    before = _read(root / "before_exclusion_fix.json")
    if not before:
        return ""
    first, old, new, moved = Counter(), Counter(), Counter(), Counter()
    pending = other_total = other_changed = 0
    for (call, founder), case in cases.items():
        previous = (before["cases"].get(f"{call}__{founder}") or {}).get("verdicts", {})
        excluded = {
            r["id"] for r in calls[call]["extraction"]["requirements"] if metrics.is_exclusion(r)
        }
        first.update(s for rid, s in previous.items() if rid in excluded)
        # A fair comparison needs the current matcher AND the model of the first run.
        comparable = case.get("matcher") == 2 and case["usage"]["match"]["answered_by"] == [
            FIRST_MODEL
        ]
        if not comparable:
            pending += bool(excluded)
            continue
        for v in case["verdicts"]:
            rid = v["requirement_id"]
            if rid not in previous:
                continue
            if rid in excluded:
                old[previous[rid]] += 1
                new[v["status"]] += 1
                moved[(previous[rid], v["status"])] += 1
            else:
                other_total += 1
                other_changed += previous[rid] != v["status"]
    if not first:
        return ""

    def counts(label: str, c: Counter) -> list:
        return [label, c["met"], c["not_met"], c["unknown"]]

    rows = [counts(f"first run, all {sum(first.values())} exclusion verdicts", first)]
    if old:
        if old != first:
            rows.append(counts("first run, re-run cases only", old))
        rows.append(counts("after the fix", new))
    parts = [
        "## 4. A bug found by this evaluation: exclusions were read backwards",
        'A list of excluded applicants quotes bare items such as "pre-revenue concepts". The '
        "matcher received only the quote, so it answered **not met** to founders who are not "
        "in the excluded group (for example, a company with monthly revenue). The matcher now "
        "also receives the meaning of each quote.",
        table(["Exclusion verdicts", "Met", "Not met", "Unknown"], rows),
    ]
    if moved:
        changes = sorted((n, a, b) for (a, b), n in moved.items() if a != b)
        parts.append(
            "Per verdict, the totals hide moves in both directions: "
            + "; ".join(f"{n} from {a} to {b}" for n, a, b in reversed(changes))
            + f"; {sum(n for (a, b), n in moved.items() if a == b)} unchanged."
        )
    if pending:
        parts.append(
            f"**The fix is not measured yet on {pending} case(s) with exclusions**: the free "
            "daily quota of the first model ran out, or the second model answered instead. "
            "Cases marked 'first version' in section 2 still have the bug. Run "
            "`python -m eval.run_eval --rematch`, then `make report`."
        )
    if other_total:
        parts.append(
            f"On the other requirements, {metrics.pct(other_changed, other_total)} verdicts "
            "changed between the two runs (fix and run-to-run variation together)."
        )
    return "\n\n".join(parts)


def short(text: str, limit: int = 90) -> str:
    one_line = " ".join(str(text).split()).replace("|", "/")
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


def usable_gold(calls: dict) -> tuple[dict, list[str]]:
    filled, problems = {}, []
    for call in calls:
        gold = load_gold(call)
        if is_filled(gold):
            bad = check_gold(gold, call_evidence(call))
            quote_notes(gold, call_evidence(call))  # recorded, so `make gold-check` works offline
            if bad:
                problems.append(f"`{call}`: {len(bad)} problem(s), not used (`make gold-check`).")
            else:
                filled[call] = gold
    return filled, problems


def first_pass(call: str, root: Path = ROOT) -> dict | None:
    """The form as first filled, when a later correction was made (see eval/blind/README.md)."""
    return load_gold(call, root / "blind") if (root / "blind" / f"{call}.yaml").exists() else None


def gold_changes(first: dict, current: dict) -> list[str]:
    """What differs between two versions of a form, in words."""
    changes = []
    if first.get("requirements") != current.get("requirements"):
        changes.append("list of requirements changed")
    old, new = first.get("founders") or {}, current.get("founders") or {}
    for founder in sorted(set(old) | set(new)):
        a, b = old.get(founder) or {}, new.get(founder) or {}
        cells = []
        va, vb = a.get("verdicts") or {}, b.get("verdicts") or {}
        cells += [
            f"{g} {va.get(g, 'empty')} -> {vb.get(g, 'empty')}"
            for g in sorted(set(va) | set(vb))
            if va.get(g) != vb.get(g)
        ]
        if a.get("overall") != b.get("overall"):
            cells.append(f"overall {a.get('overall')} -> {b.get('overall')}")
        cells += [  # a time that was missing and is added later is not a correction
            f"{key} {a[key]} -> {b.get(key)}"
            for key in CASE_MINUTES
            if a.get(key) is not None and a.get(key) != b.get(key)
        ]
        if cells:
            changes.append(f"{founder}: {', '.join(cells)}")
    return changes


def judge(calls: dict, cases: dict, golds: dict) -> tuple[list[dict], list[list]]:
    """Verdict rows and case outcomes of FundFit against one version of the gold lists."""
    verdict_rows, outcome_rows = [], []
    for call, gold in golds.items():
        ex = calls[call]["extraction"]
        cover = metrics.coverage(call_evidence(call), gold["requirements"], ex["requirements"])
        for founder, gold_case in (gold.get("founders") or {}).items():
            case = cases.get((call, founder))
            if not case or not gold_case:
                continue
            for row in metrics.compare_grouped(cover, gold_case, case["verdicts"]):
                verdict_rows.append({**row, "call": call, "founder": founder})
            if gold_case.get("overall"):
                derived = metrics.outcome(ex["requirements"], case["verdicts"])
                outcome_rows.append([call, founder, gold_case["overall"], derived])
    return verdict_rows, outcome_rows


def figures(verdict_rows: list[dict], outcome_rows: list[list]) -> list[str]:
    """Same verdict, unknown kept when the person says unknown, same case outcome."""
    counts = Counter((r["human"], r["fundfit"]) for r in verdict_rows)
    agree = sum(n for (h, f), n in counts.items() if h == f)
    missing = sum(n for (h, _), n in counts.items() if h == "unknown")
    return [
        metrics.pct(agree, len(verdict_rows)),
        metrics.pct(counts[("unknown", "unknown")], missing),
        metrics.pct(sum(h == f for *_, h, f in outcome_rows), len(outcome_rows)),
    ]


def verdict_detail(verdict_rows: list[dict]) -> list[str]:
    counts = Counter((r["human"], r["fundfit"]) for r in verdict_rows)
    statuses = ["met", "not_met", "unknown"]
    out = [
        table(
            ["Person \\ FundFit", *statuses],
            [[h, *[counts[(h, f)] for f in statuses]] for h in statuses],
        )
    ]
    differences = [r for r in verdict_rows if r["human"] != r["fundfit"]]
    if not differences:
        return [*out, "Differences: none."]
    rows = [
        [
            r["call"],
            r["founder"],
            r["requirement_id"],
            ", ".join(f"{g} {s}" for g, s in r["gold"].items()),
            r["fundfit"],
            short(r["reason"], 120),
        ]
        for r in differences
    ]
    head = ["Call", "Founder", "Item", "Person", "FundFit", "FundFit's reason"]
    return [*out, "Differences:", table(head, rows)]


def section_verdicts(calls: dict, cases: dict, filled: dict, root: Path = ROOT) -> list[str]:
    firsts, changes = {}, []
    for call, gold in filled.items():
        first = first_pass(call, root)
        differs = gold_changes(first, gold) if first else []
        firsts[call] = first if differs else gold
        changes += [f"- `{call}`, {c}" for c in differs]
    rows, outcomes = judge(calls, cases, firsts)
    head = [
        "Version of the gold lists",
        "Compared verdicts that agree",
        "Unknown kept unknown",
        "Same outcome",
    ]
    intro = (
        "Compared per FundFit requirement: the person's verdicts on the items it holds are "
        'taken together (one not met gives not met, else one unknown gives unknown). "Unknown '
        'kept unknown": when the person says a fact is missing, FundFit says unknown too. The '
        "app shows no overall answer; the outcome is derived here by rule (preferences and "
        "dates ignored)."
    )
    out = ["### Verdicts", intro]
    blind = all(g.get("seen_fundfit_output_before") is False for g in firsts.values())
    first_label = "First pass, blind (independent)" if blind else "First pass"
    if not changes:
        out.append(table(head, [["As filled", *figures(rows, outcomes)]]))
        out += verdict_detail(rows)
        if outcomes:
            out.append(table(["Call", "Founder", "Person", "Derived from FundFit"], outcomes))
        return out
    new_rows, new_outcomes = judge(calls, cases, filled)
    out.append(
        table(
            head,
            [
                [first_label, *figures(rows, outcomes)],
                ["Corrected list (**not blind** any more)", *figures(new_rows, new_outcomes)],
            ],
        )
    )
    out.append(
        "**Cells corrected after the person saw FundFit's output. They are no longer "
        "blind:**\n\n" + "\n".join(changes)
    )
    out.append(
        "A comparison only points at cells where the person and FundFit disagree: an error that "
        "both share does not show up this way. The corrected figures therefore lean in FundFit's "
        "favour. **The first pass is the independent measure.**"
    )
    out += ["#### First pass", *verdict_detail(rows)]
    out += ["#### Corrected list", *verdict_detail(new_rows)]
    if outcomes:
        corrected = {(c, f): h for c, f, h, _ in new_outcomes}
        out.append("#### Case outcome")
        out.append(
            table(
                ["Call", "Founder", "Person, first pass", "Person, corrected", "From FundFit"],
                [[c, f, h, corrected.get((c, f), h), d] for c, f, h, d in outcomes],
            )
        )
    return out


def section_gold(calls: dict, cases: dict, root: Path = ROOT) -> str:
    filled, problems = usable_gold(calls)
    intro = f"Gold lists filled and valid: **{len(filled)} of {len(list_calls())}**"
    intro += f" ({', '.join(filled)})." if filled else "."
    if problems:
        intro += "\n\n" + "\n".join(f"- {p}" for p in problems)
    if not filled:
        return (
            intro + "\n\nRequirement recall, verdict accuracy and unknown-when-a-fact-is-missing "
            f"are **{NOT_MEASURED}**: no person has filled a gold list yet."
        )
    recall_rows, details = [], []
    for call, gold in filled.items():
        ex = calls[call]["extraction"]
        text = call_evidence(call)
        found = {r["id"]: r for r in ex["requirements"]}
        items = {str(g["id"]): g for g in gold["requirements"]}
        cover = metrics.coverage(text, gold["requirements"], ex["requirements"])
        single = metrics.match_gold(text, gold["requirements"], ex["requirements"])
        used = {rid for rids in cover.values() for rid in rids}
        per_model = [
            f"{m.split(':')[0]} "
            + metrics.pct(
                sum(any(m in found[r]["found_by"] for r in rids) for rids in cover.values()),
                len(items),
            )
            for m in ex["stats"]
        ]
        recall_rows.append(
            [
                call,
                metrics.pct(len(cover), len(items)),
                metrics.pct(len(single), len(items)),
                "; ".join(per_model),
                len(found),
                len(found) - len(used),
                {True: "yes", False: "no"}.get(gold.get("seen_fundfit_output_before"), "not said"),
            ]
        )
        lines = [f"**{call}**"]
        missed = [g for g in items if g not in cover]
        lines.append(
            "- Missed by FundFit: "
            + ("; ".join(f"{g} “{short(items[g]['quote'])}”" for g in missed) or "none")
        )
        lines += [
            f"- In FundFit, not in the gold list: {rid} “{short(found[rid]['quote'])}”"
            for rid in found
            if rid not in used
        ]
        holds: dict[str, list[str]] = {}
        for gid, rids in cover.items():
            holds.setdefault(rids[0], []).append(gid)
        lines += [
            f"- One FundFit item ({rid}) holds several gold items: {', '.join(sorted(gids))}"
            for rid, gids in holds.items()
            if len(gids) > 1
        ]
        details.append("\n".join(lines))
    out = [intro, "### Requirements"]
    out.append(
        table(
            [
                "Call", "Gold items found", "Found, one-to-one only", "Found per model",
                "FundFit items", "Not in the gold list", "Person had seen FundFit before filling",
            ],
            recall_rows,
        )
    )  # fmt: skip
    out.append(
        "A gold item is found when a FundFit requirement quotes its passage. One sentence of the "
        "call can hold several gold items, so the one-to-one figure is lower. That second rule was "
        "the only one before the first gold list arrived; both are shown."
    )
    out += details
    out += section_verdicts(calls, cases, filled, root)
    return "\n\n".join(out)


def noted(call: str, key: str, word: str, folder: Path | None = None) -> bool:
    """True when a line of the form that holds `key` says `word` (times carry comments)."""
    path = (folder or ROOT / "gold") / f"{call}.yaml"
    if not path.exists():
        return False
    return any(
        f"{key}:" in line and word in line.lower()
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def estimated_times(call: str, folder: Path | None = None) -> bool:
    """True when the form says, in a comment, that a time is an estimate."""
    return noted(call, "_minutes", "estimat", folder)


def span(values: list[float], fmt: str) -> str:
    """One figure, or the lowest and the highest."""
    low, high = format(min(values), fmt), format(max(values), fmt)
    return low if low == high else f"{low} to {high}"


def section_time(calls: dict, cases: dict, root: Path = ROOT) -> str:
    rows, saved, saved_draft = [], {}, {}
    manual_calls, estimated = set(), set()
    for (call, founder), case in cases.items():
        gold = load_gold(call) or {}
        g = (gold.get("founders") or {}).get(founder) or {}
        machine = (calls[call]["seconds"] + case["seconds"]["match"]) / 60
        manual = [gold.get("requirements_minutes"), g.get("manual_minutes")]
        review = g.get("assisted_review_minutes")
        by_hand = None if None in manual else sum(manual)
        won = metrics.time_saved(manual, [machine, review])
        won_draft = metrics.time_saved(
            [g.get("manual_drafting_minutes")],
            [case["seconds"]["draft"] / 60, g.get("assisted_drafts_minutes")],
        )
        if by_hand is not None:
            manual_calls.add(call)
            if estimated_times(call):
                estimated.add(call)
        if won is not None:
            saved[(call, founder)] = (won, by_hand)
        if won_draft is not None:
            saved_draft[(call, founder)] = won_draft
        rows.append(
            [
                call,
                founder,
                NOT_MEASURED if by_hand is None else f"{by_hand:.1f}",
                f"{machine:.1f}",
                NOT_MEASURED if review is None else f"{review:.1f}",
                NOT_MEASURED if won is None else f"{won:.1f}",
                NOT_MEASURED if won_draft is None else f"{won_draft:.1f}",
            ]
        )
    head = [
        "Call", "Founder", "By hand: eligibility (min)", "FundFit machine time (min)",
        "Person checking FundFit (min)", "Saved: eligibility (min)", "Saved: drafting (min)",
    ]  # fmt: skip
    total = len(list_calls())
    saved_calls = sorted({c for c, _ in saved})
    lines = [
        f"**Time saved on the eligibility check is measured on {len(saved_calls)} of {total} "
        f"calls** ({len(saved)} case(s){': ' + ', '.join(saved_calls) if saved else ''}). "
        + (
            f"Drafting time saved is measured on {len(saved_draft)} case(s)."
            if saved_draft
            else f"Drafting time saved is **{NOT_MEASURED}**."
        ),
        f"Time by hand is known for {len(manual_calls)} of {total} calls"
        + (f" ({', '.join(sorted(manual_calls))})." if manual_calls else "."),
    ]
    if saved:
        won = [w for w, _ in saved.values()]
        hand = [h for _, h in saved.values()]
        share = [100 * w / h for w, h in saved.values()]
        lines.append(
            f"Per founder, on these cases only: **{span(won, '.1f')} minutes saved** out of "
            f"{span(hand, '.1f')} ({span(share, '.0f')}%). This says nothing about other calls."
        )
    elif manual_calls:
        lines.append(
            "No saving can be stated yet: nobody has timed a person checking FundFit's result "
            "(`assisted_review_minutes`). Time by hand minus machine time would leave that out."
        )
    for call in sorted(estimated):
        gold = load_gold(call)
        listing = gold.get("requirements_minutes")
        per_founder = [
            g["manual_minutes"]
            for g in (gold.get("founders") or {}).values()
            if g and g.get("manual_minutes") is not None
        ]
        how = "an estimate" if noted(call, "requirements_minutes", "estimat") else "timed"
        lines.append(
            f"In {call}, by hand: the list of requirements took {listing} min ({how}). The time "
            f"per founder ({span(per_founder, 'g')} min) is an estimate: a measured total split "
            "equally, as noted in the form."
        )
    notes = root / "time_notes.md"
    if saved and notes.exists():
        lines.append(notes.read_text(encoding="utf-8").strip())
    lines.append(
        "Saved = time by hand - (FundFit machine time + time a person takes to check the "
        "result). Time by hand = list of requirements + verdicts of one founder. Each founder "
        "reads the call once, so each case counts the list; the person who timed all three read "
        "it once. For that reason the cases are not added up."
    )
    return "\n\n".join(lines) + "\n\n" + table(head, rows)


def section_checker(root: Path = ROOT) -> str:
    path = root / "review" / "draft_sentences.csv"
    rows = []
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    q = metrics.checker_quality(rows)
    if not q:
        return (
            f"**{NOT_MEASURED}**: no sentence has been judged by a person in "
            f"`eval/review/draft_sentences.csv` ({len(rows)} sentences waiting). The flagged "
            "counts above say what the check flagged, not whether it is right."
        )
    return (
        f"{q['reviewed']} sentences judged. Unsupported according to the person: "
        f"{q['unsupported_by_human']}; the check caught "
        f"{metrics.pct(q['caught'], q['unsupported_by_human'])}. False alarms: "
        f"{metrics.pct(q['false_alarms'], q['supported_by_human'])} of supported sentences."
    )


def section_notes(root: Path = ROOT) -> str:
    path = root / "observations.md"
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def build_report(root: Path = ROOT) -> str:
    calls, cases, notes = load_results(root)
    models = sorted({m for d in calls.values() for m in d["extraction"]["stats"]})
    dates = sorted({d["date"] for d in [*calls.values(), *cases.values()]})
    parts = [
        "# Evaluation report",
        "Generated by `make report` from `eval/results/` and `eval/gold/`. Do not edit by hand.",
        f"- Run dates: {', '.join(dates) or NOT_MEASURED}\n"
        f"- Models that answered during extraction: {', '.join(models) or NOT_MEASURED}\n"
        f"- {len(calls)} calls, {len(cases)} founder x call cases, all founders fictional\n"
        "- Matching model per case is in section 2. Times are those of the first full run.\n"
        "- Disk cache off. Seconds include waiting for free-tier rate limits.\n"
        "- One run per case: model answers vary from run to run.",
        "Public calls measured (their texts belong to their publishers and are not "
        "redistributed here; `make fetch-calls` downloads them again; the result files keep "
        "short quotes only). The calls shown in the app are fictional.\n\n"
        + "\n".join(f"- `{c}`: {d.get('url', '')}" for c, d in sorted(calls.items())),
    ]
    if notes:
        parts.append("Left out:\n\n" + "\n".join(f"- {n}" for n in notes))
    parts += [
        "## 1. Extraction and citations", section_extraction(calls),
        "## 2. Verdicts and drafts", section_cases(calls, cases),
        "## 3. Does it say unknown when a fact is missing?", section_ablation(cases, root),
        section_exclusions(calls, cases, root),
        "## 5. Against human gold lists", section_gold(calls, cases, root),
        "## 6. Time", section_time(calls, cases, root),
        "## 7. Quality of the unsupported-claim check", section_checker(root),
        section_notes(root),
        "## Limits of this evaluation",
        "- Very small sample: a handful of calls, three invented founders.\n"
        "- Calls differ a lot: some are FAQ pages, not dated calls, and some are closed.\n"
        "- Agreement between two models is not accuracy: both can miss the same requirement.\n"
        "- Gold lists come from one person each, so they can be wrong too.",
    ]  # fmt: skip
    return "\n\n".join(p for p in parts if p) + "\n"


def main() -> int:
    path = ROOT / "REPORT.md"
    path.write_text(build_report(), encoding="utf-8")
    evidence.save(list(EVIDENCE.values()))  # what was read from downloaded texts, never the text
    print(f"Wrote {path.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
