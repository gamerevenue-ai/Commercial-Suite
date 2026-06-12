# pages/4_Opportunity_Pipeline.py
# Revenue Opportunity Pipeline — every dollar-quantified finding, ranked by
# risk-adjusted value, with confidence / effort / risk and the action to take.

import altair as alt
import pandas as pd
import streamlit as st

from src import similarity, theme, ui
from src.format import fmt_usd
from src.insights import generate_insights
from src.opportunities import build_pipeline, pipeline_totals
from src.sidebar import demo_banner, project_sidebar

theme.inject()
proj = project_sidebar(show_forecast=True, show_assumptions=True, show_launch=True)

ui.page_header("Revenue Opportunity Pipeline",
               "Quantified opportunities ranked by risk-adjusted value. Unquantifiable context stays on the Command Center.")
demo_banner(proj)

if proj.comps:
    similarity.apply_similarity_weights(proj)
    similarity.flag_outliers(proj)

insights = generate_insights(proj)
pipeline = build_pipeline(proj, insights)

if not pipeline:
    ui.empty_state(
        "No quantified opportunities yet",
        "The pipeline only lists findings with a defensible dollar value. Add a unit "
        "forecast, comp median, dev cost, and a promo plan — each unlocks detectors.",
        link_page="pages/0_Command_Center.py",
        link_label="Back to the Command Center")
    st.stop()

totals = pipeline_totals(pipeline)
k1, k2, k3 = st.columns(3)
k1.metric("Opportunities", totals["count"])
k2.metric("Upside to capture", fmt_usd(totals["capture"]), "risk-adjusted", delta_color="off")
k3.metric("Exposure to protect", fmt_usd(totals["protect"]), "risk-adjusted", delta_color="off")

# ── Value vs confidence quadrant ────────────────────────────────────────────
ui.section("Value vs confidence", "Top-right = do first. Size = nominal value.")
conf_num = {"High": 3, "Medium": 2, "Low": 1}
q_df = pd.DataFrame([{
    "Opportunity": f"{o.rank}. {o.title}", "Value": o.value,
    "Confidence": conf_num[o.confidence], "Direction": o.direction.title(),
} for o in pipeline])
quad = alt.Chart(q_df).mark_circle().encode(
    x=alt.X("Confidence:Q", scale=alt.Scale(domain=[0.5, 3.5]),
            axis=alt.Axis(values=[1, 2, 3], labelExpr="['','Low','Medium','High'][datum.value]"),
            title="Confidence"),
    y=alt.Y("Value:Q", axis=alt.Axis(format="$,.0s"), title="Nominal value (USD)"),
    size=alt.Size("Value:Q", legend=None, scale=alt.Scale(range=[150, 1200])),
    color=alt.Color("Direction:N", scale=alt.Scale(domain=["Capture", "Protect"],
                                                   range=[theme.GOOD, theme.BAD])),
    tooltip=["Opportunity:N", alt.Tooltip("Value:Q", format="$,.0f"), "Direction:N"],
).properties(height=300)
st.altair_chart(quad, use_container_width=True)

# ── Ranked table ────────────────────────────────────────────────────────────
ui.section("Ranked pipeline")
for o in pipeline:
    direction_chip = ui.chip("capture upside" if o.direction == "capture" else "protect revenue",
                             "opportunity" if o.direction == "capture" else "risk")
    with st.expander(f"#{o.rank} — {o.title}  ·  {fmt_usd(o.risk_adjusted)} risk-adjusted"):
        st.markdown(direction_chip, unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Nominal value", fmt_usd(o.value))
        c2.metric("Confidence", o.confidence)
        c3.metric("Effort", o.effort)
        c4.metric("Category", o.category)
        st.markdown(f"**Recommended action** — {o.action}")
        st.markdown(f"**Risk of acting** — {o.risk}")
        if o.evidence:
            st.markdown("**Evidence**")
            for e in o.evidence:
                st.markdown(f"- {e}")

st.caption("Risk-adjusted value = nominal value × confidence factor "
           "(High 0.85 · Medium 0.55 · Low 0.30). Ranking favors sure things over long shots.")
