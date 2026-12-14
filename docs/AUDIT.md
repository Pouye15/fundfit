# Audit before the final build (2026-12-14)

Read-only review of the repository at commit `0c41912` (tag `pre-review-2026-12-14`). No model
was called: failure modes were tested with the fake provider and mocked HTTP, the app was run in
sample mode with no key. Every number below was measured on that date unless marked otherwise.

## 0. What was run

| Check | Result |
| --- | --- |
| `make test` | 261 passed in 3.9 s |
| `make test` with networking disabled (`unshare -n`) | 261 passed: no test needs the network |
| `make lint` | clean |
| Fresh clone, `make setup` then `make test` | setup 33 s, 261 passed |
| Sample-mode walk-through, headless Chromium, 1440 px, no key, `FUNDFIT_HOSTED=1` | first screen 5.2 s; first result (step 3) after **2 clicks, 9.6 s**; both checkpoints and export reached in 20.5 s |
| Requests to any host other than the app during that walk-through | **0** |
| Same walk-through at 390 px | no horizontal overflow on steps 1 and 3; sample switch visible |
| Automated accessibility scan (axe-core), steps 1, 3, 4, 5, 6 | 2 rules fail (see A11) |
| Dependency vulnerability scan (`pip-audit` on the installed environment) | no known vulnerability |
| Licences of installed packages | all permissive (MIT, BSD, Apache-2.0; `certifi` MPL-2.0) |
| Failure modes with fake providers (script kept outside the repository) | see section 2 |

## 1. Scorecard (a skeptical juror with 3 minutes)

Scores are an honest guess, not a measurement. Weighted total: **6.2 / 10**.

### Business value and time saved (25%): 5/10

Strong
- Works on real public calls with quotes checked: 170/170 proposed quotes exist in the call text
  (`eval/REPORT.md` section 1).
- A measured time saving exists: 3.6 to 4.5 min of 6.7 per founder (`eval/REPORT.md` section 6).
- 2 clicks and under 10 s to a first result in sample mode.

Weak
- The time saving covers one call (the shortest), one reviewer who knew the call, and an
  estimated manual time per founder. A juror will discount it.
- 192 of 291 verdicts (66%) are `unknown` across the 15 cases. The eligibility screen often says
  "we cannot tell" and gives no next step.
- Drafts never see the call: the five questions are fixed (`fundfit/draft.py:20`), so the answer
  to "Why is this program a good fit?" is written without the program. In the shipped YC sample
  (`samples/precomputed/yc_faq__dakar_amina.json`) it claims "the program's focus on fintech
  solutions in emerging markets", which is in neither the facts nor the call, and is not flagged.

### Human judgment by design (20%): 8/10

Strong
- Two real checkpoints in the graph (`fundfit/graph.py:212`, `:253`); a reason is required at
  checkpoint 1; every draft needs an explicit answer; nothing is approved automatically.
- `unknown` is forced by code when no valid fact is cited (`fundfit/match.py:75`).
- Summary card gives counts only and no advice; decision log in the export.

Weak
- Long lists (35 and 36 requirements on TEF and Villgro) make the human checkpoint a reading
  chore, which invites rubber-stamping.
- An `unknown` is not turned into what the founder should add, so the human cannot act on it.
- A call that carries instructions can push the matcher to "met" while citing a real fact id;
  the code only checks that the id exists (section 2, item 4). The human is then the only defence.

### Agent design and reliability (20%): 6/10

Strong
- Quote verification against the original text, two independent models, merge rule, hard rules
  in code, fallback chain with backoff and cooldown, shared rate limiter and cache.
- 261 offline tests; the evaluation found and fixed a real bug (exclusions read backwards).
- Sample mode makes no model call by construction (`fundfit/wiring.py:45`).

Weak
- When the free quota is used up, the user lands on "No requirement found ... check that the
  text is the full call", with a raw provider error underneath (F-02).
- Some provider replies raise errors that are not caught, and Streamlit shows full stack traces
  by default (F-01, F-03).
