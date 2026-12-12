SHELL := /bin/bash
PY := .venv/bin/python
# Load keys from a local .env file when it exists (the file is not tracked).
ENVLOAD := set -a; [ -f .env ] && . ./.env; set +a;

.PHONY: setup test lint format run check-providers extract-demo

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

check-providers:
	$(ENVLOAD) $(PY) scripts/check_providers.py --json .cache/provider_check.json

extract-demo:
	$(ENVLOAD) $(PY) scripts/run_extraction.py
