# src/opportunities.py
# Revenue Opportunity Pipeline — turns insights into a ranked action list.
#
# Each opportunity carries: estimated value, confidence, effort, risk, and the
# recommended action. Ranking is risk-adjusted value (value × confidence
# factor), so a $40K sure thing outranks a $90K long shot.

from __future__ import annotations

from dataclasses import dataclass

from src.insights import Insight, generate_insights
from src.state import GameProject

_CONF_FACTOR = {"High": 0.85, "Medium": 0.55, "Low": 0.30}

# Effort by insight family — proxy for "how hard is this to action".
_EFFORT = {
    "price_below_band": "Low",
    "price_above_band": "Low",
    "no_tentpoles": "Low",
    "discount_exposure": "Low",
    "cannibalization": "Low",
    "negative_event": "Low",
    "breakeven_above_p50": "High",
    "breakeven_above_p10": "Medium",
    "comp_quality": "Medium",
    "elasticity_disagrees": "Low",
}


@dataclass
class Opportunity:
    rank: int
    title: str
    category: str
    value: float                # absolute $ at stake (upside or avoided loss)
    direction: str              # "capture" (upside) | "protect" (avoid loss)
    confidence: str
    effort: str
    risk: str                   # what could go wrong if actioned
    action: str
    evidence: list[str]
    risk_adjusted: float


def _effort_for(insight: Insight) -> str:
    for prefix, effort in _EFFORT.items():
        if insight.id.startswith(prefix):
            return effort
    return "Medium"


def _risk_for(insight: Insight) -> str:
    if insight.severity == "opportunity":
        return "Overreach if the comp set is biased optimistic — validate before committing."
    if insight.severity == "risk":
        return "Acting late costs more than acting early; the exposure compounds."
    return "Low — informational adjustment."


def build_pipeline(project: GameProject,
                   insights: list[Insight] | None = None) -> list[Opportunity]:
    """Ranked opportunities from dollar-quantified insights.

    Insights without a defensible dollar impact stay on the Command Center as
    context; only quantified items enter the pipeline (credibility rule:
    no invented numbers).
    """
    insights = insights if insights is not None else generate_insights(project)
    rows: list[Opportunity] = []

    for ins in insights:
        if ins.dollar_impact is None or abs(ins.dollar_impact) < 1:
            continue
        value = abs(ins.dollar_impact)
        direction = "capture" if ins.dollar_impact > 0 and ins.severity == "opportunity" else "protect"
        conf = ins.confidence if ins.confidence in _CONF_FACTOR else "Medium"
        rows.append(Opportunity(
            rank=0,
            title=ins.title,
            category=ins.category,
            value=value,
            direction=direction,
            confidence=conf,
            effort=_effort_for(ins),
            risk=_risk_for(ins),
            action=ins.action,
            evidence=list(ins.evidence),
            risk_adjusted=value * _CONF_FACTOR[conf],
        ))

    rows.sort(key=lambda o: -o.risk_adjusted)
    for i, o in enumerate(rows, start=1):
        o.rank = i
    return rows


def pipeline_totals(rows: list[Opportunity]) -> dict:
    capture = sum(o.risk_adjusted for o in rows if o.direction == "capture")
    protect = sum(o.risk_adjusted for o in rows if o.direction == "protect")
    return {"capture": capture, "protect": protect, "total": capture + protect,
            "count": len(rows)}
