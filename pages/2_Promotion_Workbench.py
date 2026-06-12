# pages/2_Promotion_Workbench.py
# Promotion Strategy Workbench — lifecycle discount planning with incremental
# revenue vs the full-price counterfactual, exposure control, cooldown and
# cannibalization checks, and generated Do / Avoid / Monitor guidance.
# Replaces pages/2_Discount_Planner.py (same uplift engine, rebuilt product).

from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from src import theme, ui
from src.format import fmt_pct, fmt_signed_usd, fmt_usd
from src.insights import generate_insights
from src.revenue_optimizer import (
    DiscountEvent,
    compute_sale_event_impacts,
    get_upcoming_sales,
    load_steam_calendar,
)
from src.sidebar import demo_banner, project_sidebar
from src.state import SaleEvent, save_project

theme.inject()
proj = project_sidebar(show_forecast=True, show_assumptions=False, show_launch=True)

ui.page_header("Promotion Strategy Workbench",
               "Plan year-1 discount beats; every event is judged against its full-price counterfactual.")
demo_banner(proj)

if not proj.has_forecast:
    ui.empty_state("A unit forecast unlocks promotion modeling",
                   "Enter P50 units in the sidebar, or derive them from a comp set first.",
                   link_page="pages/3_Comp_Intelligence.py",
                   link_label="Build a comp set")
    st.stop()
if not proj.launch:
    st.warning("Set a launch date in the sidebar to align the Steam calendar.")
    st.stop()

launch = proj.launch
TYPE_LABEL = {"tentpole": "Seasonal", "themed": "Themed fest", "custom": "Custom"}

# ── Platform calendar ───────────────────────────────────────────────────────
ui.section("Steam calendar", "Eligible events in the 12 months after launch "
                             "(30-day new-release discount lock respected).")
try:
    calendar = load_steam_calendar()
    upcoming = get_upcoming_sales(launch, calendar, months_ahead=12)
except Exception as e:
    upcoming = []
    st.warning(f"Could not load the Steam calendar config: {e}")

# Genre-eligibility for themed fests.
def _genre_ok(ev: dict) -> bool:
    elig = ev.get("eligible_genres") or []
    if not elig:
        return True
    return any(g in elig for g in proj.genres)

upcoming = [ev for ev in upcoming if _genre_ok(ev)]

selected_names = {e.name for e in proj.events}
new_events: list[SaleEvent] = [e for e in proj.events if e.event_type == "custom"]

if upcoming:
    for ev in upcoming:
        c_chk, c_when, c_depth = st.columns([2.4, 1.6, 1.4])
        default_on = ev["name"] in selected_names
        existing = next((e for e in proj.events if e.name == ev["name"]), None)
        with c_chk:
            on = st.checkbox(f"**{ev['name']}**", value=default_on, key=f"ev_{ev['name']}")
            st.caption(f"{TYPE_LABEL.get(ev['type'], ev['type'])}"
                       + (f" · {ev['notes']}" if ev.get("notes") else ""))
        with c_when:
            st.caption(f"{ev['start_date']:%b %d} – {ev['end_date']:%b %d, %Y}"
                       f" · {(ev['end_date'] - ev['start_date']).days} days")
        with c_depth:
            lo, hi = ev.get("discount_range", [20, 50])
            depth = st.slider("Depth %", min_value=10, max_value=75,
                              value=int(existing.discount_pct) if existing else int(lo),
                              step=5, key=f"depth_{ev['name']}",
                              label_visibility="collapsed", disabled=not on)
        if on:
            new_events.append(SaleEvent(
                name=ev["name"], start=ev["start_date"].isoformat(),
                end=ev["end_date"].isoformat(), discount_pct=float(depth),
                event_type=ev["type"]))
else:
    st.caption("No eligible platform events found in the window — check the launch date.")

# ── Custom sales ────────────────────────────────────────────────────────────
ui.section("Custom sales", "Publisher-run beats. Steam allows one every 30 days outside major sales.")
custom_existing = [e for e in new_events if e.event_type == "custom"]
with st.form("add_custom_sale", clear_on_submit=True):
    c1, c2, c3, c4 = st.columns([2, 1.4, 1.4, 1])
    cname = c1.text_input("Name", placeholder="e.g. Anniversary Sale")
    cstart = c2.date_input("Start", value=launch + timedelta(days=90))
    cdays = c3.number_input("Days", min_value=2, max_value=14, value=7)
    cdepth = c4.number_input("Depth %", min_value=10, max_value=75, value=20, step=5)
    if st.form_submit_button("Add custom sale"):
        if cstart < launch + timedelta(days=30):
            st.error("Steam blocks discounts in the first 30 days after launch.")
        elif not cname.strip():
            st.error("Name the sale — it shows on the calendar and in the brief.")
        else:
            new_events.append(SaleEvent(
                name=cname.strip(), start=cstart.isoformat(),
                end=(cstart + timedelta(days=int(cdays))).isoformat(),
                discount_pct=float(cdepth), event_type="custom"))

if custom_existing:
    remove = st.multiselect("Remove custom sales", [e.name for e in custom_existing])
    if remove:
        new_events = [e for e in new_events if not (e.event_type == "custom" and e.name in remove)]

# Persist the plan.
proj.events = sorted(new_events, key=lambda e: e.start)
save_project(proj)

if not proj.events:
    st.info("Select platform events or add a custom sale to model the plan.")
    st.stop()

# ── Impact model ────────────────────────────────────────────────────────────
engine_events = [DiscountEvent(name=e.name, start_date=e.start_date, end_date=e.end_date,
                               discount_pct=e.discount_pct, event_type=e.event_type)
                 for e in proj.events]
