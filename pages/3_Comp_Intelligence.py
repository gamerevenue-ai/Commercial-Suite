# pages/3_Comp_Intelligence.py
# Comp Intelligence — build and analyze the comparable set that anchors
# everything else. Similarity weighting, outlier detection, pricing
# distribution, comp-set confidence, and the positioning-derived forecast.
# Replaces pages/0_Comp_Set_Builder.py (same estimator, rebuilt analytics).

import altair as alt
import pandas as pd
import streamlit as st

from src import similarity, theme, ui
from src.estimator import Estimator
from src.format import fmt_price, fmt_units, fmt_usd
from src.pricing import net_at_price, snap_to_tier
from src.sidebar import TIER_LABELS, demo_banner, project_sidebar
from src.state import CompRow, save_project
from src.steam_client import (
    SteamAPIError,
    SteamClient,
    parse_app_details,
    parse_review_summary,
)

theme.inject()
proj = project_sidebar(show_forecast=False, show_assumptions=False)

ui.page_header("Comp Intelligence",
               "The comp set is the evidence base — price band, forecast, and confidence all inherit from it.")
demo_banner(proj)

# ── Steam genre mapping (coarse → engine taxonomy) ──────────────────────────
_GENRE_MAP = {
    "RPG": "Action RPG", "Action": "Action", "Adventure": "Adventure",
    "Strategy": "Turn-Based Strategy", "Simulation": "Simulation",
    "Racing": "Racing", "Sports": "Sports", "Casual": "Puzzle", "Indie": "Other",
}


def _map_genre(steam_genres: list) -> str:
    for g in steam_genres or []:
        if g in _GENRE_MAP:
            return _GENRE_MAP[g]
    return "Other"


# ── Cached fetchers (same pattern as the original page) ─────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def _search_steam(query: str) -> list:
    try:
        return SteamClient().search_games(query, max_results=8)
    except Exception:
        return []


@st.cache_data(ttl=86400, show_spinner=False)
def _fetch(appid: int) -> dict:
    try:
        client = SteamClient()
        details = parse_app_details(client.get_app_details(appid))
        reviews = parse_review_summary(client.get_review_summary(appid))
        if details.get("release_date"):
            details["release_date"] = None  # cache serialization
        return {"details": details, "reviews": reviews, "error": None}
    except SteamAPIError as e:
        return {"details": None, "reviews": None, "error": str(e)}
    except Exception as e:
        return {"details": None, "reviews": None, "error": f"Unexpected error: {e}"}


# Year-1 review back-calculation for older titles (carried from original page).
_YR1_SHARE = {0: 1.00, 12: 0.55, 24: 0.48, 36: 0.42, 60: 0.35}


def _yr1_reviews(total: int, age_months: float | None) -> tuple[int, bool]:
    if age_months is None or age_months < 12:
        return total, False
    for min_age in sorted(_YR1_SHARE, reverse=True):
        if age_months >= min_age:
            return max(1, int(total * _YR1_SHARE[min_age])), True
    return total, False


def _analyze_comp(appid: int, tier: str, gp: bool, ea: bool, short: bool) -> CompRow | None:
    data = _fetch(appid)
    if data["error"] or not data["details"] or not data["reviews"]:
        return None
    det, rev = data["details"], dict(data["reviews"])
    age = det.get("age_months")
    total = rev.get("total_reviews", 0)
    yr1, adjusted = _yr1_reviews(total, age)
    if adjusted:
        rev["total_reviews"] = yr1
        rev["total_positive"] = max(1, int(yr1 * rev.get("sentiment_ratio", 0.8)))
        rev["total_negative"] = yr1 - rev["total_positive"]
    genre = _map_genre(det.get("genres", []))
    try:
        est = Estimator().estimate(parsed_details=det, parsed_reviews=rev, genre=genre,
                                   quality_tier=tier, is_game_pass=gp,
                                   is_early_access=ea, is_short_game=short)
    except Exception:
        return None
    if not est.primary:
        return None
    flags = [f for f, on in [("GP", gp), ("EA", ea), ("Short", short),
                             ("Yr1-adjusted", adjusted)] if on]
    return CompRow(
        appid=appid, title=det.get("name", f"App {appid}"), genre=genre, tier=tier,
        price=det.get("current_price_usd"), age_months=age,
        reviews_yr1=yr1, reviews_total=total,
        sentiment=rev.get("sentiment_ratio", 0.0),
        multiplier=est.effective_multiplier,
        units_p10=int(est.primary.units_low), units_p50=int(est.primary.units_mid),
        units_p90=int(est.primary.units_high), flags=flags,
    )


