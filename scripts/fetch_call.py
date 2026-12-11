"""Download the text of a public funding call and store it with its source URL.

Usage:
    python scripts/fetch_call.py <url> <name>

Writes samples/calls/<name>.txt and samples/calls/<name>.url.
"""

from __future__ import annotations

import sys
from pathlib import Path

import trafilatura

OUT_DIR = Path(__file__).resolve().parent.parent / "samples" / "calls"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    url, name = argv[1], argv[2]
    html = trafilatura.fetch_url(url)
    text = trafilatura.extract(html) if html else None
    if not text:
        print(f"Could not read a text from {url}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{name}.txt").write_text(text + "\n", encoding="utf-8")
    (OUT_DIR / f"{name}.url").write_text(url + "\n", encoding="utf-8")
    print(f"Stored {len(text)} characters in samples/calls/{name}.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
