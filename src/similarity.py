# src/similarity.py
# Comp-set analytics: similarity weighting, outlier detection, and the
# comp-set confidence score.
#
# Why similarity weighting: an equal-weighted comp median lets a 10-year-old
# AAA title anchor an indie's price. Weighting by similarity (genre, tier,
# price, age, sentiment) makes the comp median reflect the titles that
# actually predict this game's demand.
#
# All scores are heuristic and documented inline; outputs feed src/insights.py
# and the Comp Intelligence page.

from __future__ import annotations

import statistics

from src.state import CompRow, GameProject


# ── Similarity ───────────────────────────────────────────────────────────────
# Weighted distance across five commercial dimensions. Each component scores
# 0..1 (1 = identical). Component weights sum to 1.0.

_W_GENRE = 0.35
_W_TIER = 0.20
_W_PRICE = 0.20
_W_AGE = 0.15
_W_SENT = 0.10

_TIER_ORDER = {"indie": 0, "aa": 1, "aaa": 2}


def similarity_score(project: GameProject, comp: CompRow) -> float:
    """0..1 similarity between the user's game and one comp."""
    # Genre: exact membership match or nothing (genre taxonomy is coarse).
    s_genre = 1.0 if comp.genre in project.genres else 0.35

    # Tier: adjacent tiers are partially comparable.
    dt = abs(_TIER_ORDER.get(project.tier, 0) - _TIER_ORDER.get(comp.tier, 0))
    s_tier = {0: 1.0, 1: 0.55, 2: 0.20}[min(dt, 2)]

    # Price: ratio distance, symmetric. 2x apart → 0.5.
    if comp.price and project.base_price > 0:
        ratio = max(comp.price, project.base_price) / max(0.01, min(comp.price, project.base_price))
        s_price = max(0.0, 1.0 - (ratio - 1.0) * 0.5)
    else:
        s_price = 0.5  # unknown price: neutral

    # Age: comps < 4 years old predict the current market best.
    if comp.age_months is not None:
        s_age = max(0.2, 1.0 - max(0.0, comp.age_months - 12) / 60.0)
    else:
        s_age = 0.5

    # Sentiment: closeness of review ratio (a proxy for quality band).
    s_sent = max(0.0, 1.0 - abs(comp.sentiment - 0.85) * 1.5) if comp.sentiment else 0.5

    score = (_W_GENRE * s_genre + _W_TIER * s_tier + _W_PRICE * s_price
             + _W_AGE * s_age + _W_SENT * s_sent)
    return round(min(1.0, max(0.0, score)), 3)


def apply_similarity_weights(project: GameProject) -> None:
    """Set comp.similarity and comp.weight in place (weights mean-normalized to 1)."""
    if not project.comps:
        return
    for c in project.comps:
        c.similarity = similarity_score(project, c)
    mean_sim = sum(c.similarity for c in project.comps) / len(project.comps)
    for c in project.comps:
        c.weight = round(c.similarity / mean_sim, 3) if mean_sim > 0 else 1.0


# ── Outlier detection ────────────────────────────────────────────────────────

def flag_outliers(project: GameProject) -> None:
    """IQR-based outlier flags on implied multiplier and P50 units (in place).

    A comp can be an outlier for structural reasons (Game Pass, viral hit,
    bundle-driven) — flagging tells the user to inspect, not auto-drop.
    """
    comps = [c for c in project.comps if c.units_p50 > 0]
    if len(comps) < 4:
        for c in project.comps:
            c.is_outlier, c.outlier_reason = False, ""
        return

    def _iqr_bounds(vals: list[float], k: float = 1.5) -> tuple[float, float]:
        qs = statistics.quantiles(vals, n=4)
        q1, q3 = qs[0], qs[2]
        iqr = q3 - q1
        return q1 - k * iqr, q3 + k * iqr

    mult_lo, mult_hi = _iqr_bounds([c.multiplier for c in comps if c.multiplier > 0])
    p50_lo, p50_hi = _iqr_bounds([float(c.units_p50) for c in comps])

    for c in project.comps:
        reasons = []
        if c.multiplier > 0 and not (mult_lo <= c.multiplier <= mult_hi):
            side = "above" if c.multiplier > mult_hi else "below"
            reasons.append(f"implied multiplier {c.multiplier:.1f}x sits {side} the set's IQR fence")
        if c.units_p50 > 0 and not (p50_lo <= c.units_p50 <= p50_hi):
            side = "above" if c.units_p50 > p50_hi else "below"
            reasons.append(f"P50 units sit {side} the set's IQR fence")
        c.is_outlier = bool(reasons)
        c.outlier_reason = "; ".join(reasons)