# ── Add comps ────────────────────────────────────────────────────────────────
ui.section("Add comparables", "5–10 released titles your buyers also considered.")
c_q, c_t, c_f = st.columns([2.2, 1, 1.6])
with c_q:
    query = st.text_input("Search Steam", placeholder="e.g. Hades, Tunic, Sea of Stars")
with c_t:
    add_tier = st.radio("Tier", ["indie", "aa", "aaa"], horizontal=True,
                        format_func=lambda x: TIER_LABELS[x])
with c_f:
    f_gp = st.checkbox("Game Pass day-1", help="Suppresses Steam units ~73% — model corrects for it.")
    f_ea = st.checkbox("Early Access")
    f_short = st.checkbox("Short game (<10h)")

if query.strip():
    results = _search_steam(query.strip())
    if results:
        for r in results[:5]:
            rc1, rc2 = st.columns([4, 1])
            rc1.markdown(f"**{r.get('name', '?')}** · appid {r.get('appid')}")
            if rc2.button("Add", key=f"add_{r.get('appid')}", use_container_width=True):
                with st.spinner(f"Analyzing {r.get('name')}…"):
                    row = _analyze_comp(int(r["appid"]), add_tier, f_gp, f_ea, f_short)
                if row is None:
                    st.error("Could not analyze that title (no reviews or API error).")
                elif any(c.appid == row.appid for c in proj.comps):
                    st.warning("Already in the set.")
                else:
                    if proj.is_demo:
                        proj.comps, proj.events, proj.is_demo = [], [], False
                        proj.units_p10 = proj.units_p50 = proj.units_p90 = 0
                    proj.comps.append(row)
                    save_project(proj)
                    st.rerun()
    else:
        st.caption("No results — try the exact Steam store title.")

if not proj.comps:
    ui.empty_state("No comps yet", "Search above and add 5–10 comparable titles to begin.")
    st.stop()

# ── Analyze the set ──────────────────────────────────────────────────────────
similarity.apply_similarity_weights(proj)
similarity.flag_outliers(proj)
save_project(proj)

cs = similarity.comp_set_confidence(proj)
pct = similarity.comp_percentiles(proj)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Comps analyzed", len(proj.comps))
k2.metric("Comp-set confidence", f"{cs['score']}/100",
          f"size {cs['size']}/30 · sim {cs['similarity']}/40 · spread {cs['dispersion']}/30",
          delta_color="off")
k3.metric("Weighted median P50", fmt_units(pct["p50"]))
k4.metric("Weighted median price",
          fmt_price(pct["median_price"]) if pct["median_price"] else "—")
for note in cs["notes"]:
    st.caption(f"Note: {note}")

ui.section("The set", "Weights are similarity-driven; outliers are excluded from percentiles, not deleted.")
tbl = pd.DataFrame([{
    "Title": c.title, "Genre": c.genre, "Tier": TIER_LABELS.get(c.tier, c.tier),
    "Price": c.price, "Age (mo)": c.age_months,
    "Yr-1 reviews": c.reviews_yr1, "Sentiment": c.sentiment,
    "Multiplier": c.multiplier, "P50 units": c.units_p50,
    "Similarity": c.similarity, "Weight": c.weight,
    "Outlier": "Yes — " + c.outlier_reason if c.is_outlier else "",
    "Flags": ", ".join(c.flags) if c.flags else "",
} for c in proj.comps])
st.dataframe(tbl, hide_index=True, use_container_width=True,
             column_config={
                 "Price": st.column_config.NumberColumn(format="$%.2f"),
                 "Age (mo)": st.column_config.NumberColumn(format="%.0f"),
                 "Yr-1 reviews": st.column_config.NumberColumn(format="%,d"),
                 "Sentiment": st.column_config.NumberColumn(format="percent"),
                 "Multiplier": st.column_config.NumberColumn(format="%.1fx"),
                 "P50 units": st.column_config.NumberColumn(format="%,d"),
                 "Similarity": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
                 "Weight": st.column_config.NumberColumn(format="%.2f"),
             })

drop = st.multiselect("Remove comps", [c.title for c in proj.comps])
if drop:
    proj.comps = [c for c in proj.comps if c.title not in drop]
    save_project(proj)
    st.rerun()

