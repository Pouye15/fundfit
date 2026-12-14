# Time study: 2 or 3 independent reviewers, one call

Goal: measure how long a person new to a call takes to decide whether one founder may apply,
by hand and with FundFit, and how often they get it right. The only time measured so far was
taken by someone who already knew the call, so it is likely overstated
([eval/REPORT.md](../eval/REPORT.md), section 6).

## Material

- Call: the fictional demo call, `samples/demo/zevaro_founders_grant.txt` (2,782 characters).
  Everyone can open it, and FundFit's result on it is stored in sample mode.
- Founder: Amina Diallo (fictional), `samples/founders/dakar_amina.yaml`.
- A stopwatch (a phone is fine) and this sheet, one copy per reviewer.
- The app running (hosted, or `make run`), for the reviewers who use FundFit.

## Who

- 2 or 3 people who have **never read this call** and have not seen FundFit's result on it. Not
  the author of FundFit.
- Assign the method before the session, in order of arrival: 1st reviewer by hand, 2nd with
  FundFit, 3rd by hand. Do not change it afterwards.
- Reviewers work alone and do not talk to each other until all are done.

## Before the session

1. Write the answer key: for each requirement of the call, met, not met or unknown for Amina,
   with the fact used. The person who writes it should not look at FundFit's verdicts first; if
   they did, write it on the sheet.
2. Machine time: the stored result was computed earlier, so measure once how long a live
   analysis of the demo call takes (paste the text, Amina's facts, click Analyse, stop when
   step 3 appears). This uses about 10 model calls of the free quota.

## Task (read aloud, the same words for everyone)

"Here is a funding call and the facts of one founder. Decide, for each condition of the call,
whether the founder meets it, does not meet it, or whether a fact is missing. Then decide whether
she should apply, and write one sentence why. Say 'done' when you have decided."

- **By hand**: the reviewer gets the call text and the founder file, nothing else.
- **With FundFit**: the reviewer clicks "Try an example", reads steps 3 and 4, checks each
  verdict against its quote and facts, writes down every verdict they would change, then makes
  the decision at checkpoint 1. Show them the app for one minute on another example first.

Start the stopwatch when the reviewer gets the material; stop it at "done". Do not help.

## After the session

- Compare each reviewer's verdicts with the answer key: count conditions missed, wrong verdicts
  and the decision.
- Write the times as they are, one line per reviewer. Do not average across methods with one or
  two people per method.
- Saved time, as in the report: time by hand minus (machine time plus time checking FundFit).
- Copy each sheet into `eval/time_study.csv`. Keep the paper sheets.

## Limits to state with the results

One call, written for the demo (its conditions are clearly worded, which may help both
methods); one founder; 2 or 3 people; different people for each method, so personal speed
counts as much as the method.

## Sheet (one per reviewer)

| Field | Answer |
| --- | --- |
| Reviewer code (R1, R2, R3) | |
| Date | |
| Method (by hand / FundFit) | |
| Had read this call before? (yes / no) | |
| Had seen FundFit's result on it? (yes / no) | |
| Start (hh:mm:ss) | |
| Done (hh:mm:ss) | |
| Minutes | |
| Number of conditions listed or checked | |
| FundFit only: verdicts changed (how many, which) | |
| Decision (apply / do not apply) and reason | |
| Notes (interruptions, questions asked) | |

| Condition (copy the words of the call) | Met / not met / unknown | Fact used |
| --- | --- | --- |
| | | |
| | | |
| | | |
