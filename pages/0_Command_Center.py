# pages/0_Command_Center.py
# Revenue Command Center — the executive front door.
# Recommended price, modeled year-1 revenue with range, upside, composite
# confidence, top risks, next-best actions, and the exportable brief.

import altair as alt
import pandas as pd
import streamlit as st

from src import pricing, similarity, theme, ui
from src.brief import executive_brief
from src.format import fmt_price, fmt_signed_usd, fmt_units, fmt_usd
from src.insights import composite_confidence, generate_insights
from src.opportunities import build_pipeline
from src.sidebar import demo_banner, project_sidebar
from src.state import demo_project, load_project, save_project

theme.inject()

# Seed the demo on first visit so the Command Center demonstrates itself.
_existing = load_project()
if not _existing.name and not _existing.has_forecast and not _existing.comps:
    save_project(demo_project())

proj = project_sidebar(show_forecast=True, show_assumptions=True, show_launch=True)

ui.page_header(
    "Revenue Command Center",
    "Decision-ready view of pricing, forecast, risk, and next actions for the active project.",
)
demo_banner(proj)

# Recompute the comp-derived layers every run (cheap, pure functions).
if proj.comps:
    similarity.apply_similarity_weights(proj)
    similarity.flag_outliers(proj)

curve = pricing.project_curve(proj)
rec = pricing.recommend_price(proj, curve)
insights = generate_insights(proj)
pipeline = build_pipeline(proj, insights)
conf = composite_confidence(proj)

# ── Headline KPIs ────────────────────────────────────────────────────────────
if rec is None and not proj.has_forecast:
    ui.empty_state(
        "No project data yet",
        "Build a comp set to anchor pricing, or enter a unit forecast in the sidebar.",
        link_page="pages/3_Comp_Intelligence.py",
        link_label="Start in Comp Intelligence",
    )
    st.stop()

k1, k2, k3, k4 = st.columns(4)

if rec:
    k1.metric("Recommended price", fmt_price(rec.rec_price),
              f"band {fmt_price(rec.band_low)}–{fmt_price(rec.band_high)}",
              delta_color="off",
              help=rec.basis)
else:
    k1.metric("Recommended price", "—", "needs a comp median", delta_color="off")

if proj.has_forecast:
    at_price = rec.rec_price if rec else proj.base_price
    # Elasticity-adjusted nets from the curve so price comparisons are honest.
    nets = pricing.curve_net_at(curve, at_price) or pricing.net_at_price(proj, at_price)
    k2.metric("Year-1 net (P50)", fmt_usd(nets["p50"]),
              f"{fmt_usd(nets['p10'])} – {fmt_usd(nets['p90'])} range", delta_color="off",
              help=f"At {fmt_price(at_price)} · net of 30% platform share, 12% blended VAT, "
                   f"{nets['asp_factor']:.0%} year-1 ASP factor · demand response included")
    cur_nets = pricing.curve_net_at(curve, proj.base_price) or pricing.net_at_price(proj, proj.base_price)
    upside = nets["p50"] - cur_nets["p50"]
    k3.metric("Upside vs current price", fmt_signed_usd(upside) if abs(upside) >= 1 else "$0",
              f"current {fmt_price(proj.base_price)}", delta_color="off")
else:
    k2.metric("Year-1 net (P50)", "—", "needs a unit forecast", delta_color="off")
    k3.metric("Upside vs current price", "—", "", delta_color="off")

k4.metric("Composite confidence", f"{conf['score']}/100",
          f"comps {conf['comp_set']}/40 · forecast {conf['forecast']}/35",
          delta_color="off",
          help="Comp-set quality (40) + forecast band width (35) + data completeness (25).")

if conf["missing"]:
    st.caption("To raise confidence, provide: " + " · ".join(conf["missing"]))

