# FundFit

An eligibility checker for funding calls (grants and accelerators).

FundFit reads a call, finds its requirements with **exact quotes**, compares them with a
founder's facts, and drafts application answers using **only those facts**. A human decides at
two checkpoints: (1) apply or not, (2) validate each answer.

Hackathon project. State and next steps: [docs/DEVLOG.md](docs/DEVLOG.md). Measured results:
[eval/REPORT.md](eval/REPORT.md). Hosting: [docs/DEPLOY.md](docs/DEPLOY.md).

| Document | Content |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | diagram, what each step does, guard rails |
| [docs/RESPONSIBLE_AI.md](docs/RESPONSIBLE_AI.md) | data, privacy, human judgment, limits, bias, failure cases |
| [docs/MODELS_AND_COST.md](docs/MODELS_AND_COST.md) | models used at run time, calls and tokens per run, frugality |
| [docs/TIME_SAVED.md](docs/TIME_SAVED.md) | time-saved estimate, inputs and limits |
| [docs/TIME_STUDY.md](docs/TIME_STUDY.md) | protocol and sheet to time independent reviewers |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 3-minute demo |

## The problem

A small team loses hours reading a funding call to learn whether it may apply, then writes
answers under pressure. FundFit shortens the first read and shows its evidence, so that the
founder can check it. It never decides for them and never invents a fact.

## How it works

```mermaid
flowchart LR
    A([call]) --> E[extract<br/>2 models] --> M[merge<br/>code] --> X[match<br/>1 model] --> C1{{Checkpoint 1<br/>founder: apply?}}
    C1 -- yes --> D[draft<br/>1 model] --> K[check<br/>code] --> C2{{Checkpoint 2<br/>founder: each answer}} --> O([export])
    C1 -- no --> L([checklist and decision log])
```

Details, with every guard rail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

| Step | Who | Guard rail |
| --- | --- | --- |
| Extract | two models, independently | a quote that is not in the call text is dropped |
| Merge | code | one model only = "to confirm" |
| Instruction check | code | a call sentence that speaks to an AI is shown to the human, never used as a requirement |
| Match | a model | no valid fact cited = `unknown`; dates are not compared |
| Missing facts | code | each `unknown` verdict becomes a question for the founder; no advice |
| Key dates | code | dates read from the quotes, days left, calendar file; nothing is guessed |
| Checkpoint 1 | **the founder** | a reason is required |
| Draft | a model | receives only the founder's facts |
| Check | code | numbers, names, currencies and months must be in the cited facts |
| Checkpoint 2 | **the founder** | nothing is approved automatically |

## Quick start

Requirements: Python 3.12, `make`.

```bash
make setup            # creates .venv and installs pinned dependencies
make test             # unit tests (no network needed)
make lint             # ruff checks
make run              # starts the Streamlit app
make check-providers  # tests which free model providers work today
```

Second interface (React page and FastAPI server, same pipeline; needs Node 20 or later):

```bash
make web-build        # npm ci and production build in web/dist
make api              # http://127.0.0.1:8000 (keys are read from .env, as for Streamlit)
make web-test         # type check and unit tests of the page
make web-e2e          # browser tests (Playwright) on the examples, keyboard path included
docker build -f Dockerfile.web -t fundfit-web . && docker run --rm -p 8000:8000 fundfit-web
```

The two interfaces call the same graph and give the same results; see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The Streamlit app is the fallback.

In the web interface, `/` is a home page (what FundFit does, how it works, why a person stays
in charge, what was measured and its limits) and `/app` is the application. The button
**Try the fictional example** on the home page opens `/app?example`, which starts the sample
run by itself. `/api/health` and the rest of the API are unchanged.

Docker (same app, hosted settings):

```bash
docker compose up --build   # http://localhost:8501, FUNDFIT_HOSTED=1 (disk cache off)
```

Without any key, click **Try an example** on the first screen (or switch on **Sample mode**): it
loads a result computed ahead of time with real models, on a fictional call and for a fictional
founder. No model is called, and you still make both decisions yourself.

Screenshots of the wizard (sample data) are in `docs/screenshots/`.

![Requirements with highlighted quotes](docs/screenshots/step3_requirements.png)

The second interface (fictional example, precomputed; the notice "Precomputed example" stays on
screen): a home page, then the requirements with their exact quotes, the hidden-instruction
warning, verdicts with the facts they cite, checkpoint 1, drafts with cited facts and the key dates.