- Results vary between runs (missing-fact test 23/29 then 19/29; 11% of other verdicts changed
  between two runs, `eval/REPORT.md` section 4). Only one gold list exists to measure quality.

### Frugality and accessibility (15%): 6/10

Strong
- Free models only; disk cache locally; deadlines are not sent to the matcher; sample mode costs 0
  calls; contrast ratios computed and tested (`tests/test_theme.py`).
- Works at 390 px without horizontal scroll; skip link and visible focus outline.

Weak
- One founder on a long call costs 37,000 to 45,000 tokens and 14 model calls (extraction plus
  matching plus drafting, from `eval/results/`). A single-prompt baseline would need roughly
  10,000 to 12,000 tokens on the same call (**estimate, not measured**). The project does not yet
  say what the extra tokens buy.
- axe-core finds text contrast below 4.5:1 in captions (1 node on steps 3, 4 and 6) and two
  scrollable panels that a keyboard cannot reach (step 3).
- English only; the demo-data warning lives in the sidebar, which is collapsed at 390 px.

### User experience (10%): 6/10

Strong
- Highlighted quotes next to requirement cards; fact chips on every draft sentence.
- Sample flow end to end in about 20 s of clicking.

Weak
- The first screen does not say what FundFit does, and the fastest path (sample mode) is a small
  switch in the top bar.
- A live analysis takes 0.7 to 5.2 min per case (`eval/REPORT.md` section 6), under a static
  status box (animations are off), with no progress or time estimate.
- After "Do not apply", nothing can be downloaded (the decision log is shown only).

### Documentation and responsible AI (10%): 6/10

Strong
- An honest report: blind and corrected gold figures side by side, "not measured" where true.
- DEVLOG records decisions and measurements; README lists limits.

Weak
- No `LICENSE` file and no third-party notice; the submission page asks for a public repository.
- No responsible-AI page, no AI disclosure statement with tokens per run, and only an ASCII
  diagram (the submission asks for an architecture diagram).
- One published sentence about the exclusion fix is wrong (section 3).
- `samples/calls/` holds full copies of five third-party pages, all "all rights reserved"; the YC
  terms forbid copying and scraping (section 4).

## 2. Findings

Severity: P0 breaks the demo or a rule, P1 hurts a criterion, P2 polish. Effort: S up to 1 h,
M up to 3 h, L more.