# ── Distribution charts ──────────────────────────────────────────────────────
col_a, col_b = st.columns(2)
with col_a:
    ui.section("Pricing distribution")
    price_df = pd.DataFrame([{"Title": c.title, "Price": c.price, "Outlier": c.is_outlier}
                             for c in proj.comps if c.price])
    if not price_df.empty:
        strip = alt.Chart(price_df).mark_circle(size=120).encode(
            x=alt.X("Price:Q", axis=alt.Axis(format="$.0f")),
            y=alt.value(40),
            color=alt.condition(alt.datum.Outlier, alt.value(theme.WARN), alt.value(theme.ACCENT)),
            tooltip=["Title:N", alt.Tooltip("Price:Q", format="$.2f")],
        ).properties(height=90)
        rule = alt.Chart(pd.DataFrame([{"p": proj.base_price}])).mark_rule(
            color=theme.BAD, strokeDash=[5, 4]).encode(
            x="p:Q", tooltip=[alt.Tooltip("p:Q", format="$.2f", title="Your target")])
        st.altair_chart(strip + rule, use_container_width=True)
        st.caption("Red dashed line = your target price. Amber dots = flagged outliers.")
with col_b:
    ui.section("P50 units by comp")
    units_df = pd.DataFrame([{"Title": c.title, "P50": c.units_p50, "Weight": c.weight}
                             for c in proj.comps if c.units_p50 > 0])
    if not units_df.empty:
        bars = alt.Chart(units_df).mark_bar(cornerRadius=3).encode(
            x=alt.X("P50:Q", axis=alt.Axis(format=",.0s"), title="P50 units"),
            y=alt.Y("Title:N", sort="-x", title=None),
            opacity=alt.Opacity("Weight:Q", legend=None, scale=alt.Scale(range=[0.35, 1])),
            tooltip=["Title:N", alt.Tooltip("P50:Q", format=",.0f"),
                     alt.Tooltip("Weight:Q", format=".2f")],
        ).properties(height=max(120, 30 * len(units_df)))
        st.altair_chart(bars, use_container_width=True)
        st.caption("Bar opacity = similarity weight.")

# ── Positioning → forecast ───────────────────────────────────────────────────
ui.section("Derive your forecast", "Position your game inside the weighted comp distribution.")
positioning = st.select_slider(
    "Expected performance vs this comp set",
    options=["Bottom Quartile", "Lower-Mid", "Median", "Upper-Mid", "Top Quartile"],
    value=proj.positioning if proj.positioning in
    ["Bottom Quartile", "Lower-Mid", "Median", "Upper-Mid", "Top Quartile"] else "Median",
    help="Be honest — most games land at or below the median of their comp set.")

pos_map = {
    "Bottom Quartile": int(pct["p25"] * 0.6),
    "Lower-Mid": int((pct["p25"] + pct["p50"]) / 2 * 0.85),
    "Median": pct["p50"],
    "Upper-Mid": int((pct["p50"] + pct["p75"]) / 2),
    "Top Quartile": pct["p75"],
}
d_p50 = max(100, pos_map.get(positioning, pct["p50"]))
d_p10, d_p90 = max(100, int(d_p50 * 0.40)), int(d_p50 * 2.50)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Derived P10", fmt_units(d_p10))
m2.metric("Derived P50", fmt_units(d_p50))
m3.metric("Derived P90", fmt_units(d_p90))
from dataclasses import replace as _dc_replace
preview = net_at_price(
    _dc_replace(proj, units_p10=d_p10, units_p50=d_p50, units_p90=d_p90,
                comps=[], events=[]), proj.base_price) if d_p50 else None
m4.metric("Year-1 net preview (P50)", fmt_usd(preview["p50"]) if preview else "—",
          f"at {fmt_price(proj.base_price)}", delta_color="off")

if st.button("Adopt this forecast and comp median", type="primary"):
    proj.units_p10, proj.units_p50, proj.units_p90 = d_p10, d_p50, d_p90
    proj.positioning = positioning
    if pct["median_price"]:
        proj.comp_median_price = snap_to_tier(pct["median_price"])
    proj.is_demo = False
    save_project(proj)
    st.success("Saved to the project — the Command Center and both workbenches now use these numbers.")
    st.page_link("pages/0_Command_Center.py", label="Open the Command Center")
