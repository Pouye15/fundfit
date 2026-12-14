# Models, calls and tokens (run time)

This page lists the models the app calls when it runs, and what one run costs in calls and
tokens. Every number comes from `eval/results/` (runs of 2026-12-12 and 13, disk cache off) or
from the precompute of the demo call (2026-12-14). Nothing here is an estimate unless it says
so.

## Models

| Provider | Model | Role in FundFit | Plan | Limits the app follows |
| --- | --- | --- | --- | --- |
| Groq | `openai/gpt-oss-120b` | extraction (model 1), matching, drafting | free tier, no card | 8,000 tokens/min, 200,000 tokens/day, 1,000 requests/day (read from response headers on 2026-12-11; the daily token limit ran out on 2026-12-12) |
| OpenRouter | `nvidia/nemotron-3.5-super-vl:free` | extraction (model 2); fallback for the other steps | free model, no credit | 20 requests/min (documented limit for free models, not measured) |
| Google AI Studio | `gemini-2.5-flash` | optional third provider | free tier | not used: the key tried was refused by the free tier |

Each provider is optional: with one key, every step uses that model and the screen says that
requirements found by one model only must be confirmed. With no key, sample mode works and calls
no model. Models can be changed with `FUNDFIT_GROQ_MODEL`, `FUNDFIT_OPENROUTER_MODEL` and
`FUNDFIT_GEMINI_MODEL`.

Libraries used at run time (Streamlit, LangGraph, Pydantic, httpx, pypdf, trafilatura) are
listed with their licences in [THIRD_PARTY.md](../THIRD_PARTY.md). No other AI service is
called.

## Calls and tokens per run

One run = one call and one founder, from the pasted text to the drafts. 5 public calls, 3
fictional founders, one run each.

| Call | Characters | Model calls, first founder | Tokens, first founder | Each extra founder on the same call |
| --- | --- | --- | --- | --- |
| seedstars_faq | 2,036 | 8 | 14,075 to 14,493 | 6 calls, 6,637 to 7,055 tokens |
| google_startups_africa | 3,617 | 8 | 18,710 to 18,986 | 6 calls, 7,138 to 7,414 tokens |
| villgro_eye_health | 11,672 | 14 | 37,957 to 38,950 | 10 calls, 14,066 to 15,059 tokens |
| yc_faq | 13,612 | 12 to 14 | 36,723 to 38,124 | 8 to 10 calls, 10,070 to 11,471 tokens |
| tef_entrepreneurship_programme | 16,713 | 14 | 43,801 to 44,664 | 10 calls, 13,188 to 14,051 tokens |

- Over the 15 runs: 8 to 14 model calls (median 12) and 14,075 to 44,664 tokens (median 37,498)
  for a first founder. Extraction is read once per call, so an extra founder costs only matching
  and drafting: 6 to 10 calls, 6,637 to 15,059 tokens (median 10,845).
- The whole evaluation (5 calls, 15 runs) used 138 calls and 259,978 tokens: 117,981 prompt and
  141,997 completion tokens (55% completion). The missing-fact test of the report is not
  included.
- Fictional demo call (2,782 characters), 3 founders: 25 calls and 44,466 tokens, plus 5 replies
  served from the local cache.
- Since 2026-12-14 the extraction prompt is 250 characters longer and the matching prompt 176
  characters longer (the call is marked as data). Not re-measured.

## Where the tokens go (frugality)

| Step | Who | Calls per run | Tokens per run | What it buys |
| --- | --- | --- | --- | --- |
| extract | 2 models | 2 to 4 (one per model per 9,000 characters) | 7,438 to 30,613 | two independent readings: 59 of 105 requirements were found by both models; the rest is marked "to confirm" |
| quote check, merge, instruction check | code | 0 | 0 | 170 of 170 proposed quotes exist word for word in the call |
| match | 1 model | 1 to 5 (8 requirements per call) | 1,696 to 9,700 | a verdict with the facts it relies on |
| hard rules, missing facts, dates, checklist | code | 0 | 0 | `unknown` without a valid fact; questions; days left |
| draft | 1 model | 5 (7 in one run) | 4,754 to 6,214 | answers that cite the founder's facts |
| check, export | code | 0 | 0 | unsupported names and numbers flagged |
| sample mode | none | 0 | 0 | the full flow without any key |

Extraction is the largest part: a median 62% of the tokens of a first founder.

Choices that save calls:

- Dates are shown but never sent to the matching model.
- The drafting model receives the founder's facts and the questions, never the call text.
- Replies are cached on disk when the app runs locally (`FUNDFIT_HOSTED=1` turns this off on a
  shared server).
- A rate limiter follows each free tier, so the app waits instead of being refused.
- One budget of model calls per visitor session (`FUNDFIT_MAX_CALLS`, default 120).
- Everything that can be checked by code is checked by code.

Not measured:

- Energy use and carbon.
- A single-prompt version of the same task. A rough estimate of 10,000 to 12,000 tokens on a long
  call is in [AUDIT.md](AUDIT.md); it was never run, so the share of tokens that the two-model
  reading and the separate steps add is unknown.
- Money: the plans above are free, so a run costs 0 EUR as long as the free limits hold.