| ID | Sev | Where | Evidence | Fix | Effort | Criterion |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | P0 | `.streamlit/config.toml` | `client.showErrorDetails` is not set; Streamlit 1.68 defaults to `"full"`, so any uncaught error shows a stack trace to visitors | set `showErrorDetails = "none"` (or `"type"`) | S | AD, UX |
| F-02 | P0 | `fundfit/extract.py:222`, `:274`; `app.py:421` | fake test: both providers return 429 with a 1-hour Retry-After. The run stops at checkpoint 1 with 0 requirements; step 3 says "No requirement found ... check that the text is the full call" and shows `all providers failed (groq:...: HTTP 429 ...)` plus "every requirement is 'medium'" | when every extraction call failed, stop with a plain message ("The free AI quota is used up. Try again later, add your own free key, or open an example") and a button that opens sample mode | S | AD, UX |
| F-03 | P1 | `fundfit/providers/http_adapters.py:109`, `:118`; `app.py:345` | mocked 200 with an HTML body: `JSONDecodeError` escapes instead of falling back; mocked 200 with `{"choices": []}`: `IndexError` escapes, uncaught by the app (stack trace, see F-01) | map both to `ServerError` in the adapter; in `analyse` and `resume_run`, catch any exception and show a generic message | S | AD |
| F-04 | P1 | `fundfit/providers/registry.py:37` | the limiter knows Groq's 8,000 tokens/min and 1,000 requests/day, not the 200,000 tokens/day limit (the one that ran out on 2026-12-12). A hosted app with a server key allows at least 4 to 13 first-founder runs a day (14,500 to 44,700 tokens each, if Groq did all of it; the second model takes part of the extraction) | add a daily token window and a clear "daily demo quota reached" message before the provider refuses | S | AD, FA |
| F-05 | P1 | `fundfit/providers/registry.py:92`, `fundfit/wiring.py:30`; `README.md:130` | `CallBudget` is created for each analysis, so `FUNDFIT_MAX_CALLS` limits one analysis, not a session as the README says | keep one budget per session (`st.session_state`) or fix the wording | S | AD, DOC |
| F-06 | P1 | `fundfit/extract.py:39-58`, `fundfit/match.py:30-50` | the call text is appended after `CALL TEXT:` with no delimiter and no rule that it is data. Fake test: an injected sentence is kept as a requirement (its quote exists) and an obeying matcher marks a Kenya knockout `met` for a Senegal founder while citing a real fact; nothing flags it | wrap untrusted text in tags and say it is data; a deterministic detector of instruction-like sentences in the call (shown to the user, never sent as a requirement); adversarial samples and tests. Live behaviour of the real models: **not measured** | M | AD, HJ, DOC |
| F-07 | P1 | `fundfit/draft.py:20-66` | drafts never receive the call; "Why is this program a good fit?" is answered without it. Example above (YC sample), not flagged by the checker | short term: flag any sentence that speaks about the program or call as "claim about the call: check it"; longer term: give the drafter the requirement quotes as citable "call facts" | S / M | BV, AD |
| F-08 | P1 | `README.md:98-99` | "3 of the 30 exclusion verdicts moved from 'not met' to 'met'". From `eval/before_exclusion_fix.json` and `eval/results/`: 6 moved not met to met, 3 moved met to not met, 21 unchanged; 3 is the net change | reword: "6 moved from not met to met and 3 the other way (net +3 met)"; same on the submission page | S | DOC |
| F-09 | P0 (if public) | `samples/calls/*.txt`, `samples/precomputed/*.json` | full copies of five third-party pages; footers say "All Rights Reserved"; YC terms forbid copying and scraping (see `docs/RESEARCH.md` R5). The rules forbid IP infringement and require a public repository | owner decides: remove the YC text (and its 3 samples) before the repository is public; replace with calls under an open licence (European Commission content is CC BY 4.0) or keep URLs and the fetch script only | M | DOC (rule) |
| F-10 | P1 | repository root | no `LICENSE`, no list of open-source components; rules require declared components | add `LICENSE` (owner chooses) and `THIRD_PARTY.md` from the licence list | S | DOC (rule) |
| F-11 | P1 | `app.py:327`, `fundfit/ui/theme.py:158` | live analysis 0.7 to 5.2 min per case under a static box (animation off), no estimate | write the expected wait before starting ("about 1 to 5 minutes on free models") and update the status line per step | S | UX |
| F-12 | P1 | `app.py:136`, step 1 | first screen has no one-line purpose and no visible "try an example" path; the sample switch is small | one sentence and a primary "Try an example (no key, 10 seconds)" button that loads a sample; uses existing styles only | S | UX, FA |
| F-13 | P1 | step 4 | 66% of verdicts are `unknown`, with no next step | F1: list each `unknown` as a question the founder can answer, plus a checklist in the export | M | BV, HJ |
| F-14 | P2 | `fundfit/ingest.py:125-148` | addresses are checked, then the request resolves again (DNS rebinding) | resolve once, connect to the checked IP with the `Host` header and `sni_hostname` extension of httpx; test with a resolver that changes its answer | M | AD |
| F-15 | P2 | `fundfit/ingest.py:52` | bidirectional override characters (U+202E) are kept (checked); they can reorder displayed text | drop U+202A-202E and U+2066-2069 in `clean_text` | S | AD |
| F-16 | P2 | `fundfit/checks.py:247` | a sentence that starts with `[MISSING:` skips every check, even if text follows the closing bracket | check the text after `]` as a normal sentence | S | AD |
| F-17 | P2 | `app.py:435`, `:439` | axe `scrollable-region-focusable`: the call text and the requirement list scroll inside fixed-height boxes a keyboard cannot reach | make the boxes focusable (`tabindex=0` with a label) or drop the fixed height | S | FA |
| F-18 | P2 | captions (`stCaptionContainer`) on steps 3, 4, 6 | axe `color-contrast`: 1 node per step below 4.5:1 | raise the caption colour through the existing token (no layout change) | S | FA |
| F-19 | P2 | `app.py:127` | the demo-data warning is in the sidebar; at 390 px the sidebar is collapsed and the warning is not visible on step 1 | repeat the short warning above "Analyse the call" (already partly there as a caption) | S | FA, DOC |
| F-20 | P2 | `app.py:655-694`, `fundfit/export.py` | after "Do not apply" nothing can be downloaded; the export never lists requirement quotes and verdicts | always offer the Markdown, with a requirements table (quote, verdict, cited facts) | S | HJ, DOC |
| F-21 | P2 | `Dockerfile:1` | base image `python:3.12-slim` not pinned by digest (non-root user and no secrets: good) | pin by digest | S | AD |
| F-22 | P2 | `fundfit/extract.py:222`, `fundfit/match.py:176` | warnings show raw provider text (model ids, HTTP codes) to founders | map to plain sentences; keep details in the trace | S | UX |

