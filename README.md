# FundFit

An eligibility checker for funding calls (grants and accelerators).

FundFit reads a call, finds its requirements with **exact quotes**, compares them with a
founder's facts, and drafts application answers using **only those facts**. A human decides at
two checkpoints: (1) apply or not, (2) validate each answer.

Status: work in progress (hackathon project). See [docs/DEVLOG.md](docs/DEVLOG.md) for the
current state and next steps.

## Quick start

Requirements: Python 3.12, `make`.

```bash
make setup            # creates .venv and installs pinned dependencies
make test             # unit tests (no network needed)
make lint             # ruff checks
make run              # starts the Streamlit app
make check-providers  # tests which free model providers work today
```

## Free model providers

FundFit only uses free open-weight models or free tiers. Keys are read from environment
variables, never from the code. Copy `.env.example` to `.env` (not tracked by git) and fill in
your own free keys:

| Variable | Provider |
| --- | --- |
| `GROQ_API_KEY` | Groq (open-weight models) |
| `GEMINI_API_KEY` | Google Gemini (free tier of Google AI Studio) |
| `OPENROUTER_API_KEY` | OpenRouter (free models) |

`make check-providers` runs one small extraction per provider that has a key and prints, for
each model: JSON validity, latency, token counts and rate-limit headers. It never prints keys.

## Settings

| Variable | Meaning | Default |
| --- | --- | --- |
| `FUNDFIT_HOSTED` | `1` on a shared, hosted deployment: turns the local reply cache off | off |
| `FUNDFIT_CACHE` | `off` disables the reply cache (kept in `.cache/llm`, never committed) | on |
| `FUNDFIT_MAX_CALLS` | model calls allowed per session | 120 |
| `FUNDFIT_<PROVIDER>_MODEL` | override the default model (`GROQ`, `GEMINI`, `OPENROUTER`) | see `fundfit/providers/registry.py` |

Free tiers have small limits (Groq: 8,000 tokens per minute). Every step shares one rate limiter
per provider and one cache, so a repeated run on the same inputs costs no model call locally.

## Privacy

Demo data only. Free AI providers may use inputs to improve their models. Do not enter
personal data. All founder profiles in `samples/` are fictional. Funding call texts come from
public pages, and the source URL is stored next to each text.

## Limits

Early development: the extraction, matching, drafting and wizard are not implemented yet.
