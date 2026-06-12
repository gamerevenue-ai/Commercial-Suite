# pages/1_Pricing_Workbench.py
# Pricing Strategy Workbench — comp positioning, price-revenue frontier,
# scenario triad, revenue-vs-units tradeoff, breakeven overlay, rationale.
# Replaces pages/3_Revenue_Optimizer.py (same engine, rebuilt product).

import altair as alt
import pandas as pd
import streamlit as st

from src import pricing, similarity, theme, ui
from src.format import fmt_price, fmt_units, fmt_usd
from src.revenue_optimizer import compute_breakeven
from src.sidebar import demo_banner, project_sidebar

theme.inject()
proj = project_sidebar(show_forecast=True, show_assumptions=True)

ui.page_header("Pricing Strategy Workbench",
               "Comp-anchored recommendation first; elasticity as the sensitivity check.")
demo_banner(proj)

if proj.comps:
    similarity.apply_similarity_weights(proj)
    similarity.flag_outliers(proj)

curve = pricing.project_curve(proj)
rec = pricing.recommend_price(proj, curve)

if not proj.has_forecast and rec is None:
    ui.empty_state("Nothing to price yet",
                   "Set a comp-set median (sidebar) for the recommendation, and a unit "
                   "forecast for revenue modeling. Comp Intelligence fills both.",
                   link_page="pages/3_Comp_Intelligence.py",
                   link_label="Build a comp set")
    st.stop()

# ── Recommendation ───────────────────────────────────────────────────────────
ui.section("Comp-anchored recommendation")
if rec:
    r1, r2, r3 = st.columns([1.2, 1, 1])
    r1.metric("Recommended price", fmt_price(rec.rec_price),
              f"comp median {fmt_price(rec.comp_median)}", delta_color="off")
    r2.metric("Supported band", f"{fmt_price(rec.band_low)} – {fmt_price(rec.band_high)}",
              proj.sentiment.replace("_", " "), delta_color="off")
    r3.metric("Elasticity view (rev-max)", fmt_price(rec.rev_max_tier),
              "agrees with band" if rec.agreement else "outside band — see note",
              delta_color="off")
    st.caption(rec.basis)
    if not rec.agreement:
        st.warning("The elasticity curve's revenue-maximizing tier falls outside the "
                   "comp-supported band. Treat the comp anchor as primary and recheck "
                   "the elasticity input before quoting either number.")
else:
    st.info("Set the comp-set median price in the sidebar (or run Comp Intelligence) "
            "to unlock the recommendation. The frontier below still works from your forecast.")

# ── Scenario triad ───────────────────────────────────────────────────────────
if rec and curve:
    scenarios = pricing.scenario_triad(proj, rec, curve)
    ui.section("Scenarios", "Conservative / Base / Aggressive — all inside the comp-supported band.")
    cols = st.columns(3)
    for col, s in zip(cols, scenarios):
        with col:
            highlight = theme.ACCENT if s.label == "Base" else theme.LINE
            st.markdown(
                f'<div style="border:1px solid {highlight}; border-radius:10px; padding:14px 16px; background:#fff;">'
                f'<div style="color:{theme.MUTED}; font-size:0.75rem; text-transform:uppercase;'
                f' letter-spacing:0.06em; font-weight:650;">{s.label}</div>'
                f'<div style="color:{theme.INK}; font-size:1.5rem; font-weight:650; margin-top:2px;">{fmt_price(s.price)}</div>'
                f'<div style="color:{theme.BODY}; font-size:0.85rem; margin-top:6px;">'
                f'P50 net <b>{fmt_usd(s.net_p50)}</b> · {fmt_units(s.units_p50)} units<br>'
                f'<span style="color:{theme.MUTED};">Range {fmt_usd(s.net_p10)} – {fmt_usd(s.net_p90)}</span></div>'
                f'<div style="color:{theme.MUTED}; font-size:0.8rem; margin-top:8px;">{s.narrative}</div>'
                f"</div>", unsafe_allow_html=True)

