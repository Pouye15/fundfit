"""Design tokens, contrast maths and the page CSS for the dark dashboard look.

Pure Python (no Streamlit import) so the colours can be unit-tested. System fonts only and no
remote asset: the CSS never loads anything from the network.
"""

from __future__ import annotations

import html
from collections.abc import Sequence

# --- tokens ---------------------------------------------------------------------------------
BG = "#030303"
CARD = "#0E0E12"
BORDER = "#26262B"  # decorative card outline
CONTROL_BORDER = "#8A8A93"  # outline of inputs and buttons (needs 3:1 against the card)
RADIUS_PX = 14
TEXT = "#FEFEFE"
TEXT_2 = "#9F9FA0"
ACCENT = "#7D7AB5"
ACCENT_SOFT = "#C2ACDD"
ON_ACCENT = "#030303"  # text on an accent-coloured button (white would be only 3.9:1)

# Status colours. Each one is always shown with an icon AND a word, never colour alone.
STATUS = {
    "met": {"color": "#4ADE80", "icon": "✓", "word": "Met"},
    "not_met": {"color": "#F87171", "icon": "✕", "word": "Not met"},
    "unknown": {"color": "#FBBF24", "icon": "?", "word": "Unknown"},
    "informative": {"color": TEXT_2, "icon": "ℹ", "word": "Informative"},
    "preference": {"color": ACCENT_SOFT, "icon": "◐", "word": "Preference"},
    "unsupported": {"color": "#F87171", "icon": "⚠", "word": "Unsupported claim"},
}
# Highlight backgrounds for quotes in the call text (the text on them stays TEXT).
MARK_HIGH = "#3A3868"
MARK_MEDIUM = "#5A4A12"

FONT_STACK = (
    'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif'
)
MONO_STACK = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace'


# --- contrast (WCAG 2.x) ----------------------------------------------------------------------
def _linear(channel: int) -> float:
    c = channel / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast(fg: str, bg: str) -> float:
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def contrast_table() -> list[tuple[str, str, str, float]]:
    """(name, foreground, background, ratio) for every text/background pair the UI uses."""
    rows = [
        ("Text on page", TEXT, BG),
        ("Text on card", TEXT, CARD),
        ("Secondary text on page", TEXT_2, BG),
        ("Secondary text on card", TEXT_2, CARD),
        ("Accent on page", ACCENT, BG),
        ("Accent on card", ACCENT, CARD),
        ("Soft accent on card", ACCENT_SOFT, CARD),
        ("Button text on accent", ON_ACCENT, ACCENT),
        ("Text on highlighted quote (two models)", TEXT, MARK_HIGH),
        ("Text on highlighted quote (one model)", TEXT, MARK_MEDIUM),
        ("Input and button outline on card", CONTROL_BORDER, CARD),
    ]
    rows += [(f"Status '{s['word']}' on card", s["color"], CARD) for s in STATUS.values()]
    return [(name, fg, bg, round(contrast(fg, bg), 2)) for name, fg, bg in rows]


# --- small HTML builders (everything dynamic is escaped) ---------------------------------------
def badge(kind: str, text: str | None = None) -> str:
    """A status badge: icon + word. ``kind`` is a key of STATUS."""
    s = STATUS[kind]
    label = html.escape(text or s["word"])
    return (
        f'<span class="ff-badge" style="color:{s["color"]};border-color:{s["color"]}">'
        f'<span aria-hidden="true">{s["icon"]}</span> {label}</span>'
    )


def chip(fact_id: str, title: str = "") -> str:
    """A fact chip such as F1. The full fact text is in the tooltip."""
    t = f' title="{html.escape(title, quote=True)}"' if title else ""
    return f'<span class="ff-chip"{t}>{html.escape(fact_id)}</span>'


def tag(text: str) -> str:
    """A neutral label (kind, confidence...)."""
    return f'<span class="ff-tag">{html.escape(text)}</span>'


def metric_cards(items: Sequence[tuple[str, str | int, str]]) -> str:
    """A row of metric cards: (label, value, hint)."""
    cells = "".join(
        f'<div class="ff-metric"><div class="ff-metric-label">{html.escape(label)}</div>'
        f'<div class="ff-metric-value">{html.escape(str(value))}</div>'
        f'<div class="ff-metric-hint">{html.escape(hint)}</div></div>'
        for label, value, hint in items
    )
    return f'<div class="ff-metrics">{cells}</div>'