# ── Weighted aggregates ──────────────────────────────────────────────────────

def weighted_median(values: list[float], weights: list[float]) -> float:
    """Weight-aware median (50% of cumulative weight)."""
    if not values:
        return 0.0
    pairs = sorted(zip(values, weights))
    total = sum(w for _, w in pairs)
    if total <= 0:
        return statistics.median(values)
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= total / 2:
            return v
    return pairs[-1][0]


def comp_percentiles(project: GameProject, exclude_outliers: bool = True) -> dict:
    """Similarity-weighted P25/P50/P75 of comp P50 units + weighted median price."""
    comps = [c for c in project.comps if c.units_p50 > 0]
    if exclude_outliers:
        kept = [c for c in comps if not c.is_outlier]
        if len(kept) >= 3:
            comps = kept
    if not comps:
        return {"n": 0, "p25": 0, "p50": 0, "p75": 0, "median_price": None}

    # Expand by weight for percentile math (quarter-step resolution).
    expanded: list[int] = []
    for c in comps:
        reps = max(1, round(c.weight * 4))
        expanded.extend([c.units_p50] * reps)
    expanded.sort()
    n = len(expanded)

    def _pct(p: float) -> int:
        idx = min(n - 1, max(0, round(p * (n - 1))))
        return int(expanded[idx])

    prices = [(c.price, c.weight) for c in comps if c.price]
    med_price = weighted_median([p for p, _ in prices], [w for _, w in prices]) if prices else None

    return {
        "n": len(comps),
        "p25": _pct(0.25),
        "p50": _pct(0.50),
        "p75": _pct(0.75),
        "median_price": med_price,
    }


# ── Comp-set confidence ──────────────────────────────────────────────────────

def comp_set_confidence(project: GameProject) -> dict:
    """0–100 confidence in the comp set, with sub-scores and notes.

    Components:
      size       (0-30) — 6+ analyzed comps is a full score
      similarity (0-40) — mean similarity of the set to the target game
      dispersion (0-30) — tighter P50 spread = more predictive set
    """
    comps = [c for c in project.comps if c.units_p50 > 0]
    notes: list[str] = []
    if not comps:
        return {"score": 0, "size": 0, "similarity": 0, "dispersion": 0,
                "notes": ["No analyzed comps — confidence unavailable."]}

    size_score = min(30, len(comps) * 5)
    if len(comps) < 5:
        notes.append(f"Only {len(comps)} usable comps — 5-10 is the credible range.")

    mean_sim = sum(c.similarity for c in comps) / len(comps)
    sim_score = round(mean_sim * 40)
    if mean_sim < 0.6:
        notes.append("Average similarity is low — the set may not represent this game's market.")

    p50s = [c.units_p50 for c in comps]
    med = statistics.median(p50s)
    spread = (max(p50s) - min(p50s)) / med if med > 0 else 99
    if spread <= 2:
        disp_score = 30
    elif spread <= 5:
        disp_score = 20
    elif spread <= 10:
        disp_score = 12
    else:
        disp_score = 5
        notes.append("Comp P50s span more than 10x — the median is fragile; consider splitting the set.")

    outliers = [c for c in project.comps if c.is_outlier]
    if outliers:
        notes.append(f"{len(outliers)} comp(s) flagged as outliers and excluded from percentiles.")

    return {
        "score": int(size_score + sim_score + disp_score),
        "size": size_score,
        "similarity": sim_score,
        "dispersion": disp_score,
        "notes": notes,
    }
