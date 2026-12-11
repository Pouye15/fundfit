#!/usr/bin/env bash
# Create .venv with Python 3.12 and install the pinned dependencies.
set -euo pipefail
cd "$(dirname "$0")/.."

PY312="$(command -v python3.12 || true)"
if [ -z "$PY312" ]; then
  echo "Python 3.12 was not found. Install it, then run 'make setup' again." >&2
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  if ! "$PY312" -m venv .venv 2>/dev/null; then
    # The venv module can be missing on Debian/Ubuntu: fall back to uv.
    rm -rf .venv
    if ! command -v uv >/dev/null 2>&1; then
      python3 -m pip install --user --quiet uv
      export PATH="$HOME/.local/bin:$PATH"
    fi
    uv venv --python "$PY312" .venv
  fi
fi

if command -v uv >/dev/null 2>&1 || [ -x "$HOME/.local/bin/uv" ]; then
  export PATH="$HOME/.local/bin:$PATH"
  uv pip install --python .venv/bin/python -r requirements-dev.txt
else
  .venv/bin/python -m pip install --quiet -r requirements-dev.txt
fi

echo "Setup done. Next: make test, make lint, make run, make check-providers"
