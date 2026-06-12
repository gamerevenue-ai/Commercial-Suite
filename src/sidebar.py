# src/sidebar.py
# Shared project sidebar — every page edits the SAME GameProject through this,
# so inputs never drift between pages. Pages opt into the sections they need.

from __future__ import annotations

from datetime import date

import streamlit as st

from src.revenue_optimizer import (
    GENRE_ELASTICITY_DEFAULTS,
    STEAM_PRICE_TIERS,
    get_genre_elasticity,
)
from src.state import GameProject, load_project, save_project

GENRES = [g for g in GENRE_ELASTICITY_DEFAULTS if g != "Other"] + ["Other"]
TIER_LABELS = {"indie": "Indie", "aa": "AA", "aaa": "AAA"}
SENTIMENT_LABELS = {
    "very_positive": "Very Positive (85%+)",
    "mostly_positive": "Mostly Positive (70–84%)",
    "mixed": "Mixed (40–69%)",
}


def project_sidebar(show_forecast: bool = True, show_assumptions: bool = True,
                    show_launch: bool = False) -> GameProject:
    """Render the shared sidebar and return the (saved) project."""
    proj = load_project()

    with st.sidebar:
        st.markdown("**Project**")
        name = st.text_input("Game name", value=proj.name, placeholder="e.g. Hollow Knight")
        genres = st.multiselect("Genre(s)", GENRES,
                                default=[g for g in proj.genres if g in GENRES] or ["Action RPG"])
        if not genres:
            genres = ["Action RPG"]
        tier = st.radio("Quality tier", ["indie", "aa", "aaa"],
                        format_func=lambda x: TIER_LABELS[x],
                        index=["indie", "aa", "aaa"].index(proj.tier), horizontal=True)
        sentiment = st.radio("Expected reception", list(SENTIMENT_LABELS),
                             format_func=lambda x: SENTIMENT_LABELS[x],
                             index=list(SENTIMENT_LABELS).index(proj.sentiment))
        price_options = [f"${p:.2f}" for p in STEAM_PRICE_TIERS]
        cur_price = f"${min(STEAM_PRICE_TIERS, key=lambda p: abs(p - proj.base_price)):.2f}"
        base_price = float(st.select_slider("Target launch price (USD)", options=price_options,
                                            value=cur_price).replace("$", ""))

        units_p10, units_p50, units_p90 = proj.units_p10, proj.units_p50, proj.units_p90
        if show_forecast:
            st.divider()
            st.markdown("**Unit forecast (year 1)**")
            st.caption("From Comp Intelligence, or enter your own model's numbers.")
            units_p50 = st.number_input("P50 (expected)", min_value=0, max_value=10_000_000,
                                        value=int(proj.units_p50), step=1000)
            c1, c2 = st.columns(2)
            units_p10 = c1.number_input("P10 (low)", min_value=0, max_value=10_000_000,
                                        value=int(proj.units_p10 or units_p50 * 0.4), step=500)
            units_p90 = c2.number_input("P90 (high)", min_value=0, max_value=10_000_000,
                                        value=int(proj.units_p90 or units_p50 * 2.5), step=1000)

        comp_median, elasticity, dev_cost = proj.comp_median_price, proj.elasticity, proj.dev_cost
        if show_assumptions:
            st.divider()
            st.markdown("**Assumptions**")
            comp_median = st.number_input(
                "Comp-set median price (USD)", min_value=0.0, max_value=99.99,
                value=float(proj.comp_median_price or 0.0), step=1.0, format="%.2f",
                help="0 = not set. Auto-filled from Comp Intelligence — this anchors the price recommendation.")
            comp_median = comp_median or None
            genre_default = get_genre_elasticity(genres)
            elasticity = st.slider(
                "Price elasticity", min_value=-1.6, max_value=-0.3,
                value=float(proj.elasticity if proj.elasticity is not None else genre_default),
                step=0.1,
                help=f"Genre default {genre_default:.1f}. Sensitivity tool only — the comp anchor leads.")
            dev_cost_in = st.number_input("Dev cost (USD, optional)", min_value=0,
                                          value=int(proj.dev_cost or 0), step=25_000)
            dev_cost = float(dev_cost_in) if dev_cost_in > 0 else None

        launch_str = proj.launch_date
        if show_launch:
            st.divider()
            st.markdown("**Launch**")
            default_launch = proj.launch or date(2026, 9, 1)
            launch_str = st.date_input("Launch date", value=default_launch).isoformat()

    # Persist every render — cheap, and guarantees cross-page consistency.
    proj.name = name
    proj.genres = genres
    proj.tier = tier
    proj.sentiment = sentiment
    proj.base_price = base_price
    proj.units_p10, proj.units_p50, proj.units_p90 = int(units_p10), int(units_p50), int(units_p90)
    proj.comp_median_price = comp_median
    proj.elasticity = elasticity
    proj.dev_cost = dev_cost
    proj.launch_date = launch_str
    if proj.is_demo and (name and not name.endswith("(demo)")):
        proj.is_demo = False
    save_project(proj)
    return proj


def demo_banner(proj: GameProject) -> None:
    if proj.is_demo:
        st.info("Showing **demo data** so you can see the product working. "
                "Edit the sidebar or build a comp set to replace it with your game.",
                icon=None)