def steps_nav(steps: Sequence[str], current: int, *, trace_open: bool = False) -> str:
    """The step list for the sidebar. Done: check mark. Current: arrow. Upcoming: circle."""
    rows = []
    for i, name in enumerate(steps, start=1):
        if i < current:
            state, icon, note = "done", "✓", "done"
        elif i == current and not trace_open:
            state, icon, note = "current", "▸", "current step"
        elif i == current:
            state, icon, note = "done", "▸", "current step"
        else:
            state, icon, note = "todo", "○", "not yet"
        rows.append(
            f'<li class="ff-step ff-{state}"'
            f"{' aria-current=step' if state == 'current' else ''}>"
            f'<span class="ff-step-icon" aria-hidden="true">{icon}</span>'
            f"<span>{i}. {html.escape(name)}</span>"
            f'<span class="ff-sr">({note})</span></li>'
        )
    return f'<ol class="ff-steps" aria-label="Steps">{"".join(rows)}</ol>'


def card_note(title: str, body: str, kind: str = "informative") -> str:
    """A card used for empty states and notes."""
    s = STATUS[kind]
    return (
        f'<div class="ff-note"><div class="ff-note-title" style="color:{s["color"]}">'
        f'<span aria-hidden="true">{s["icon"]}</span> {html.escape(title)}</div>'
        f"<div>{html.escape(body)}</div></div>"
    )


