SHELL := /bin/bash
PY := .venv/bin/python
# Load keys from a local .env file when it exists (the file is not tracked).
ENVLOAD := set -a; [ -f .env ] && . ./.env; set +a;

.PHONY: setup test lint format run web-generate web-build web-test web-e2e api web-dev check-providers extract-demo precompute fetch-calls gold-template gold-check eval report

setup:
	bash scripts/setup.sh

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format:
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

run:
	$(ENVLOAD) $(PY) -m streamlit run app.py

# Second frontend (FastAPI + React). Needs Node 20+ and `npm ci` in web/ once.
web-generate:
	$(PY) scripts/export_tokens.py
	$(PY) scripts/export_openapi.py
	cd web && npm run api-types

web-build:
	cd web && npm ci && npm run build

web-test:
	cd web && npm run typecheck && npm test

web-e2e: web-build
	cd web && npx playwright install chromium && npm run e2e

api:
	$(ENVLOAD) $(PY) -m fundfit.api

web-dev:
	cd web && npm run dev

check-providers:
	$(ENVLOAD) $(PY) scripts/check_providers.py --json .cache/provider_check.json

extract-demo:
	$(ENVLOAD) $(PY) scripts/run_extraction.py

precompute:
	$(ENVLOAD) $(PY) scripts/precompute_samples.py

fetch-calls:
	$(PY) scripts/fetch_calls.py

gold-template:
	$(PY) -m eval.gold template

gold-check:
	$(PY) -m eval.gold check

eval:
	$(ENVLOAD) $(PY) -m eval.run_eval
	$(PY) -m eval.report

report:
	$(PY) -m eval.report
