import json
import re
from pathlib import Path

from fundfit.ui import theme
from fundfit.ui_helpers import insight_text

ROOT = Path(__file__).parent.parent


def test_text_colours_reach_aa_contrast():
    for name, _fg, _bg, ratio in theme.contrast_table():
        floor = 3.0 if "outline" in name else 4.5
        assert ratio >= floor, (name, ratio)


def test_every_status_has_icon_and_word():
    for key, s in theme.STATUS.items():
        assert s["icon"] and s["word"], key
        assert key in theme.badge(key) or s["word"] in theme.badge(key)


def test_css_loads_nothing_remote_and_has_no_animation():
    css = theme.css()
    assert "http" not in css and "@import" not in css and "url(" not in css
    assert "animation:none" in css
    assert "focus-visible" in css


def test_config_matches_tokens():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text()
    for token in (theme.BG, theme.CARD, theme.TEXT, theme.ACCENT, theme.BORDER):
        assert token.lower() in cfg.lower()


def test_html_builders_escape():
    assert "<script>" not in theme.badge("met", "<script>x</script>")
    assert "<script>" not in theme.chip("F1", '"><script>')
    assert "<b>" not in theme.metric_cards([("<b>x</b>", "<i>", "<u>")])


def test_insight_states_counts_and_gives_no_advice():
    p = next((ROOT / "samples" / "precomputed").glob("*.json"))
    text = insight_text(json.loads(p.read_text())["values"])
    assert re.search(r"\d+ requirements found", text)
    assert not re.search(r"\b(should|recommend|advise|apply now|do not apply|worth)\b", text, re.I)
    assert insight_text({"requirements": []}) == "No requirement was found in this call."
