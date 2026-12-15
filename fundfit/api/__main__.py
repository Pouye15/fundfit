"""Start the server: ``python -m fundfit.api``. PORT, HOST and FUNDFIT_WEB_DIR are read from the
environment. HOST is 127.0.0.1 unless set (the container sets 0.0.0.0 so the host can reach it)."""

import os
from pathlib import Path

import uvicorn

from .app import create_app

web_dir = os.environ.get("FUNDFIT_WEB_DIR") or (
    str(Path("web/dist")) if Path("web/dist/index.html").exists() else None
)
uvicorn.run(
    create_app(web_dir=web_dir),
    host=os.environ.get("HOST", "127.0.0.1"),
    port=int(os.environ.get("PORT", "8000")),
    access_log=False,  # a session id is in the path of every request: keep it out of logs
)
