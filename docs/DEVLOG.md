# Development log

Neutral running notes: state, next steps, decisions, measurements, how to resume, open questions.
Updated at every commit.

## State (2026-12-12, milestone M1)

Done:
- M0: skeleton, pinned dependencies, `make setup/test/lint/run/check-providers`, provider check.
- M1: `schemas.py`, `citations.py`, provider layer (`fundfit/providers/`), `extract.py`,
  `scripts/run_extraction.py` (`make extract-demo`). 108 tests, all offline.
- Live run of the dual-model extraction on the sample call (see Measurements).

Not started: matching, graph, drafting, checks, trace (M2); wizard (M3); evaluation (M4).

## Next steps

1. M2: `match.py` (hard rules on fact ids), `graph.py` with two interrupts, `draft.py`,
   `checks.py`, `trace.py` (uses the observer hook already in the provider layer).
2. Tests with a scripted fake provider for each failure case listed in the plan.
3. Gemini key still refused by the free tier (see open questions).

## Decisions

- Python 3.12 in `.venv`. If the `venv` module is missing, `scripts/setup.sh` installs `uv`
  for the current user and uses it to create the environment.
- `requirements.txt` holds runtime dependencies; `requirements-dev.txt` adds pytest and ruff.
- Keys come from environment variables only. `make` targets load a local `.env` if present.
- Provider check uses JSON mode and validates the reply with Pydantic (provider-side
  structure is never trusted).

- Provider layer: every adapter extends `Provider`, which adds the session call limit, the
  per-provider rate limiter (sliding windows), the disk cache, the schema instruction, Pydantic
  validation and the repair loop (2 retries max). Adapters only implement one HTTP call.
- Rate limits per provider (`providers/registry.py`): Groq 8,000 tokens/minute and 1,000
  requests/day (read from headers). OpenRouter 20 requests/minute (documented limit for free
  models, not measured). Gemini 10 requests/minute (a guess; the key is refused). The limiter
  reserves an estimate (prompt chars / 3.5 + 2,500 output tokens), then replaces it by the
  real count. Waits longer than 90 s raise `RateLimited`, so the chain moves to the next provider.
- Cache: `.cache/llm/<sha256>.json` holding only the validated reply text (never the prompt),
  keyed by provider, model, messages, temperature and schema. Off with `FUNDFIT_CACHE=off`.
  Repeated runs cost no call.
- Fallback chain: retry with backoff (1 s, 2 s...) on 429/5xx/timeouts, then next provider.
  A refused key or free tier disables that provider for the session. The model that really
  answered is credited in `found_by`, so two chains that end on the same model do not count as
  agreement.
- Extraction splits long calls at line breaks (9,000 characters) to stay under the Groq token
  limit. Returned quotes are always the slice of the original call text, not the model's copy.
  A leading list bullet is left out of the highlighted span.
- Merge rule: same requirement if spans overlap by 50% (intersection over union) or quotes are
  at least 85% similar. If kinds differ, `knockout` wins.

## Measurements (provider check, 2026-12-11, sample call of 3,779 characters)

| Provider | Model | Result |
| --- | --- | --- |
| Groq | `openai/gpt-oss-120b` | OK. 12 requirements, 12/12 quotes found verbatim, 4.3 s, 898 prompt + 1,809 completion tokens |
| Groq | `openai/gpt-oss-20b` | Fails twice (HTTP 400 `json_validate_failed`): the model's JSON is rejected by the provider in JSON mode |
| Groq | `qwen/qwen3.8-27b` | HTTP 429: output-token-per-minute limit is 1,000, too small for this task |
| Gemini | `gemini-2.5-flash`, `gemini-3.5-flash` | HTTP 403: "free tier is not available for this project" |
| OpenRouter | `google/gemma-4-31b-it:free`, `nvidia/nemotron-3.5-super-vl:free` | Not tested: no key |

Second run, same day, after the OpenRouter key was added:

| Provider | Model | Result |
| --- | --- | --- |
| Groq | `openai/gpt-oss-120b` | OK again. 11 requirements, 11/11 quotes verbatim, 4.3 s, 898 + 1,782 tokens. Not identical to run 1 (12 requirements) although temperature is 0 |
| Groq | `openai/gpt-oss-20b` | Fails again (HTTP 400 `json_validate_failed`) |
| Gemini | `gemini-2.5-flash`, `gemini-3.5-flash` | Still HTTP 403, same "free tier is not available for this project" message |
| OpenRouter | `nvidia/nemotron-3.5-super-vl:free` | OK. 10 requirements, 10/10 quotes verbatim, 25.9 s (slow), 887 + 4,562 tokens, no rate-limit headers sent |
| OpenRouter | `google/gemma-4-31b-it:free` | HTTP 429: "temporarily rate-limited upstream" (to retry later) |

Today two providers work (Groq and OpenRouter), so two-provider extraction is possible.
Output varies between runs even at temperature 0: the disk cache is needed for repeatable
evaluation runs.

### Dual-model extraction, live (2026-12-12, sample call, Groq gpt-oss-120b + OpenRouter nemotron)

| Measure | Value |
| --- | --- |
| Requirements after merge | 15 |
| Found by both models (high) | 6 (40%) |
| Groq only / OpenRouter only | 6 / 3 |
| Quotes proposed / located / rejected | Groq 12/12/0, OpenRouter 9/9/0 |
| Approximate matches | 0 |
| Model calls, tokens in/out | 2 calls, 2,347 / 6,800 |
| Wall time | 38.7 s (OpenRouter is the slow one); second run 0.1 s from cache, 0 calls |

One run on one call: no conclusion on quality yet. The gold lists (M4) will give recall.
Both models copied every quote verbatim on this call, so the rejected list was empty; the
rejection path is covered by tests only.

Groq free limits seen in response headers: 1,000 requests per day, 8,000 tokens per minute.
One extraction uses about 2,700 tokens, so about 3 extractions per minute at most.

OpenRouter free catalog on 2026-12-11 (ids with `:free`): 11 models; the two above were chosen
as open-weight candidates that accept `response_format`.

## Resume commands

```bash
git pull
make setup
make test && make lint
set -a; . ./.env; set +a    # if keys are in a local .env
make check-providers
make extract-demo      # live dual-model extraction on the sample call
```

## Open questions

- Gemini: the key in use is refused by the free tier. Check that it was created in Google AI
  Studio, in a project where the free tier is available. If billing is requested, stop: only
  free tiers are allowed.
- OpenRouter is the second working provider, but one call took 26 s and used 4.5k output
  tokens. Check whether another free OpenRouter model is faster.
- The tests show the cache would also be shared between users of a hosted app (same prompt,
  same reply). Decide before M3 whether to turn it off there.
- Gemma on OpenRouter was rate-limited upstream once: retry later before judging it.
