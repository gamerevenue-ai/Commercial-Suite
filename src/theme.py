# src/theme.py
# GameRevenue Enterprise design system.
#
# One place for: color palette, CSS injection, and the Altair chart theme.
# Every page calls theme.inject() first; every chart inherits the registered
# Altair theme. Keep ALL styling overrides here — Streamlit's internal class
# names shift between versions, so a single file limits the blast radius.

from __future__ import annotations

import altair as alt
import streamlit as st

# ── Palette ──────────────────────────────────────────────────────────────────
# Minimal enterprise palette: slate neutrals + one indigo accent.
# Semantic colors reserved for meaning, never decoration.
INK        = "#0f172a"   # near-black slate — headings
BODY       = "#334155"   # body text
MUTED      = "#64748b"   # captions, secondary
FAINT      = "#94a3b8"   # tertiary
LINE       = "#e2e8f0"   # hairlines, card borders
SURFACE    = "#f8fafc"   # card / panel background
ACCENT     = "#4f46e5"   # indigo — primary actions, "your game", P50 lines
ACCENT_SOFT= "#eef2ff"   # indigo tint for highlights
GOOD       = "#15803d"   # opportunity / positive
BAD        = "#b91c1c"   # risk / negative
WARN       = "#b45309"   # watch / caution
BAND       = "#c7d2fe"   # P10–P90 uncertainty band fill

SEVERITY_COLORS = {
    "risk":        BAD,
    "opportunity": GOOD,
    "watch":       WARN,
    "info":        MUTED,
}

CATEGORICAL = [ACCENT, "#0e7490", "#7c3aed", "#be185d", "#a16207", "#475569"]

_FONT = ('-apple-system, "Segoe UI", "Inter", Roboto, "Helvetica Neue", '
         'Arial, sans-serif')


# ── Altair theme ─────────────────────────────────────────────────────────────

def _altair_theme():
    return {
        "config": {
            "font": "Segoe UI, Inter, Roboto, Helvetica Neue, sans-serif",
            "background": "transparent",
            "view": {"stroke": "transparent"},
            "axis": {
                "labelColor": MUTED, "titleColor": MUTED,
                "gridColor": LINE, "domainColor": LINE, "tickColor": LINE,
                "labelFontSize": 11, "titleFontSize": 11, "titleFontWeight": 500,
            },
            "legend": {"labelColor": BODY, "titleColor": MUTED, "labelFontSize": 11},
            "range": {"category": CATEGORICAL},
            "bar": {"color": ACCENT},
            "line": {"color": ACCENT, "strokeWidth": 2.5},
            "point": {"color": ACCENT, "filled": True, "size": 70},
            "area": {"color": BAND, "opacity": 0.55},
        }
    }


alt.themes.register("gr_enterprise", _altair_theme)
alt.themes.enable("gr_enterprise")


# ── CSS ──────────────────────────────────────────────────────────────────────

_CSS = f"""
<style>
/* Typography & base */
html, body, [class*="css"], .stMarkdown, .stText {{
  font-family: {_FONT};
}}
h1 {{ color: {INK}; font-weight: 650; letter-spacing: -0.02em; font-size: 1.7rem; }}
h2 {{ color: {INK}; font-weight: 600; letter-spacing: -0.01em; font-size: 1.25rem; }}
h3 {{ color: {INK}; font-weight: 600; font-size: 1.05rem; }}
p, li {{ color: {BODY}; }}
.stCaption, [data-testid="stCaptionContainer"] {{ color: {MUTED} !important; }}

/* Tighten the default vertical rhythm a touch */
.block-container {{ padding-top: 2.4rem; }}

/* Sidebar: quieter, flatter */
[data-testid="stSidebar"] {{
  background: {SURFACE};
  border-right: 1px solid {LINE};
}}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {{ font-size: 0.95rem; }}

/* Metric cards */
[data-testid="stMetric"] {{
  background: #ffffff;
  border: 1px solid {LINE};
  border-radius: 10px;
  padding: 14px 16px 12px 16px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}}
[data-testid="stMetricLabel"] {{ color: {MUTED}; font-size: 0.78rem; }}
[data-testid="stMetricValue"] {{
  color: {INK}; font-weight: 650;
  font-size: clamp(1.25rem, 1.6vw, 1.9rem);  /* survives narrow columns */
}}
/* Deltas are used as quiet captions, not up/down signals — hide the arrow. */
[data-testid="stMetricDelta"] svg {{ display: none; }}
[data-testid="stMetricDelta"] {{ font-size: 0.78rem; }}

/* Buttons */
.stButton button[kind="primary"], .stDownloadButton button[kind="primary"] {{
  background: {ACCENT}; border: 1px solid {ACCENT}; border-radius: 8px;
  font-weight: 550;
}}
.stButton button[kind="secondary"], .stDownloadButton button {{
  border-radius: 8px;
}}

/* Tabs: underline style, no pill */
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 550; color: {MUTED}; }}
.stTabs [aria-selected="true"] {{ color: {ACCENT}; }}

/* Dataframes / tables */
[data-testid="stDataFrame"] {{ border: 1px solid {LINE}; border-radius: 10px; }}

/* Expanders as quiet cards */
[data-testid="stExpander"] {{
  border: 1px solid {LINE}; border-radius: 10px; background: #ffffff;
}}

/* Dividers lighter */
hr {{ border-color: {LINE}; }}

/* Hide Streamlit chrome that breaks the product feel */
#MainMenu, footer {{ visibility: hidden; }}
</style>
"""


def inject() -> None:
    """Apply the enterprise theme. Call once at the top of every page."""
    alt.themes.enable("gr_enterprise")
    st.markdown(_CSS, unsafe_allow_html=True)