# ── Forecast band across price tiers ─────────────────────────────────────────
if curve:
    ui.section("Year-1 net revenue by price tier",
               "P10–P90 band with the P50 line. Markers: comp band and current price.")
    rows = pd.DataFrame([{
        "price": r.price, "P10": r.net_p10, "P50": r.net_p50, "P90": r.net_p90,
    } for r in curve])

    band = alt.Chart(rows).mark_area(opacity=0.45, color=theme.BAND).encode(
        x=alt.X("price:Q", title="Price (USD)", axis=alt.Axis(format="$.2f")),
        y=alt.Y("P10:Q", title="Year-1 net (USD)", axis=alt.Axis(format="$,.0s")),
        y2="P90:Q",
    )
    p50_line = alt.Chart(rows).mark_line(color=theme.ACCENT, strokeWidth=2.5).encode(
        x="price:Q", y=alt.Y("P50:Q"),
        tooltip=[alt.Tooltip("price:Q", format="$.2f", title="Price"),
                 alt.Tooltip("P50:Q", format="$,.0f", title="P50 net"),
                 alt.Tooltip("P10:Q", format="$,.0f", title="P10"),
                 alt.Tooltip("P90:Q", format="$,.0f", title="P90")],
    )
    layers = [band, p50_line]
    if rec:
        marks = pd.DataFrame([
            {"price": rec.rec_price, "label": "Recommended"},
            {"price": proj.base_price, "label": "Current"},
        ])
        rule = alt.Chart(marks).mark_rule(strokeDash=[5, 4], color=theme.MUTED).encode(
            x="price:Q", tooltip=["label:N", alt.Tooltip("price:Q", format="$.2f")])
        text = alt.Chart(marks).mark_text(dy=-6, fontSize=10, color=theme.MUTED).encode(
            x="price:Q", y=alt.value(8), text="label:N")
        layers += [rule, text]
    st.altair_chart(alt.layer(*layers).properties(height=320), use_container_width=True)

# ── Risks + actions ──────────────────────────────────────────────────────────
col_r, col_a = st.columns(2)

with col_r:
    ui.section("Top risks")
    risks = [i for i in insights if i.severity in ("risk", "watch")]
    if risks:
        for i in risks[:4]:
            ui.insight_card(i.title, i.severity, i.body, action=i.action,
                            impact=i.impact_label, confidence=i.confidence)
    else:
        st.caption("No material risks detected in the current plan.")

with col_a:
    ui.section("Next-best actions")
    if pipeline:
        for o in pipeline[:4]:
            ui.insight_card(
                f"{o.rank}. {o.title}", "opportunity" if o.direction == "capture" else "watch",
                f"Risk-adjusted value {fmt_usd(o.risk_adjusted)} "
                f"({fmt_usd(o.value)} nominal · {o.effort} effort).",
                action=o.action, confidence=o.confidence)
        st.page_link("pages/4_Opportunity_Pipeline.py", label="Open the full pipeline")
    else:
        positives = [i for i in insights if i.severity == "opportunity"]
        if positives:
            for i in positives[:3]:
                ui.insight_card(i.title, i.severity, i.body, action=i.action,
                                impact=i.impact_label, confidence=i.confidence)
        else:
            st.caption("No quantified opportunities yet — add a forecast, comp set, and promo plan.")

# ── Export ───────────────────────────────────────────────────────────────────
ui.section("Executive brief", "Markdown a GM or finance leader can read cold.")
doc = executive_brief(proj, insights, pipeline)
c1, c2 = st.columns([1, 3])
with c1:
    st.download_button("Download brief (.md)", doc.encode("utf-8"),
                       file_name=f"{(proj.name or 'project').replace(' ', '_')}_brief.md",
                       mime="text/markdown", type="primary", use_container_width=True)
    st.download_button("Export project (.json)", proj.to_json().encode("utf-8"),
                       file_name=f"{(proj.name or 'project').replace(' ', '_')}.json",
                       mime="application/json", use_container_width=True)
with c2:
    with st.expander("Preview the brief"):
        st.markdown(doc)
