# Gold lists: how to fill them

A gold list is what a careful person finds in a funding call, without help. FundFit is compared
with it. One form per call: `eval/gold/<call>.yaml`. Call texts are in `samples/calls/`.

## Order matters

1. **Manual part first.** Do not open FundFit, the precomputed results or the screenshots for
   this call before you finish. If you have already seen them, say so
   (`seen_fundfit_output_before: true`).
2. Start a stopwatch. Read the call and list every requirement. Stop. Write the minutes in
   `requirements_minutes`.
3. For each founder (`samples/founders/`): start the stopwatch, give a verdict for every
   requirement (`met`, `not_met`, `unknown`), give an `overall` answer, stop, write
   `manual_minutes`. Use only the facts in the founder file. A missing fact means `unknown`.
4. Optional: write the five answers by hand and note `manual_drafting_minutes`. The questions
   are in `fundfit/draft.py`.
5. **Assisted part, later.** Open the same case in the app (sample mode). Time how long it takes
   to check the requirements and verdicts and to decide (`assisted_review_minutes`), then to
   review the drafts (`assisted_drafts_minutes`). A second person is best: someone who already
   read the call by hand will be faster for that reason alone.

Run `make gold-check` after filling. It checks that every quote exists in the call text.

## What counts as a requirement

A condition to apply or to be selected, a document to submit with the application, a criterion
used to select, or a date. **Not** a requirement: a step that only concerns people already
selected, a sentence that says something is allowed or optional, or a description of the
programme. If FundFit lists such items, they are counted as "extra items".

## Rules

- One requirement per line or sentence. Copy the words exactly.
- `soft: true` for a preference ("ideally", "preferably"). A preference is not a knockout.
- Dates are `deadline`; give no verdict for them.
- `overall`: `not_eligible` if a hard requirement is not met; `unclear` if a hard requirement
  is unknown; otherwise `eligible`.
- Write real times. A missing time is better than a guessed one: it is reported as
  "not measured".

## Draft check sheet

`eval/review/draft_sentences.csv` is written by the evaluation run. In the column
`human_supported`, write `yes` if every claim of the sentence is backed by the cited facts,
`no` otherwise. This measures what the automatic unsupported-claim check misses.