impacts = compute_sale_event_impacts(
    events=engine_events, launch_price=proj.base_price, quality_tier=proj.tier,
    sentiment=proj.sentiment, units_p50=float(proj.units_p50))

total_incr = sum(i.incremental_net for i in impacts)
sale_days = sum(i.duration_days for i in impacts)
exposure = sale_days / 365

k1, k2, k3, k4 = st.columns(4)
k1.metric("Planned events", len(impacts))
k2.metric("Incremental net (year 1)", fmt_signed_usd(total_incr),
          "vs full-price counterfactual", delta_color="off")
k3.metric("Sale days", f"{sale_days}", f"{fmt_pct(exposure)} of year 1", delta_color="off")
k4.metric("Deepest discount", f"{max(i.discount_pct for i in impacts):.0f}%",
          "ladder anchor", delta_color="off")

# ── Calendar Gantt ──────────────────────────────────────────────────────────
ui.section("Year-1 calendar")
g_rows = []
for e in proj.events:
    g_rows.append({"Event": f"{e.name} ({e.discount_pct:.0f}%)", "Type": TYPE_LABEL[e.event_type],
                   "start": e.start_date.isoformat(), "end": e.end_date.isoformat()})
g_df = pd.DataFrame(g_rows)
gantt = alt.Chart(g_df).mark_bar(cornerRadius=4, height=18).encode(
    x=alt.X("start:T", title=None),
    x2="end:T",
    y=alt.Y("Event:N", sort=None, title=None),
    color=alt.Color("Type:N", scale=alt.Scale(
        domain=["Seasonal", "Themed fest", "Custom"],
        range=[theme.ACCENT, "#0e7490", theme.MUTED])),
    tooltip=["Event:N", "Type:N", alt.Tooltip("start:T"), alt.Tooltip("end:T")],
).properties(height=max(120, 34 * len(g_df)))
launch_rule = alt.Chart(pd.DataFrame([{"d": launch.isoformat(), "label": "Launch"}])) \
    .mark_rule(color=theme.BAD, strokeDash=[5, 4]).encode(x="d:T", tooltip=["label:N"])
st.altair_chart(gantt + launch_rule, use_container_width=True)

# Cooldown conflicts inline.
evs = sorted(proj.events, key=lambda e: e.start_date)
conflicts = []
for a, b in zip(evs, evs[1:]):
    gap = (b.start_date - a.end_date).days
    if gap < 30:
        conflicts.append(f"**{b.name}** starts {gap} days after **{a.name}** ends "
                         f"(Steam cooldown requires 30).")
for c in conflicts:
    st.error(c)

# ── Per-event economics ─────────────────────────────────────────────────────
ui.section("Per-event economics", "Incremental net vs leaving those days at full price.")
imp_df = pd.DataFrame([{
    "Event": i.event_name, "Type": TYPE_LABEL.get(i.event_type, i.event_type),
    "Days": i.duration_days, "Depth": i.discount_pct / 100,
    "Uplift": f"{i.uplift_factor:.1f}x",
    "Sale net": i.sale_net, "Full-price net": i.baseline_net,
    "Incremental net": i.incremental_net,
} for i in impacts])
st.dataframe(imp_df, hide_index=True, use_container_width=True,
             column_config={
                 "Depth": st.column_config.NumberColumn(format="percent"),
                 "Sale net": st.column_config.NumberColumn(format="$%,.0f"),
                 "Full-price net": st.column_config.NumberColumn(format="$%,.0f"),
                 "Incremental net": st.column_config.NumberColumn(format="$%,.0f"),
             })

bar_df = imp_df[["Event", "Incremental net"]].copy()
bars = alt.Chart(bar_df).mark_bar(cornerRadius=3).encode(
    x=alt.X("Incremental net:Q", axis=alt.Axis(format="$,.0s"), title="Incremental net (USD)"),
    y=alt.Y("Event:N", sort="-x", title=None),
    color=alt.condition(alt.datum["Incremental net"] > 0,
                        alt.value(theme.GOOD), alt.value(theme.BAD)),
    tooltip=["Event:N", alt.Tooltip("Incremental net:Q", format="$,.0f")],
).properties(height=max(120, 34 * len(bar_df)))
st.altair_chart(bars, use_container_width=True)

# ── Do / Avoid / Monitor ────────────────────────────────────────────────────
ui.section("Guidance", "Generated from the insight engine over this exact plan.")
plan_insights = [i for i in generate_insights(proj) if i.category == "Promotions"]
col_do, col_avoid, col_mon = st.columns(3)
do_items = [i for i in plan_insights if i.severity == "opportunity"]
avoid_items = [i for i in plan_insights if i.severity == "risk"]
mon_items = [i for i in plan_insights if i.severity in ("watch", "info")]

with col_do:
    st.markdown(f"**Do** {ui.chip('opportunity', 'opportunity')}", unsafe_allow_html=True)
    for i in do_items or []:
        st.markdown(f"- {i.action}")
    if not do_items:
        st.caption("Plan captures the available upside.")
with col_avoid:
    st.markdown(f"**Avoid** {ui.chip('risk', 'risk')}", unsafe_allow_html=True)
    for i in avoid_items or []:
        st.markdown(f"- {i.action}")
    if not avoid_items:
        st.caption("No conflicts or over-exposure detected.")
with col_mon:
    st.markdown(f"**Monitor** {ui.chip('watch', 'watch')}", unsafe_allow_html=True)
    for i in mon_items or []:
        st.markdown(f"- {i.title}")
    if not mon_items:
        st.caption("Nothing on watch.")

st.caption("Uplift model: seasonal sales 2–18x daily unit velocity by depth, themed fests "
           "1.3–10x, custom sales 1.1–5.5x — interpolated between calibrated anchors. "
           "Incremental net already accounts for the price cut.")
