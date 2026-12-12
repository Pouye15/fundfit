"""Download the 5 public funding calls listed in samples/calls/sources.yaml.

Usage:
    python scripts/fetch_calls.py            # fetch what is missing, report the rest
    python scripts/fetch_calls.py --refresh  # download again, replacing stored texts
    python scripts/fetch_calls.py --include-proposed  # also the pages waiting for confirmation

An entry with ``mode: manual`` is never downloaded: a person pastes its text, then runs
    python scripts/fetch_call.py NAME URL --text-file FILE
Prints one line per call: stored length, source address, and what is still to do.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fetch_call import MIN_USEFUL_CHARS, OUT_DIR, store  # noqa: E402

from fundfit.ingest import IngestError, fetch_url_text  # noqa: E402

SOURCES = OUT_DIR / "sources.yaml"


def main(argv: list[str]) -> int:
    refresh = "--refresh" in argv
    include_proposed = "--include-proposed" in argv
    entries = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["calls"]
    todo = 0
    for e in entries:
        name, url, manual = e["name"], e.get("url"), e.get("mode") == "manual"
        txt = OUT_DIR / f"{name}.txt"
        label = f"{name:<34}"
        if txt.exists() and not (refresh and not manual):
            n = len(txt.read_text(encoding="utf-8"))
            saved = (OUT_DIR / f"{name}.url").read_text(encoding="utf-8").strip()
            print(f"{label} stored, {n:>6} chars  {saved}")
            continue
        if e.get("proposed") and not include_proposed:
            print(f"{label} PROPOSED, not downloaded (confirm, then --include-proposed)")
            continue
        if manual or not url:
            todo += 1
            print(f"{label} WAITING FOR PASTED TEXT. Save it to a file, then run:")
            print(f"{'':<35}python scripts/fetch_call.py {name} <URL> --text-file <FILE>")
            continue
        try:
            text, final_url = fetch_url_text(url)
        except IngestError as exc:
            todo += 1
            print(f"{label} FAILED ({exc})")
            continue
        n = store(name, url, text)
        warn = "" if n >= MIN_USEFUL_CHARS else "  (short)"
        print(f"{label} downloaded, {n:>6} chars  {final_url}{warn}")
    print(f"\n{todo} call(s) still to do." if todo else "\nAll calls are stored.")
    return 1 if todo else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
