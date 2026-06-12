# src/brief.py
# Executive brief generator — markdown a GM / finance leader can read cold.

from __future__ import annotations

from datetime import date

from src import pricing
from src.format import fmt_price, fmt_signed_usd, fmt_units, fmt_usd
from src.insights import Insight, composite_confidence
from src.opportunities import Opportunity
from src.state import GameProject


def executive_brief(project: GameProject, insights: list[Insight],
                    pipeline: list[Opportunity]) -> str:
    curve = pricing.project_curve(project)
    rec = pricing.recommend_price(project, curve)
    conf = composite_confidence(project)
    at_price = rec.rec_price if rec else project.base_price
    nets = (pricing.curve_net_at(curve, at_price) or pricing.net_at_price(project, at_price)) \
        if project.has_forecast else None

    lines = [
        f"# Revenue Strategy Brief — {project.name or 'Untitled project'}",
        f"*Prepared {date.today().isoformat()} · GameRevenue Enterprise · "
        f"Composite confidence {conf['score']}/100*",
        "",
        "## Recommendation",
    ]
    if rec:
        lines += [
            f"Launch at **{fmt_price(rec.rec_price)}** "
            f"(comp-supported band {fmt_price(rec.band_low)}–{fmt_price(rec.band_high)}, "
            f"anchored on a similarity-weighted comp median of {fmt_price(rec.comp_median)}).",
            "",
            rec.basis,
        ]
    else:
        lines += ["No comp median available yet — build a comp set to anchor the price recommendation."]

    if nets and project.has_forecast:
        lines += [
            "",
            "## Modeled year-1 outcome (at recommended price)",
            f"- Expected (P50): **{fmt_usd(nets['p50'])}** net · "
            f"{fmt_units(nets.get('units', project.units_p50))} units",
            f"- Range: {fmt_usd(nets['p10'])} (P10) to {fmt_usd(nets['p90'])} (P90)",
            f"- Net = gross × 70% platform share × 88% blended VAT × {nets['asp_factor']:.0%} year-1 ASP factor",
        ]
        if project.dev_cost:
            covered = "covered at P50" if nets["p50"] >= project.dev_cost else "NOT covered at P50"
            lines.append(f"- Dev cost {fmt_usd(project.dev_cost)}: {covered}")

    risks = [i for i in insights if i.severity == "risk"]
    if risks:
        lines += ["", "## Top risks"]
        for i in risks[:3]:
            impact = f" ({i.impact_label} at stake)" if i.dollar_impact is not None else ""
            lines.append(f"- **{i.title}**{impact} — {i.action}")

    if pipeline:
        lines += ["", "## Next-best actions (risk-adjusted value)"]
        for o in pipeline[:5]:
            lines.append(
                f"{o.rank}. **{o.title}** — {fmt_usd(o.risk_adjusted)} risk-adjusted "
                f"({fmt_usd(o.value)} nominal, {o.confidence} confidence, {o.effort} effort). {o.action}"
            )

    if conf["missing"]:
        lines += ["", "## To raise confidence",
                  *[f"- Provide {m}" for m in conf["missing"]]]

    lines += [
        "", "---",
        "*Heuristic planning model calibrated on public Steam benchmarks. Ranges and "
        "confidence labels are part of the output — figures are directional, not guarantees.*",
    ]
    return "\n".join(lines)
