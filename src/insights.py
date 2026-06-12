# src/insights.py
# Strategic Insight Engine — quantified business findings, not generic AI text.
#
# Every insight is a typed object with severity, a dollar impact where one can
# be defended, explicit evidence lines, and a recommended action. Detectors run
# over the SAME engine outputs the pages display (pricing.py, revenue_optimizer,
# similarity), so the insight layer can never disagree with the charts.

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from src import pricing, similarity
from src.format import fmt_pct, fmt_price, fmt_signed_usd, fmt_usd
from src.revenue_optimizer import (
    DiscountEvent,
    compute_breakeven,
    compute_sale_event_impacts,
)
from src.state import GameProject

SEVERITIES = ("risk", "opportunity", "watch", "info")


@dataclass
class Insight:
    id: str
    category: str          # Pricing | Promotions | Forecast | Comp Set
    severity: str          # risk | opportunity | watch | info
    title: str
    body: str
    dollar_impact: float | None = None   # positive = upside, negative = exposure
    confidence: str = "Medium"           # High | Medium | Low
    evidence: list[str] = field(default_factory=list)
    action: str = ""

    @property
    def impact_label(self) -> str:
        return fmt_signed_usd(self.dollar_impact) if self.dollar_impact is not None else ""


# ── Composite confidence ─────────────────────────────────────────────────────

def composite_confidence(project: GameProject) -> dict:
    """One 0–100 trust number with sub-scores. Drives the Command Center badge.

    Components:
      comp set     (0-40) — scaled from similarity.comp_set_confidence
      forecast     (0-35) — P10:P90 band width (tighter = more trustworthy)
      completeness (0-25) — comp median, launch date, dev cost, comps present
    """
    cs = similarity.comp_set_confidence(project)
    comp_component = round(cs["score"] * 0.40)

    if project.has_forecast and project.units_p10 > 0:
        ratio = project.units_p90 / max(1, project.units_p10)
        if ratio <= 4:
            fc = 35
        elif ratio <= 6.5:
            fc = 26
        elif ratio <= 10:
            fc = 18
        else:
            fc = 10
    else:
        fc = 0

    completeness = 0
    completeness += 8 if project.comp_median_price else 0
    completeness += 6 if project.launch else 0
    completeness += 5 if project.dev_cost else 0
    completeness += 6 if project.comps else 0

    score = max(0, min(100, comp_component + fc + completeness))
    missing = []
    if not project.comps:
        missing.append("an analyzed comp set")
    if not project.has_forecast:
        missing.append("a unit forecast")
    if not project.launch:
        missing.append("a launch date")
    if not project.dev_cost:
        missing.append("dev cost (enables breakeven analysis)")
    return {"score": score, "comp_set": comp_component, "forecast": fc,
            "completeness": completeness, "missing": missing,
            "comp_notes": cs["notes"]}


def _level(score: int) -> str:
    return "High" if score >= 70 else ("Medium" if score >= 45 else "Low")


# ── Detector helpers ─────────────────────────────────────────────────────────

def _events_to_engine(project: GameProject) -> list[DiscountEvent]:
    out = []
    for e in project.events:
        try:
            out.append(DiscountEvent(
                name=e.name, start_date=e.start_date, end_date=e.end_date,
                discount_pct=e.discount_pct, event_type=e.event_type,
            ))
        except ValueError:
            continue
    return out


# ── The engine ───────────────────────────────────────────────────────────────

