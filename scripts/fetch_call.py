"""Store the text of ONE public funding call, with its source address.

Usage:
    python scripts/fetch_call.py NAME URL                      # download and extract the text
    python scripts/fetch_call.py NAME URL --text-file FILE     # the text was pasted by hand

Writes samples/calls/NAME.txt and samples/calls/NAME.url. Use the second form for pages that
refuse automatic downloads: save the pasted text in a file and give the page address.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fundfit.ingest import IngestError, clean_text, fetch_url_text  # noqa: E402

OUT_DIR = ROOT / "samples" / "calls"
MIN_USEFUL_CHARS = 1500


def store(name: str, url: str, text: str) -> int:
    """Write the call and its address. Returns the number of characters stored."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{name}.txt").write_text(text + "\n", encoding="utf-8")
    (OUT_DIR / f"{name}.url").write_text(url + "\n", encoding="utf-8")
    return len(text)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("name", help="short file name, for example orange_corners")
    ap.add_argument("url", help="public address of the page (stored next to the text)")
    ap.add_argument("--text-file", type=Path, help="text pasted by hand instead of a download")
    args = ap.parse_args(argv[1:])
    try:
        if args.text_file:
            text = clean_text(args.text_file.read_text(encoding="utf-8"))
            if not text:
                print("The text file is empty.")
                return 1
        else:
            text, _ = fetch_url_text(args.url)
    except IngestError as exc:
        print(f"Could not read {args.url}: {exc}")
        return 1
    n = store(args.name, args.url, text)
    note = "" if n >= MIN_USEFUL_CHARS else f"  (short: under {MIN_USEFUL_CHARS} characters)"
    print(f"Stored {n} characters in samples/calls/{args.name}.txt{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
