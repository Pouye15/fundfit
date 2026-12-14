# Deployment

Two options. Both need an account on the hosting service and put the app online, so the owner
of the project does these steps. They have **not been run yet**; only the Docker image was built
and started locally.

Before you start:

- Use only free plans. If a service asks for a card or billing, stop.
- Keys go in the service's dashboard, never in a file of the repository.
- A public address means visitors use your free quota. The sample mode needs no key: you can
  deploy without any key and visitors can add their own.
- Keep `FUNDFIT_HOSTED=1`: it turns the disk cache off on a shared server.

## Option A: Streamlit Community Cloud (main)

Facts about the service come from its documentation (read on 2026-12-14, addresses in
[RESEARCH.md](RESEARCH.md), section R6): one private app at a time; an app from a private
repository starts private; an app with no traffic for 12 hours goes to sleep; every push to the
repository updates the app; apps are hosted in the United States.

### 1. Private app first

1. Sign in at share.streamlit.io with GitHub.
2. Allow access to private repositories (an extra step, not part of signing in): your GitHub
   username (upper left) > **Settings** > **Linked accounts** > under **Source control**,
   **Connect here** > **Authorize streamlit**. Deploying also needs admin rights on the
   repository
   ([documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account),
   read on 2026-12-14).
3. New app: this repository, branch `main`, main file `app.py`.
4. Advanced settings: Python **3.12**. In **Secrets**, paste the block below with your keys.
5. Deploy, then do the checks at the end of this page.

```toml
FUNDFIT_HOSTED = "1"
GROQ_API_KEY = "your key"
OPENROUTER_API_KEY = "your key"
FUNDFIT_MAX_CALLS = "40"
```

| Secret | Needed | What it does |
| --- | --- | --- |
| `FUNDFIT_HOSTED` | yes | turns the disk cache off on a shared server |
| `GROQ_API_KEY` | for a live analysis | first model |
| `OPENROUTER_API_KEY` | for a live analysis | second model, so that two models read the call |
| `FUNDFIT_MAX_CALLS` | recommended | limit of model calls for one visitor session (default 120). A full analysis of the demo call, with drafts, takes about 10 calls |
| `GEMINI_API_KEY` | no | leave it out |

### 2. Make it public (for the jury)

1. In the GitHub repository settings, change the visibility to public.
2. In the app's sharing settings, make the app public.
3. Open the address in a private browser window (not signed in) and do the checks again.
4. The app sleeps after 12 hours without traffic: open it shortly before a demo.

## Option B: Render (backup)

1. Sign in at render.com with GitHub.
2. New > Blueprint, choose the repository: Render reads `render.yaml` (Docker, free plan).
3. Type the keys when asked (they are marked `sync: false`), or leave them empty.
4. The address is public. Free instances sleep when idle, so the first visit is slow. Check
   the current limits of the free plan.

## Local Docker (checked)

```bash
docker compose up --build    # http://localhost:8501
```

## After deploying, check

- The banner "Demo data only" is visible.
- "Try an example" works with no key: it shows the fictional call, the card about a sentence
  that speaks to an AI (step 3), the facts to add (step 4) and, after both checkpoints, the
  Markdown export.
- With a key, one short pasted call runs; the Trace view shows the calls and no cache hit.
