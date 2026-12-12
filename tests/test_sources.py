from pathlib import Path

import yaml

SOURCES = Path(__file__).resolve().parent.parent / "samples" / "calls" / "sources.yaml"


def test_five_calls_listed_and_each_stored_one_has_its_address():
    calls = yaml.safe_load(SOURCES.read_text())["calls"]
    assert len(calls) == 5 and len({c["name"] for c in calls}) == 5
    folder = SOURCES.parent
    for c in calls:
        assert c["mode"] in ("fetch", "manual")
        if c["mode"] == "fetch":
            assert c["url"].startswith("https://")
        txt = folder / f"{c['name']}.txt"
        if txt.exists():
            assert (folder / f"{c['name']}.url").read_text().strip().startswith("https://")