![Home page of the web interface: the line "Read the call. Check the facts. You decide." and the button "Try the fictional example"](docs/images/01-landing.png)
![Requirements: the fictional call with highlighted exact quotes on the left, one card per requirement on the right](docs/images/02-requirements.png)
![A sentence of the call that speaks to AI tools, shown to the person and never used as a requirement](docs/images/03-hidden-instruction.png)
![Eligibility: knockout requirements with met and unknown verdicts and the founder facts they cite](docs/images/04-eligibility.png)
![Checkpoint 1: "Do you apply to this call?", the choice Apply or Do not apply, and the required reason](docs/images/04b-checkpoint1.png)
![Draft answers with the facts each sentence cites, and checkpoint 2 with approve, edit or reject per answer](docs/images/05-drafts.png)
![Key dates of the call with the days left, and the button that adds them to a calendar](docs/images/07-key-dates.png)

On a phone (390 px wide):

![The same page on a phone, with the notice "Precomputed example" and the four counts](docs/images/07-mobile.png)

These pictures were taken on 2026-12-15 from the hosted demo, with real clicks and no state
injected; they are cropped and scaled, never retouched. "Days left" on the key dates are the days
counted on that day.

## Evaluation

```bash
make gold-template   # empty forms in eval/gold/, to be filled by people
make gold-check      # checks the filled forms
make eval            # real run on the stored calls (uses your free quota), then the report
make report          # report only, no model call
```

Read [eval/gold/README.md](eval/gold/README.md) before filling a form. What is not measured is
written as "not measured".

Measured on 2026-12-12 and 13 (5 public calls, 3 fictional founders, one run each). The texts
of these calls belong to their publishers and are not redistributed here; `make fetch-calls`
downloads them from their URLs (the YC page must be pasted by hand, as its terms ask):

- https://startup.google.com/programs/accelerator/africa/
- https://www.tonyelumelufoundation.org/tef-entrepreneurship-programme
- https://villgroafrica.org/funding_calls/eye-health-innovation-accelerator/
- https://www.ycombinator.com/faq
- https://www.seedstarsworld.com/faqs/

The report works without the texts: it keeps the position and a hash of each short quote.


| Measure | Result |
| --- | --- |
| Proposed quotes that exist word for word in the call | 170/170 |
| Requirements found by both models | 59/105 (56%) |
| Verdicts turning to `unknown` when the cited facts are removed | 19/29 (66%; 23/29 in the first run) |
| Time saved on the eligibility check, **1 short call only** | 3.6 to 4.5 min of 6.7 per founder |
| Time saved on drafting | not measured |

The time figure is weak evidence. It covers one call. The time by hand is partly estimated (list of
requirements: 3 min, timed; 3.67 min per founder: estimated). The review with FundFit was timed by
someone who already knew the call, so the saving is likely overstated.

Against a gold list filled by hand, **1 short call only** (4/4 gold requirements found):

| Compared with the person | First pass, blind | Corrected list, **not blind** |
| --- | --- | --- |
| Compared verdicts that agree | 4/6 | 6/6 |
| Same case outcome | 1/3 | 3/3 |

A compared verdict is one FundFit requirement for one founder (2 requirements x 3 founders),
against the person's verdicts on the gold items it holds. After seeing FundFit's output, the
author of the list corrected 2 cells of the gold list on which the two disagreed. The corrected figures lean in FundFit's favour; the blind ones are the independent
measure. The first pass is kept unchanged in [eval/blind/](eval/blind/).

The first run also found that exclusion lists were read backwards. After the fix, of the 30
exclusion verdicts, 6 moved from "not met" to "met" and 3 the other way (net +3 "met"); 21 did not
change. Details in [eval/REPORT.md](eval/REPORT.md).

## Responsible use

- Evidence first: every requirement carries the exact words of the call.
- Uncertainty is shown: `unknown`, "to confirm", "preference", "unsupported claim".
- Two human checkpoints; the summary card gives counts and no advice.
- The trace keeps metadata only (step, model, time, tokens), never prompts or founder facts.
- A person must read the official call: FundFit can miss a requirement.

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
| `FUNDFIT_MAX_CALLS` | model calls allowed per visitor session (kept across "Start over") | 120 |
| `FUNDFIT_<PROVIDER>_MODEL` | override the default model (`GROQ`, `GEMINI`, `OPENROUTER`) | see `fundfit/providers/registry.py` |

Free tiers have small limits (Groq: 8,000 tokens per minute). Every step shares one rate limiter
per provider and one cache, so a repeated run on the same inputs costs no model call locally.

## Privacy

Demo data only. Free AI providers may use inputs to improve their models. Do not enter
personal data. All founder profiles in `samples/` are fictional. The demo call in
`samples/demo/` is fictional too, written for this project. The texts of the 5 real public calls
used for the measures are not in this repository, only their URLs.

## Limits

- The web address reader checks addresses before connecting but does not defend against DNS
  rebinding. Some sites block automated readers: paste the text instead.
- The number of requirements found varies between runs and models. Quotes are always checked
  against the call text, but a requirement can be missed (see `eval/REPORT.md`).
- The unsupported-claim check compares words and numbers, not meaning.
- The interface was tested with scripted sessions, not yet with real users.
