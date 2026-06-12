# src/ui.py
# Reusable UI components for GameRevenue Enterprise pages.
# Pure presentation — no business logic. All HTML kept here so pages stay clean.

from __future__ import annotations

import html as _html

import streamlit as st

from src import theme


def page_header(title: str, subtitle: str = "") -> None:
    """Page title with a quiet subtitle. Replaces emoji st.title() headers."""
    sub = (f'<p style="color:{theme.MUTED}; margin:2px 0 0 0; font-size:0.92rem;">'
           f"{_html.escape(subtitle)}</p>" if subtitle else "")
    st.markdown(
        f'<div style="margin-bottom: 0.8rem;">'
        f'<h1 style="margin:0;">{_html.escape(title)}</h1>{sub}</div>',
        unsafe_allow_html=True,
    )


def section(title: str, caption: str = "") -> None:
    """Section header with hairline — replaces the numbered-emoji subheaders."""
    cap = (f'<span style="color:{theme.MUTED}; font-weight:400; font-size:0.85rem;'
           f' margin-left:10px;">{_html.escape(caption)}</span>' if caption else "")
    st.markdown(
        f'<div style="margin: 1.6rem 0 0.6rem 0; padding-bottom: 6px;'
        f' border-bottom: 1px solid {theme.LINE};">'
        f'<span style="color:{theme.INK}; font-weight:600; font-size:1.08rem;">'
        f"{_html.escape(title)}</span>{cap}</div>",
        unsafe_allow_html=True,
    )


def chip(label: str, severity: str = "info") -> str:
    """Inline severity chip HTML (RISK / OPPORTUNITY / WATCH / INFO)."""
    color = theme.SEVERITY_COLORS.get(severity, theme.MUTED)
    return (
        f'<span style="display:inline-block; padding:1px 9px; border-radius:99px;'
        f' font-size:0.68rem; font-weight:650; letter-spacing:0.06em;'
        f' color:{color}; background:{color}14; border:1px solid {color}33;'
        f' text-transform:uppercase; vertical-align:middle;">{_html.escape(label)}</span>'
    )


def insight_card(title: str, severity: str, body: str, action: str = "",
                 impact: str = "", confidence: str = "") -> None:
    """A single insight as a bordered card with severity accent."""
    color = theme.SEVERITY_COLORS.get(severity, theme.MUTED)
    meta_bits = []
    if impact:
        meta_bits.append(f'<span style="font-weight:650; color:{theme.INK};">{_html.escape(impact)}</span>')
    if confidence:
        meta_bits.append(f'<span style="color:{theme.MUTED};">Confidence: {_html.escape(confidence)}</span>')
    meta = (" &nbsp;·&nbsp; ".join(meta_bits))
    meta_html = f'<div style="font-size:0.82rem; margin-top:6px;">{meta}</div>' if meta else ""
    action_html = (
        f'<div style="font-size:0.85rem; margin-top:8px; color:{theme.BODY};">'
        f'<span style="font-weight:600; color:{theme.INK};">Action&nbsp;</span>'
        f"{_html.escape(action)}</div>" if action else ""
    )
    st.markdown(
        f'<div style="border:1px solid {theme.LINE}; border-left:3px solid {color};'
        f' border-radius:10px; padding:12px 16px; margin-bottom:10px; background:#fff;">'
        f'<div style="display:flex; align-items:center; gap:10px;">'
        f'{chip(severity, severity)}'
        f'<span style="font-weight:600; color:{theme.INK};">{_html.escape(title)}</span>'
        f"</div>"
        f'<div style="color:{theme.BODY}; font-size:0.88rem; margin-top:6px;">{_html.escape(body)}</div>'
        f"{meta_html}{action_html}</div>",
        unsafe_allow_html=True,
    )


def confidence_badge(score: int) -> str:
    """0–100 composite confidence rendered as a colored badge string."""
    if score >= 70:
        color, label = theme.GOOD, "High"
    elif score >= 45:
        color, label = theme.WARN, "Medium"
    else:
        color, label = theme.BAD, "Low"
    return (
        f'<span style="font-weight:650; color:{color};">{score}/100 ({label})</span>'
    )


def empty_state(title: str, body: str, link_page: str | None = None,
                link_label: str = "") -> None:
    """Friendly empty-state panel used when a page has no project data yet."""
    st.markdown(
        f'<div style="border:1px dashed {theme.FAINT}; border-radius:12px;'
        f' padding:28px 32px; text-align:center; background:{theme.SURFACE};'
        f' margin: 1rem 0;">'
        f'<div style="font-weight:600; color:{theme.INK}; font-size:1.02rem;">'
        f"{_html.escape(title)}</div>"
        f'<div style="color:{theme.MUTED}; font-size:0.9rem; margin-top:6px;">'
        f"{_html.escape(body)}</div></div>",
        unsafe_allow_html=True,
    )
    if link_page:
        st.page_link(link_page, label=link_label or "Get started")
