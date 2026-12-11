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

1. M1: `schemas.py`, `citations.py` (+ tricky-quote tests), provider adapters with fake
   providers for tests, dual-model extraction with merge and rejected list.
2. Get a second working provider (see open questions).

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
- OpenRouter: no key yet. A free key would give a second working provider.
- With only Groq working, "two different providers" for extraction is not possible yet. Fallback:
  two different Groq models, but the second candidate must be found first.