# ── Frontier ─────────────────────────────────────────────────────────────────
if curve:
    ui.section("Price–revenue frontier",
               "P10–P90 band, P50 line, breakeven overlay where dev cost is set.")
    rows = pd.DataFrame([{
        "price": r.price, "P10": r.net_p10, "P50": r.net_p50, "P90": r.net_p90,
        "units": r.units_p50,
        "marker": ("Revenue-max" if r.revenue_maximizing else
                   ("Current" if r.is_base_price else "")),
    } for r in curve])

    band = alt.Chart(rows).mark_area(opacity=0.45, color=theme.BAND).encode(
        x=alt.X("price:Q", title="Price (USD)", axis=alt.Axis(format="$.2f")),
        y=alt.Y("P10:Q", title="Year-1 net (USD)", axis=alt.Axis(format="$,.0s")), y2="P90:Q")
    line = alt.Chart(rows).mark_line(color=theme.ACCENT, strokeWidth=2.5, point=True).encode(
        x="price:Q", y="P50:Q",
        tooltip=[alt.Tooltip("price:Q", format="$.2f"),
                 alt.Tooltip("P50:Q", format="$,.0f", title="P50 net"),
                 alt.Tooltip("units:Q", format=",.0f", title="P50 units")])
    layers = [band, line]

    if proj.dev_cost:
        be_df = pd.DataFrame([{"y": proj.dev_cost, "label": f"Breakeven {fmt_usd(proj.dev_cost)}"}])
        layers.append(alt.Chart(be_df).mark_rule(color=theme.BAD, strokeDash=[6, 4]).encode(
            y="y:Q", tooltip=["label:N"]))
    if rec:
        band_df = pd.DataFrame([{"x": rec.band_low, "x2": rec.band_high}])
        layers.insert(0, alt.Chart(band_df).mark_rect(opacity=0.07, color=theme.GOOD).encode(
            x="x:Q", x2="x2:Q"))
    st.altair_chart(alt.layer(*layers).properties(height=340), use_container_width=True)
    if rec:
        st.caption("Green region = comp-supported band. The honest read: anywhere in the band "
                   "is defensible; outside it you are arguing against your own market evidence.")

    # ── Tradeoff table ───────────────────────────────────────────────────
    ui.section("Revenue vs units tradeoff", "What each tier buys you, and what it costs.")
    base_r = next((r for r in curve if r.is_base_price), curve[0])
    tbl = pd.DataFrame([{
        "Price": r.price,
        "P50 units": r.units_p50,
        "Units vs current": (r.units_p50 / base_r.units_p50 - 1) if base_r.units_p50 else 0,
        "P50 net": r.net_p50,
        "Net vs current": (r.net_p50 / base_r.net_p50 - 1) if base_r.net_p50 else 0,
        "Note": ("Revenue-maximizing (elasticity view)" if r.revenue_maximizing else
                 ("Current plan" if r.is_base_price else
                  ("In comp band" if rec and rec.band_low <= r.price <= rec.band_high else ""))),
    } for r in curve])
    st.dataframe(
        tbl, hide_index=True, use_container_width=True,
        column_config={
            "Price": st.column_config.NumberColumn(format="$%.2f"),
            "P50 units": st.column_config.NumberColumn(format="%,d"),
            "Units vs current": st.column_config.NumberColumn(format="percent"),
            "P50 net": st.column_config.NumberColumn(format="$%,.0f"),
            "Net vs current": st.column_config.NumberColumn(format="percent"),
        })

    if proj.dev_cost:
        be_units = compute_breakeven(proj.dev_cost, proj.base_price, proj.tier, proj.sentiment)
        covered = "covered by the P50 forecast" if proj.units_p50 >= be_units \
            else "NOT covered by the P50 forecast"
        st.caption(f"Breakeven at current price: ~{be_units:,.0f} units to recover "
                   f"{fmt_usd(proj.dev_cost)} — {covered}.")

# ── Rationale ────────────────────────────────────────────────────────────────
if rec:
    ui.section("Strategic rationale")
    st.markdown(f"""
- **Anchor on revealed market pricing.** The similarity-weighted comp median
  ({fmt_price(rec.comp_median)}) is what buyers of games like yours demonstrably pay —
  the strongest single pricing signal available pre-launch.
- **Sentiment decides the position in the band.** Expected
  *{proj.sentiment.replace('_', ' ')}* reception maps to
  {fmt_price(rec.band_low)}–{fmt_price(rec.band_high)}; reviews are the multiplier on price
  tolerance, not genre or ambition.
- **Elasticity is a bound, not an anchor.** The curve answers "how wrong could we be"
  across tiers; when it disagrees with the comp view, the comp view leads.
- **Price down is easy, price up is not.** Launching at the top of the band preserves
  the discount ladder; launching below it permanently lowers every future sale price.
""")
