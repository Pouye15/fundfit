"""Write the OpenAPI description of the web API, the source of the TypeScript types.

Run ``make web-types`` (this script, then openapi-typescript). A test fails if
``web/openapi.json`` is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fundfit.api import create_app  # noqa: E402

OUT = ROOT / "web" / "openapi.json"


def render() -> str:
    return json.dumps(create_app(env={}).openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
