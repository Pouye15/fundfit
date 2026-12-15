# Architecture

FundFit is one Streamlit app around a LangGraph graph (`fundfit/graph.py`). Its nodes are
ingest, extract, merge, match, checkpoint1, draft, check, checkpoint2 and export. Blue boxes
call a model; grey boxes are plain code; the two orange boxes stop the graph until the founder
answers (LangGraph `interrupt`). The "rules and readiness" box is code that runs inside match
(hard rules) and for the screen and the export (questions, checklist, dates).

```mermaid
flowchart TD
    A([Call: pasted text, PDF or web address]) --> I[ingest<br/>clean the text, drop navigation lines]
    I --> E1[extract, model 1<br/>Groq gpt-oss-120b]
    I --> E2[extract, model 2<br/>OpenRouter Nemotron]
    E1 --> M[merge<br/>keep quotes found word for word,<br/>drop sentences that speak to an AI,<br/>one model only = to confirm]
    E2 --> M
    M --> X[match<br/>requirements vs founder facts]
    F([Founder facts F1, F2, ...]) --> X
    X --> R[rules and readiness<br/>no valid fact = unknown,<br/>questions for missing facts, key dates]
    R --> C1{{Checkpoint 1<br/>apply or not, with a reason}}
    C1 -- do not apply --> L[(decision log + checklist export)]
    C1 -- apply --> D[draft<br/>sees the founder facts only]
    D --> K[check<br/>numbers, names, currencies, months<br/>must be in the cited facts]
    K --> C2{{Checkpoint 2<br/>approve, edit or reject each answer}}
    C2 --> O[(Markdown export:<br/>answers, checklist, evidence, decisions)]

    classDef model fill:#1f3b5c,stroke:#7da7d9,color:#fff
    classDef code fill:#2b2b30,stroke:#8a8a93,color:#fff
    classDef human fill:#5c3b1f,stroke:#d9a77d,color:#fff
    class E1,E2,X,D model
    class I,M,R,K code
    class C1,C2 human
```

## What each part does

| Node | Who | Input | Output | Guard rail |
| --- | --- | --- | --- | --- |
| ingest | code | text, PDF or URL | clean text | URL checks before connecting; bidi and control characters removed |
| extract | 2 models, independently | the call, between two markers | requirements with a quote | output validated against a schema |
| merge | code | both lists | one list | a quote not found in the call is dropped; a sentence that speaks to an AI is dropped and shown |
| match | 1 model | requirements (dates excluded) and facts | verdicts with fact ids | no valid fact id = `unknown` |
| readiness, dates | code | verdicts, quotes | questions, checklist, days left, `.ics` | no advice; nothing guessed |
| checkpoint 1 | founder | everything above | apply or not, reason required | the graph waits |
| draft | 1 model | founder facts and questions, never the call | sentences citing facts | told it has not read the call |
| check | code | drafts | flagged sentences | names, numbers, currencies or months not in the cited facts; claims about the program |
| checkpoint 2 | founder | each draft | approve, edit or reject | nothing is approved automatically |
| export | code | approved answers | Markdown | unsupported sentences left out unless edited |

## Around the graph

- **Providers** (`fundfit/providers/`): one adapter per provider, a fallback chain, a rate
  limiter that follows each free tier, a call budget per visitor session, and a disk cache for
  local runs (off when `FUNDFIT_HOSTED=1`).
- **Trace** (`fundfit/trace.py`): step, model, time, tokens and errors of every call. Never the
  prompt, the call text or the founder's facts.
- **Sample mode** (`fundfit/sample_mode.py`): results computed ahead of time with the real
  pipeline on a fictional call. The graph is seeded with them and still stops at both
  checkpoints; no model is called.
- **Evaluation** (`eval/`): runs the pipeline on 5 public calls and writes
  [eval/REPORT.md](../eval/REPORT.md). It works without the call texts (positions and hashes of
  the quotes are stored).

## Second interface: web (FastAPI and React)

The same graph also runs behind a small web API, with a React page in front of it. The graph,
the prompts, the models, the checks and the rules are the same code: `fundfit/api/` only calls
`FundFitRun` (start, resume, seed, snapshot) and turns its state into JSON. Streamlit stays as it
was and is the fallback.

```mermaid
flowchart LR
    B[Browser<br/>React, TypeScript, Tailwind] -- JSON, one session id --> A[FastAPI<br/>fundfit/api]
    A -- progress events SSE --> B
    A --> S[(Sessions in memory<br/>1 hour, 200 at most)]
    A --> G[FundFitRun<br/>same LangGraph graph]
    G --> P[Providers, rules,<br/>sample mode]
    A -- files --> B
```

- Each visitor has a session held in memory: nothing is written to disk and a restart forgets
  it (the page then says so and keeps what the person typed).
- A live analysis runs as a background job; the page follows it through a stream of events
  (with a slow poll as a safety net if the host cuts the stream). At most
  `FUNDFIT_MAX_ANALYSES` run at once (2 by default).
- Both checkpoints are enforced by the server, not only by the page: a draft is not shown
  before checkpoint 1 is answered, and the export needs every answer decided.
- A visitor's own key travels in one request body, is used for that run only and is neither
  stored nor logged.
- The page and the API are served from one address, with a strict content security policy
  (`default-src 'self'`): nothing comes from a third-party server.
- Colours come from `fundfit/ui/theme.py` (`scripts/export_tokens.py`) and TypeScript types
  from the API description (`scripts/export_openapi.py`); a test fails when the generated
  files are out of date. A second test runs every stored sample through the API and through the
  graph directly and compares the results.

## Files

| Folder | Content |
| --- | --- |
| `app.py` | Streamlit wizard (6 steps) |
| `fundfit/api/` | web API around the same graph (sessions, jobs, events, exports) |
| `web/` | React page (`src/features/` one file per step), Playwright tests in `web/e2e/` |
| `fundfit/` | pipeline, rules, export |
| `fundfit/providers/` | model access |
| `fundfit/ui/theme.py` | colours and components |
| `samples/` | fictional founders, fictional demo call, precomputed results, URLs of the public calls |
| `eval/` | evaluation, gold lists filled by hand, report |
| `tests/` | unit and app tests, no network needed |
