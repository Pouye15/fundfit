# Development log

Neutral running notes: state, next steps, decisions, measurements, how to resume, open questions.
Updated at every commit.

## State (2026-12-11, milestone M0)

Done:
- Repository skeleton, pinned dependencies (`requirements.txt`, `requirements-dev.txt`).
- `make setup`, `make test`, `make lint`, `make run`, `make check-providers`.
- `scripts/check_providers.py`: one structured extraction per provider key found in the
  environment. `scripts/fetch_call.py`: stores a public call text with its source URL.
- First sample call: `samples/calls/google_startups_africa.txt` (+ `.url`).
- Placeholder Streamlit page with the privacy banner.

Not started: schemas, citations, providers, extraction (M1); matching, graph, drafting (M2);
wizard (M3); evaluation (M4).

## Next steps

1. M1 (in progress): `schemas.py` and `citations.py` done. Next: provider adapters with a rate
   limiter, disk cache and fake providers for tests; dual-model extraction with merge and
   rejected list.
2. Find a second Gemini-free setup or keep OpenRouter as the second provider (see open questions).

## Decisions

- Python 3.12 in `.venv`. If the `venv` module is missing, `scripts/setup.sh` installs `uv`
  for the current user and uses it to create the environment.
- `requirements.txt` holds runtime dependencies; `requirements-dev.txt` adds pytest and ruff.
- Keys come from environment variables only. `make` targets load a local `.env` if present.
- Provider check uses JSON mode and validates the reply with Pydantic (provider-side
  structure is never trusted).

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
```

## Open questions

- Gemini: the key in use is refused by the free tier. Check that it was created in Google AI
  Studio, in a project where the free tier is available. If billing is requested, stop: only
  free tiers are allowed.
- OpenRouter is now the second working provider, but one call took 26 s and used 4.5k output
  tokens. Check whether another free OpenRouter model is faster.
- Gemma on OpenRouter was rate-limited upstream once: retry later before judging it.