Checked and holding:
- SSRF: `127.0.0.1`, `169.254.169.254`, `[::1]` and `file://` are refused; redirects are checked
  again (max 3); 3 MB cap; standard ports only.
- Call text is escaped before display (`fundfit/ui_helpers.py:25`, test
  `tests/test_ui_helpers.py:20`); Markdown from calls is escaped (`md_escape`).
- Invented quotes are dropped (fake test: 0 kept, 1 rejected).
- Trace holds metadata only (`tests/test_trace.py:33`); decisions are logged without the note.
- Cache keys hold no API key; the cache is off when `FUNDFIT_HOSTED=1`; the visitor's key is kept
  in session memory and removed from error text (`redact`, `tests/test_http_adapters.py:115`).
- State: one in-memory checkpointer per run, stored in the visitor's session; only the rate
  limiters are shared between visitors (by design, one free quota).
- Docker: non-root user, no secrets, health check.
- Upload limit 5 MB (`.streamlit/config.toml` and `app.py:45`); scanned PDF gives a plain message.

Not tested (no live call allowed in this audit): real-model behaviour on injected calls; calls in
French; a call over 60,000 characters with live models (the limit is enforced before any call).

## 3. Claims check

Recomputed from `eval/results/` and `eval/before_exclusion_fix.json`.

| Claim (README, report, submission page) | Recomputed | Verdict |
| --- | --- | --- |
| 170 of 170 proposed quotes exist word for word | 170 located, 0 approximate | holds |
| The two models agree on 59 of 105 requirements (56%) | 59 / 105 | holds |
| 29 verdicts with facts removed: 19 unknown, 8 same, 2 flipped | 19 / 8 / 2 | holds |
| After the exclusion fix, 3 of 30 exclusion verdicts moved from "not met" to "met" | 6 not met to met, 3 met to not met, 21 unchanged | **wrong wording**: 3 is a net change (F-08) |
| One gold list, 4 of 4 requirements found | 4 / 4 | holds |
| 4 of 6 "verdict cells" matched blind, 6 of 6 corrected | 4/6 and 6/6 | holds, but these are 6 comparisons per FundFit requirement (2 requirements x 3 founders), not 6 cells of the gold list (which has 12); say "compared verdicts" |
| 6.7 min by hand, 0.8 to 2.2 min review, 3.6 to 4.5 min saved (54 to 67%) | same | holds; the 3 min list time is counted in each case and the founder time is estimated (said in the report) |
| `FUNDFIT_MAX_CALLS`: calls per session (README) | per analysis | wrong (F-05) |

