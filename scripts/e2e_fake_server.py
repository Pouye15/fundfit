"""Serve the web interface with scripted fake model providers, for the browser tests.

No network and no key is used: the models are the scripted fakes of ``tests/test_api.py``. The
script runs out after one analysis, so start a new server for each browser run.

    python scripts/e2e_fake_server.py [PORT]
"""

import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fundfit.api import create_app  # noqa: E402
from tests.test_api import KEY_ENV, factory  # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8767
    app = create_app(env=KEY_ENV, deps_factory=factory, web_dir=str(ROOT / "web" / "dist"))
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)