def generate_insights(project: GameProject) -> list[Insight]:
    """Run all detectors. Ordered by severity then |dollar impact|."""
    out: list[Insight] = []
    conf = composite_confidence(project)
    conf_label = _level(conf["score"])

    curve = pricing.project_curve(project)
    rec = pricing.recommend_price(project, curve)

    # ── 1. Pricing: positioning vs the comp band ─────────────────────────
    if rec:
        cur, lo, hi = project.base_price, rec.band_low, rec.band_high
        # Elasticity-adjusted (curve) nets so price-move impacts are honest.
        _cur = pricing.curve_net_at(curve, cur)
        _rec = pricing.curve_net_at(curve, rec.rec_price)
        cur_net = _cur["p50"] if _cur else None
        rec_net = _rec["p50"] if _rec else None

        if cur > hi + 0.01:
            out.append(Insight(
                id="price_above_band", category="Pricing", severity="risk",
                title=f"Price {fmt_price(cur)} sits above the comp-supported band",
                body=(f"The comp set supports {fmt_price(lo)}–{fmt_price(hi)} for a "
                      f"{project.sentiment.replace('_', ' ')} title. Pricing above the band "
                      "without top-of-set reception suppresses conversion and invites "
                      "harsher review framing ('not worth it at this price')."),
                dollar_impact=(rec_net - cur_net) if (cur_net and rec_net and rec_net > cur_net) else None,
                confidence=conf_label,
                evidence=[f"Comp median {fmt_price(rec.comp_median)} (similarity-weighted)",
                          f"Sentiment band: {rec.basis.split('.')[0]}"],
                action=f"Re-anchor at {fmt_price(rec.rec_price)} or build the case for premium positioning before launch.",
            ))
        elif cur < lo - 0.01:
            upside = (rec_net - cur_net) if (cur_net is not None and rec_net is not None) else None
            out.append(Insight(
                id="price_below_band", category="Pricing", severity="opportunity",
                title=f"Price {fmt_price(cur)} leaves headroom below the comp band",
                body=(f"Comps support {fmt_price(lo)}–{fmt_price(hi)}. Launching below the band "
                      "buys conversion you may not need and resets the discount ladder lower "
                      "for the whole lifecycle."),
                dollar_impact=upside if (upside or 0) > 0 else None,
                confidence=conf_label,
                evidence=[f"Comp median {fmt_price(rec.comp_median)}",
                          f"P50 net at {fmt_price(rec.rec_price)}: {fmt_usd(rec_net)} vs {fmt_usd(cur_net)} at current"],
                action=f"Test {fmt_price(rec.rec_price)} as the base plan; keep the lower price as a launch-discount optic instead.",
            ))
        else:
            out.append(Insight(
                id="price_in_band", category="Pricing", severity="info",
                title=f"Price {fmt_price(cur)} is inside the comp-supported band",
                body=f"Current price sits within {fmt_price(lo)}–{fmt_price(hi)} — consistent with the market evidence.",
                confidence=conf_label,
                evidence=[f"Comp median {fmt_price(rec.comp_median)}"],
                action="Hold. Revisit only if the comp set or expected sentiment changes.",
            ))

        if not rec.agreement and project.has_forecast:
            out.append(Insight(
                id="elasticity_disagrees", category="Pricing", severity="watch",
                title="Elasticity curve disagrees with the comp anchor",
                body=(f"The elasticity model's revenue-maximizing tier is {fmt_price(rec.rev_max_tier)}, "
                      f"outside the comp band {fmt_price(rec.band_low)}–{fmt_price(rec.band_high)}. "
                      "When the two views diverge, trust the comp anchor and treat elasticity "
                      "as a sensitivity bound — but recheck the elasticity input."),
                confidence="Medium",
                evidence=[f"Rev-max tier {fmt_price(rec.rev_max_tier)} vs band {fmt_price(rec.band_low)}–{fmt_price(rec.band_high)}"],
                action="Validate the elasticity slider against genre default before presenting either number.",
            ))

    # ── 2. Forecast: breakeven risk ──────────────────────────────────────
    if project.dev_cost and project.has_forecast:
        be_units = compute_breakeven(project.dev_cost, project.base_price,
                                     project.tier, project.sentiment)
        nets = pricing.net_at_price(project, project.base_price)
        if project.units_p50 < be_units:
            out.append(Insight(
                id="breakeven_above_p50", category="Forecast", severity="risk",
                title="Breakeven sits above the P50 forecast",
                body=(f"Recovering {fmt_usd(project.dev_cost)} needs ~{be_units:,.0f} units at "
                      f"{fmt_price(project.base_price)}; the expected case is {project.units_p50:,} units. "
                      "The base plan does not pay back without outperformance."),
                dollar_impact=nets["p50"] - project.dev_cost,
                confidence=conf_label,
                evidence=[f"P50 net {fmt_usd(nets['p50'])} vs dev cost {fmt_usd(project.dev_cost)}",
                          f"P90 net {fmt_usd(nets['p90'])} (upside case does cover)" if nets["p90"] > project.dev_cost
                          else f"P90 net {fmt_usd(nets['p90'])} — even the upside case falls short"],
                action="Reduce scope/cost, raise the price case, or plan post-launch content to extend the revenue tail.",
            ))
        elif project.units_p10 < be_units:
            out.append(Insight(
                id="breakeven_above_p10", category="Forecast", severity="watch",
                title="Breakeven clears P50 but not the pessimistic case",
                body=(f"Breakeven (~{be_units:,.0f} units) is covered by the expected case but NOT "
                      f"at P10 ({project.units_p10:,} units). Roughly the bottom quartile of "
                      "outcomes loses money."),
                dollar_impact=nets["p10"] - project.dev_cost,
                confidence=conf_label,
                evidence=[f"P10 net {fmt_usd(nets['p10'])} vs dev cost {fmt_usd(project.dev_cost)}"],
                action="Stress-test the marketing plan against the P10 case; pre-commit a contingency discount plan.",
            ))

    # ── 3. Promotions: exposure, cannibalization, gaps ───────────────────
    events = _events_to_engine(project)
    if events and project.has_forecast:
        impacts = compute_sale_event_impacts(
            events=events, launch_price=project.base_price,
            quality_tier=project.tier, sentiment=project.sentiment,
            units_p50=float(project.units_p50),
        )
        total_incr = sum(i.incremental_net for i in impacts)
        sale_days = sum(i.duration_days for i in impacts)
        exposure = sale_days / 365.0

        if exposure > 0.25:
            out.append(Insight(
                id="discount_exposure", category="Promotions", severity="risk",
                title=f"Discount exposure is {fmt_pct(exposure)} of year 1",
                body=(f"{sale_days} of 365 days are on sale. Above ~25%, discount availability "
                      "stops being an event and starts being the price — training buyers "
                      "to never pay full price."),
                confidence="High",
                evidence=[f"{len(events)} planned events totalling {sale_days} sale days"],
                action="Cut the weakest event (lowest incremental net below) or shorten custom sales to 7 days.",
            ))
        elif exposure > 0:
            out.append(Insight(
                id="discount_exposure_ok", category="Promotions", severity="info",
                title=f"Discount exposure {fmt_pct(exposure)} of year 1 — within healthy range",
                body=f"{sale_days} sale days across {len(events)} events. Sub-25% keeps sales feeling like events.",
                confidence="High",
                action="Hold this cadence.",
            ))

        # Cannibalization: events closer than 30 days (Steam cooldown + pull-forward).
        evs = sorted(events, key=lambda e: e.start_date)
        for a, b in zip(evs, evs[1:]):
            gap = (b.start_date - a.end_date).days
            if gap < 30:
                b_imp = next((i for i in impacts if i.event_name == b.name), None)
                haircut = (b_imp.incremental_net * 0.35) if b_imp else None
                out.append(Insight(
                    id=f"cannibalization_{b.name[:18]}", category="Promotions", severity="risk",
                    title=f"'{b.name}' starts {gap} days after '{a.name}' ends",
                    body=("Steam's discount cooldown requires 30 days between sales, and "
                          "back-to-back beats pull demand forward — the second event "
                          "converts buyers who would have paid more later. Modeled haircut: "
                          "~35% of the second event's incremental net."),
                    dollar_impact=-haircut if haircut else None,
                    confidence="Medium",
                    evidence=[f"Gap {gap} days (< 30-day cooldown)"],
                    action=f"Move '{b.name}' to at least 30 days after '{a.name}', or drop the weaker event.",
                ))

        # Negative-value events.
        for imp in impacts:
            if imp.incremental_net < 0:
                out.append(Insight(
                    id=f"negative_event_{imp.event_name[:18]}", category="Promotions", severity="watch",
                    title=f"'{imp.event_name}' models below its full-price counterfactual",
                    body=(f"At {imp.discount_pct:.0f}% off with a {imp.uplift_factor:.1f}x uplift, this event "
                          f"returns {fmt_usd(imp.sale_net)} vs {fmt_usd(imp.baseline_net)} at full price."),
                    dollar_impact=imp.incremental_net,
                    confidence="Medium",
                    evidence=[f"Event type '{imp.event_type}' has weak uplift at shallow depths"],
                    action="Deepen the discount to clear the uplift threshold, or skip the event.",
                ))

    # Calendar gap: launch date set but no/few tentpoles captured.
    if project.launch and project.has_forecast:
        tentpole_names = {e.name for e in project.events if e.event_type == "tentpole"}
        if len(tentpole_names) == 0:
            # Quantify with a representative tentpole: 7 days at 20% off.
            probe = DiscountEvent(name="Seasonal sale (modeled)",
                                  start_date=date(2099, 1, 1), end_date=date(2099, 1, 8),
                                  discount_pct=20, event_type="tentpole")
            probe_impact = compute_sale_event_impacts(
                [probe], project.base_price, project.tier, project.sentiment,
                float(project.units_p50))[0]
            out.append(Insight(
                id="no_tentpoles", category="Promotions", severity="opportunity",
                title="No Steam seasonal sales in the plan",
                body=("Seasonal tentpoles carry 3–11x daily unit uplift — the cheapest "
                      "incremental revenue available. One 7-day seasonal at 20% models "
                      f"{fmt_signed_usd(probe_impact.incremental_net)} incremental net."),
                dollar_impact=probe_impact.incremental_net,
                confidence="Medium",
                evidence=[f"Uplift {probe_impact.uplift_factor:.1f}x vs baseline daily rate"],
                action="Add the first eligible seasonal sale (30+ days post-launch) in the Promotion Workbench.",
            ))

    # ── 4. Comp set quality ──────────────────────────────────────────────
    cs = similarity.comp_set_confidence(project)
    if project.comps and cs["score"] < 45:
        out.append(Insight(
            id="comp_quality", category="Comp Set", severity="watch",
            title=f"Comp-set confidence is low ({cs['score']}/100)",
            body=("Every downstream number — price band, forecast, revenue — inherits "
                  "this comp set's quality. " + " ".join(cs["notes"])),
            confidence="High",
            evidence=[f"Size {cs['size']}/30 · Similarity {cs['similarity']}/40 · Dispersion {cs['dispersion']}/30"],
            action="Add 2-3 closer comps (same genre + tier, < 3 years old) in Comp Intelligence.",
        ))
    outliers = [c for c in project.comps if c.is_outlier]
    for c in outliers[:2]:
        out.append(Insight(
            id=f"outlier_{c.appid}", category="Comp Set", severity="watch",
            title=f"'{c.title}' is a statistical outlier in the comp set",
            body=f"{c.outlier_reason}. It is excluded from weighted percentiles but still shown.",
            confidence="High",
            action="Confirm whether a structural factor (Game Pass, viral moment, bundle) explains it; if so, leave excluded.",
        ))

    # ── Order: risks first, then by |impact| ─────────────────────────────
    sev_rank = {"risk": 0, "opportunity": 1, "watch": 2, "info": 3}
    out.sort(key=lambda i: (sev_rank.get(i.severity, 9), -(abs(i.dollar_impact or 0))))
    return out
