# Time-saved report (estimate)

**This is an estimate, not a new measurement.** No independent reviewer has been timed yet: the
protocol in [TIME_STUDY.md](TIME_STUDY.md) is ready but `eval/time_study.csv` is empty. The
figures below scale the only times measured so far (one call, one person) to the demo call.
Every input is listed with its source so the estimate can be checked or replaced.

## Result

For one founder on the demo call (`samples/demo/zevaro_founders_grant.txt`), the eligibility
check takes an estimated **24 to 35 minutes by hand** and **5 to 16 minutes with FundFit**
(machine time plus a person checking every verdict).

- **Cautious case** (fastest by hand, slowest with FundFit): **about 8 minutes saved (33%)**.
- **Favourable case** (slowest by hand, fastest with FundFit): about 31 minutes saved (87%).

The cautious case is the figure we stand behind. Drafting time is **not estimated** (no
measurement exists to scale from).

## Inputs

| Input | Value | Source |
| --- | --- | --- |
| Demo call length | 467 words, 24 requirements, 21 compared with the founder's facts | `wc -w`; stored result in `samples/precomputed/` |
| Reference call length | 331 words, 4 conditions in the hand-made list, 5 requirements found by FundFit | `samples/calls/seedstars_faq.txt` (not distributed); `eval/gold/seedstars_faq.yaml` |
| By hand, reference call | 3.0 min to list the conditions, 3.7 min for one founder's verdicts (6.7 min total) | [eval/REPORT.md](../eval/REPORT.md), section 6 (stopwatch) |
| Person checking FundFit, reference call | 0.8 to 2.2 min for 5 requirements | same, section 6 |
| FundFit machine time | 0.7 to 5.2 min per case, across the 15 measured cases | same, section 6 |
| Silent reading rate (adults, non-fiction) | 238 words per minute | Brysbaert (2019), *Journal of Memory and Language*, https://doi.org/10.1016/j.jml.2019.104047 (abstract figure, seen in a search result on 2026-12-15; page not opened) |

## Calculation

By hand:
- Listing the conditions: 3.0 min scaled by words (3.0 × 467 / 331 = **4.2 min**) or by number
  of conditions (3.0 × 21 / 4 = **15.8 min**).
- Verdicts for one founder: 3.7 min for 4 conditions, so 0.93 min each; × 21 = **19.4 min**.
- Total: **23.7 to 35.2 min**. Simply reading the call and the founder file once takes about
  2.6 min at 238 words per minute (467 + 153 words), so the lower figure is not inflated by
  reading time alone.

With FundFit:
- Machine time: **0.7 to 5.2 min** (measured range; the demo call was not timed live).
- Checking: 0.16 to 0.44 min per requirement × 24 = **3.8 to 10.6 min**.
- Total: **4.5 to 15.8 min**.

Saved = by hand − with FundFit: cautious 23.7 − 15.8 = **7.9 min**; favourable
35.2 − 4.5 = 30.7 min.

## Limits

- All times come from one person on one short call, who already knew the call when timing the
  FundFit review; the report notes that this likely overstates the saving.
- Times are scaled linearly from 4 or 5 conditions to 21 or 24. Real reading is not linear: a
  person may get faster on a long, clearly worded list, or slower as attention drops.
- The demo call was written for the demo; its conditions are clearly worded.
- Accuracy is not part of this estimate. FundFit marks 12 of 21 verdicts unknown on the demo
  call: the founder must still find those facts.
- To replace this estimate with a measurement, follow [TIME_STUDY.md](TIME_STUDY.md).
