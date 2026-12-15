# Deployment

Three options. All need an account on the hosting service and put the app online, so the owner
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

## Option C: second interface (React and API) on Render

This puts the web interface online instead of Streamlit. It is built from `Dockerfile.web`
(a Node stage builds the page, a Python stage runs the API and serves it). The image was built
and started locally with `FUNDFIT_HOSTED=1`, the browser tests passed against it, and it holds no
key or secret. It has **not** been put online yet: the owner does the account steps.

Why Render: it is the only host we found whose free plan runs a Docker service. Hugging Face
Docker Spaces need a paid plan and Koyeb asks for a card (pages read on 2026-12-15).

What the Render documentation says about its free web service (read on 2026-12-15): 0.1 CPU and
512 MB of memory, 750 free hours a month, the service spins down after 15 minutes without
traffic and takes about a minute to wake up, it "might restart at any time", and its disk is
not kept. Two things are **not** stated in the pages we read, so check them on the screen: whether
a card is asked when you create the account (if it is, stop), and how long a connection may stay
open (the page also polls the server every 4 seconds, so a cut stream does not lose the result).

Steps (the owner):

1. Sign in at render.com with GitHub. If a card or billing is asked, stop here.
2. New > Web Service, choose the repository and the branch to deploy.
3. Language: Docker. Dockerfile path: `Dockerfile.web`. Instance type: Free.
4. Health check path: `/api/health`.
5. Environment: type `GROQ_API_KEY` and `OPENROUTER_API_KEY` in the dashboard (never in a file),
   or leave them empty: the examples need no key and visitors can add their own. Optionally set
   `FUNDFIT_MAX_ANALYSES` to `1` (memory is small). Do not set `PORT`: Render sets it.
6. Create the service and wait for the first build (a few minutes).

What visitors will notice, and what to do about it:

- After 15 minutes without traffic the first visit takes about a minute. Open the address a
  couple of minutes before a demo or a jury visit.
- A restart forgets the sessions in memory. The page then shows "The free server restarted and
  forgot this analysis" and keeps the call and the facts that were typed; the examples start
  again in one click.
- Rate limits of the free model providers apply, as for Streamlit.

Streamlit (option A) remains the main address until this one has been checked by hand.

## Local Docker (checked)

```bash
docker compose up --build    # http://localhost:8501 (Streamlit)
docker build -f Dockerfile.web -t fundfit-web . && docker run --rm -p 8000:8000 fundfit-web
                             # http://localhost:8000 (web interface)
```

## Addresses of the web interface

- `/`: home page. `/app`: the application. `/app?example`: the application, with the fictional
  example started. Any other path shows the home page. `/api/health` and the API are the same
  as before; the host's health check keeps working.
- The home page asks `/api/health` once in the background when it opens, so that a sleeping free
  host starts waking up while the visitor reads.
- The sharing preview (Open Graph tags in `web/index.html`) points to
  `https://fundfit-2ocq.onrender.com/og.png`, an image of the repository (`web/public/og.png`,
  1200 x 630, no real data). If the service address changes, change that one line.

## After deploying, check

- The banner "Demo data only" is visible.
- "Try an example" works with no key: it shows the fictional call, the card about a sentence
  that speaks to an AI (step 3), the facts to add (step 4) and, after both checkpoints, the
  Markdown export.
- With a key, one short pasted call runs; the Trace view shows the calls and no cache hit.
