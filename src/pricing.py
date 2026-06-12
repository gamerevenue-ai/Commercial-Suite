# src/pricing.py
# Comp-anchored price recommendation + scenario triad.
#
# Doctrine (carried over from the Revenue Optimizer page, now shared):
# the comp set's revealed pricing IS the demand curve for the genre/tier.
# Sentiment decides where in the band you land; elasticity is a sensitivity
# tool, never the anchor. Centralizing here lets the Command Center, the
# Pricing Workbench, and the insight engine agree on one recommendation.

from __future__ import annotations

from dataclasses import dataclass

from src.revenue_optimizer import (
    STEAM_PRICE_TIERS,
    STEAM_SHARE,
    VAT_FACTOR,
    build_price_curve,
    get_asp_factor,
    get_genre_elasticity,
    PriceTierResult,
)
from src.state import GameProject

# Sentiment-keyed bands as multiples of the comp-set median price.
COMP_PRICE_BAND: dict[str, tuple[float, float]] = {
    "very_positive":   (1.00, 1.20),
    "mostly_positive": (0.80, 1.00),
    "mixed":           (0.60, 0.80),
}

SENTIMENT_PRICE_NOTE: dict[str, str] = {
    "very_positive": ("Strong expected reception supports pricing at or above the comp "
                      "median — you are competitive with the top of this set."),
    "mostly_positive": ("Solid reception supports the comp median, with room to undercut "
                        "by up to 20% to build playerbase faster."),
    "mixed": ("Mixed reception requires a visible price concession vs. better-reviewed "
              "comps — buyers need a reason to take the chance."),
}


def snap_to_tier(price: float) -> float:
    return min(STEAM_PRICE_TIERS, key=lambda p: abs(p - price))


@dataclass
class PriceRecommendation:
    rec_price: float            # the single recommended tier
    band_low: float             # bottom of the comp-anchored band (tier-snapped)
    band_high: float            # top of the band (tier-snapped)
    comp_median: float          # anchor used
    sentiment: str
    basis: str                  # human-readable rationale
    vs_current: float           # rec_price - project.base_price
    rev_max_tier: float         # elasticity-curve revenue-maximizing tier (sensitivity)
    agreement: bool             # does the elasticity view agree with the comp view?


def recommend_price(project: GameProject, curve: list[PriceTierResult] | None = None
                    ) -> PriceRecommendation | None:
    """Comp-anchored recommendation. Returns None without a comp median."""
    median = project.comp_median_price
    if not median:
        return None
    median = snap_to_tier(median)

    lo_f, hi_f = COMP_PRICE_BAND.get(project.sentiment, COMP_PRICE_BAND["mostly_positive"])
    band_low = snap_to_tier(median * lo_f)
    band_high = snap_to_tier(median * hi_f)

    # Primary pick: the comps define WHERE the band is; within the band, the
    # revenue model picks the point. This keeps the headline recommendation
    # consistent with the modeled revenue (never "recommended price loses
    # money vs current"). Without a curve, default to the band top — for
    # mostly_positive that's the comp median itself.
    rev_max = band_high
    agreement = True
    if curve:
        in_band = [r for r in curve if band_low - 0.01 <= r.price <= band_high + 0.01]
        rec = max(in_band, key=lambda r: r.net_p50).price if in_band else band_high
        rev_max = next((r.price for r in curve if r.revenue_maximizing), rec)
        agreement = band_low <= rev_max <= band_high
    else:
        rec = band_high

    basis = (f"Comp median ${median:.2f} × {project.sentiment.replace('_', ' ')} band "
             f"{lo_f:.2f}–{hi_f:.2f} → ${band_low:.2f}–${band_high:.2f}. "
             + SENTIMENT_PRICE_NOTE.get(project.sentiment, ""))

    return PriceRecommendation(
        rec_price=rec,
        band_low=band_low,
        band_high=band_high,
        comp_median=median,
        sentiment=project.sentiment,
        basis=basis,
        vs_current=rec - project.base_price,
        rev_max_tier=rev_max,
        agreement=agreement,
    )


def project_curve(project: GameProject) -> list[PriceTierResult]:
    """The price-tier revenue curve for a project (empty if no forecast)."""
    if not project.has_forecast:
        return []
    elasticity = project.elasticity if project.elasticity is not None \
        else get_genre_elasticity(project.genres)
    return build_price_curve(
        base_units_p10=float(project.units_p10 or project.units_p50 * 0.4),
        base_units_p50=float(project.units_p50),
        base_units_p90=float(project.units_p90 or project.units_p50 * 2.5),
        base_price=project.base_price,
        quality_tier=project.tier,
        sentiment=project.sentiment,
        elasticity=elasticity,
    )


def curve_net_at(curve: list[PriceTierResult], price: float) -> dict | None:
    """Elasticity-adjusted P10/P50/P90 net at the tier nearest `price`.

    Prefer this over net_at_price when a curve exists — it includes the demand
    response, so comparisons between two prices are apples-to-apples.
    """
    if not curve:
        return None
    r = min(curve, key=lambda x: abs(x.price - price))
    return {"p10": r.net_p10, "p50": r.net_p50, "p90": r.net_p90,
            "units": r.units_p50, "price": r.price, "asp_factor": r.asp_factor}


def net_at_price(project: GameProject, price: float) -> dict:
    """P10/P50/P90 year-1 net at a specific price (no calendar adjustment).

    NOTE: holds units fixed (no elasticity). Use curve_net_at for comparing
    prices; use this for a single-price readout at the forecast's own price.
    """
    asp = get_asp_factor(project.tier, project.sentiment)
    factor = price * asp * STEAM_SHARE * VAT_FACTOR
    return {
        "p10": project.units_p10 * factor,
        "p50": project.units_p50 * factor,
        "p90": project.units_p90 * factor,
        "asp_factor": asp,
    }


@dataclass
class Scenario:
    label: str                 # Conservative | Base | Aggressive
    price: float
    units_p50: int
    net_p50: float
    net_p10: float
    net_p90: float
    narrative: str


def scenario_triad(project: GameProject, rec: PriceRecommendation,
                   curve: list[PriceTierResult]) -> list[Scenario]:
    """Conservative / Base / Aggressive — derived from the comp band so it's
    consistent with the recommendation, with curve math for the numbers."""
    if not curve:
        return []

    def _nearest(price: float) -> PriceTierResult:
        return min(curve, key=lambda r: abs(r.price - price))

    spec = [
        ("Conservative", rec.band_low,
         "Bottom of the comp band — prioritizes units, wishlist conversion, and "
         "review velocity over per-unit margin. Lowest pricing risk."),
        ("Base", rec.rec_price,
         "The comp-anchored recommendation — market-validated price for this "
         "sentiment band. The default plan."),
        ("Aggressive", rec.band_high,
         "Top of the band — captures premium margin but demands the reception "
         "holds. Re-price risk if reviews land below expectations."),
    ]
    out = []
    for label, price, narrative in spec:
        r = _nearest(price)
        out.append(Scenario(
            label=label, price=r.price, units_p50=r.units_p50,
            net_p50=r.net_p50, net_p10=r.net_p10, net_p90=r.net_p90,
            narrative=narrative,
        ))
    return out