# --- CSS --------------------------------------------------------------------------------------
def css() -> str:
    return f"""
:root {{ --ff-bg:{BG}; --ff-card:{CARD}; --ff-border:{BORDER}; --ff-text:{TEXT};
  --ff-text2:{TEXT_2}; --ff-accent:{ACCENT}; --ff-soft:{ACCENT_SOFT}; --ff-radius:{RADIUS_PX}px; }}
html, body, .stApp, [class*="st-"], button, input, textarea, select {{
  font-family:{FONT_STACK} !important; }}
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-icons {{
  font-family:"Material Symbols Rounded", "Material Icons" !important; }}
code, pre, .ff-mono {{ font-family:{MONO_STACK} !important; }}
.stApp {{ background:{BG}; color:{TEXT}; }}
header[data-testid="stHeader"] {{ background:transparent; }}
.block-container {{ padding-top:3.2rem; max-width:1280px; }}

/* no animation anywhere */
*, *::before, *::after {{ animation:none !important; transition:none !important;
  scroll-behavior:auto !important; }}

/* visible keyboard focus */
:focus-visible, button:focus-visible, input:focus-visible, textarea:focus-visible,
[role="radio"]:focus-visible, [role="tab"]:focus-visible, summary:focus-visible {{
  outline:3px solid {ACCENT_SOFT} !important; outline-offset:2px !important; }}

/* cards */
[class*="st-key-card"] {{
  background:{CARD}; border:1px solid {BORDER}; border-radius:{RADIUS_PX}px; padding:1rem 1.1rem; }}
[class*="st-key-card"] {{ margin-bottom:.8rem; }}
.st-key-topbar {{ background:{CARD}; border:1px solid {BORDER}; border-radius:{RADIUS_PX}px;
  padding:.5rem 1rem; margin-bottom:1rem; }}
.st-key-topbar h1, .st-key-topbar h2, .st-key-topbar p {{ margin:0; padding:0; }}
.ff-title {{ font-size:1.15rem; font-weight:650; margin:0; }}
.ff-counter {{ color:{TEXT_2}; font-size:.9rem; text-align:right; }}
.ff-counter b {{ color:{TEXT}; }}

/* sidebar */
section[data-testid="stSidebar"] {{ background:{CARD}; border-right:1px solid {BORDER}; }}
.ff-brand {{ font-size:1.3rem; font-weight:700; margin:.2rem 0 .8rem; }}
.ff-brand span {{ color:{ACCENT_SOFT}; }}
.ff-steps {{ list-style:none; margin:0 0 .8rem; padding:0; }}
.ff-step {{ display:flex; gap:.6rem; align-items:center; padding:.45rem .7rem; margin:.15rem 0;
  border-radius:10px; color:{TEXT_2}; }}
.ff-step.ff-current {{ background:{BG}; color:{TEXT}; border:1px solid {ACCENT}; font-weight:650; }}
.ff-step.ff-done {{ color:{TEXT}; }}
.ff-step-icon {{ width:1.2rem; text-align:center; color:{ACCENT_SOFT}; }}
.ff-sr {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0);
  white-space:nowrap; }}
.ff-warn {{ background:{BG}; border:1px solid {STATUS["unknown"]["color"]};
  border-radius:{RADIUS_PX}px; padding:.7rem .9rem; font-size:.88rem; margin-top:.8rem; }}
.ff-warn b {{ color:{STATUS["unknown"]["color"]}; }}

/* badges, chips, tags */
.ff-badge {{ display:inline-block; border:1px solid; border-radius:999px; padding:.05rem .6rem;
  font-size:.82rem; font-weight:600; margin-right:.35rem; white-space:nowrap; }}
.ff-chip {{ display:inline-block; background:{BG}; border:1px solid {ACCENT}; color:{ACCENT_SOFT};
  border-radius:8px; padding:0 .45rem; font-size:.8rem; font-family:{MONO_STACK};
  margin-right:.3rem; }}
.ff-tag {{ display:inline-block; background:{BG}; border:1px solid {BORDER}; color:{TEXT_2};
  border-radius:8px; padding:0 .5rem; font-size:.8rem; margin-right:.35rem; }}

/* metric cards */
.ff-metrics {{ display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:.8rem;
  margin:0 0 1rem; }}
.ff-metric {{ background:{CARD}; border:1px solid {BORDER}; border-radius:{RADIUS_PX}px;
  padding:.8rem 1rem; }}
.ff-metric-label {{ color:{TEXT_2}; font-size:.85rem; }}
.ff-metric-value {{ font-size:2rem; font-weight:700; line-height:1.2; }}
.ff-metric-hint {{ color:{TEXT_2}; font-size:.8rem; }}
@media (max-width:900px) {{ .ff-metrics {{ grid-template-columns:repeat(2, minmax(0,1fr)); }} }}

/* call text and quotes */
.ff-call {{ white-space:pre-wrap; line-height:1.6; }}
.ff-call mark {{ color:{TEXT}; padding:0 2px; border-radius:4px; }}
.ff-call mark.ff-high {{ background:{MARK_HIGH}; border-bottom:2px solid {ACCENT_SOFT}; }}
.ff-call mark.ff-medium {{ background:{MARK_MEDIUM};
  border-bottom:2px dashed {STATUS["unknown"]["color"]}; }}
.ff-call mark.ff-soft {{ text-decoration:underline dotted; text-underline-offset:3px; }}
.ff-call sup {{ font-size:.7em; color:{TEXT_2}; }}
.ff-quote {{ border-left:3px solid {ACCENT}; padding:.1rem 0 .1rem .8rem; margin:.4rem 0;
  color:{TEXT}; }}
.ff-unsupported {{ border:1px solid {STATUS["unsupported"]["color"]}; border-radius:10px;
  padding:.5rem .7rem; margin:.4rem 0; }}
.ff-gap {{ border:1px dashed {STATUS["unknown"]["color"]}; border-radius:10px;
  padding:.5rem .7rem; margin:.4rem 0; }}
.ff-note {{ background:{CARD}; border:1px dashed {BORDER}; border-radius:{RADIUS_PX}px;
  padding:1rem 1.1rem; color:{TEXT_2}; }}
.ff-note-title {{ font-weight:650; margin-bottom:.2rem; }}
.ff-insight {{ background:{CARD}; border:1px solid {ACCENT}; border-radius:{RADIUS_PX}px;
  padding:.9rem 1.1rem; margin-bottom:1rem; }}
.ff-insight-title {{ color:{ACCENT_SOFT}; font-weight:650; margin-bottom:.2rem; }}

/* widgets */
.stButton > button, .stDownloadButton > button {{ border-radius:10px;
  border:1px solid {CONTROL_BORDER}; background:{CARD}; color:{TEXT}; }}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{
  background:{ACCENT}; color:{ON_ACCENT}; border-color:{ACCENT}; font-weight:650; }}
.stButton > button:disabled {{ color:{TEXT_2}; border-style:dashed; }}
.stTextInput input, .stTextArea textarea, .stNumberInput input,
div[data-baseweb="select"] > div {{ border:1px solid {CONTROL_BORDER} !important;
  border-radius:10px !important; background:{BG} !important; color:{TEXT} !important; }}
.stCaption, [data-testid="stCaptionContainer"] {{ color:{TEXT_2} !important; }}
[data-testid="stStatusWidget"], [data-testid="stStatus"] {{ border-radius:{RADIUS_PX}px; }}
div[data-testid="stAlert"] {{ border-radius:{RADIUS_PX}px; }}
"""