## 4. Third-party content

| File | Source | robots.txt for this path | Terms | Keep in a public repository? |
| --- | --- | --- | --- | --- |
| `google_startups_africa.txt` | startup.google.com | allowed | Google terms; no content licence | doubtful: owner decides |
| `tef_entrepreneurship_programme.txt` | tonyelumelufoundation.org | allowed | no reuse clause found; "All Rights Reserved" | doubtful: owner decides |
| `villgro_eye_health.txt` | villgroafrica.org | allowed (asks a 20 s crawl delay) | no terms page; "All Rights Reserved" | doubtful: owner decides |
| `yc_faq.txt` | ycombinator.com | allowed | terms forbid copying, reproducing and scraping | **no** |
| `seedstars_faq.txt` | seedstarsworld.com | no rule | no site terms found; footer copyright | doubtful: owner decides |

Details and URLs: `docs/RESEARCH.md` R5. Dependencies: all permissive licences (section 0).

## 5. Tests

- 261 tests: provider core 34, extract 27, ingest 25, checks 23, citations 21, match 20, eval 18,
  HTTP adapters 17, graph 16, draft 10, sample mode 9, schemas 8, provider check 8, UI helpers 6,
  trace 6, theme 6, app 4, sources 1, smoke 1, runner 1.
- No test needs the network (whole suite passes with networking disabled). No flaky test seen in
  four runs.
- Gaps: no test for a 200 reply that is not JSON or has no choices (F-03); no test of the
  all-providers-failed path at the UI level (F-02); no adversarial call (F-06); no test that the
  sample flow makes no outside request (measured here with a browser, not in CI); the app tests
  cover 4 paths only.

## 6. Frugality

Per case, from `eval/results/` (first founder on a call = extraction + matching + drafting):

| Call | Characters | Model calls | Tokens |
| --- | --- | --- | --- |
| seedstars_faq | 2,036 | 8 | 14,493 |
| google_startups_africa | 3,617 | 8 | 18,986 |
| yc_faq | 13,612 | 12 | 36,723 |
| villgro_eye_health | 11,672 | 14 | 38,511 |
| tef_entrepreneurship_programme | 16,713 | 14 | 44,664 |

Each further founder on the same call adds 6 to 10 calls and 6,600 to 15,100 tokens (the
extraction is not repeated when the cache is on). Single-prompt baseline: about 10,000 to 12,000
tokens on the longest call (call text / 3.5 plus about 5,000 output tokens): **an estimate, not
measured**. What the extra cost buys: a second independent reading, quote checks and per-batch
validation. Possible savings: skip the second model when the first finds few requirements on a
short call; send only compared requirements (already done for dates).

## 7. Deployment (owner)

Facts from the Streamlit documentation, read 2026-12-14 (URLs in `docs/RESEARCH.md` R6): one
private app at a time; an app from a private repository is private; an app sleeps after 12 hours
without traffic; secrets are pasted in "Advanced settings"; the Python version is chosen there;
every push to the repository updates the app.

Steps the owner must do himself:
1. Decide whether the repository becomes public (the submission requires a public repository)
   and settle section 4 first.
2. share.streamlit.io: sign in with GitHub, new app, repository, branch `main`, file `app.py`,
   Python 3.12.
3. Secrets: `FUNDFIT_HOSTED = "1"`; add a Groq key only if a live run is wanted (it then spends
   the owner's free quota, at least 4 to 13 runs a day, see F-04).
4. Open the app, load a sample, go through both checkpoints, download the export.
5. Make the app public in its sharing settings, open it in a private window to check.
6. Visit it the day before judging and during judging: it sleeps after 12 hours.
7. From Wed 16 Dec 18:00 (Dakar), work on a branch: a push to `main` changes the live demo.
8. Render (backup): Blueprint from `render.yaml`, free plan, keys typed in the dashboard. Free
   instances sleep when idle: check the current free plan before relying on it.
