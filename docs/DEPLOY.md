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

1. Sign in at share.streamlit.io with GitHub and allow access to the repository.
2. New app: repository, branch `main`, main file `app.py`.
3. Advanced settings: Python 3.12. In **Secrets**, paste the lines of
   `.streamlit/secrets.toml.example` with your values (`FUNDFIT_HOSTED = "1"` at least).
4. Deploy. Open the app, load a sample and go through both checkpoints.
5. Who can open the app is a sharing setting. An app from a private repository starts private.
   Decide when to make it public (for the jury).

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
- Sample mode works with no key.
- With a key, one short pasted call runs; the Trace view shows the calls and no cache hit.
