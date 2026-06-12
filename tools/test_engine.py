# tools/test_engine.py
# Smoke tests for the GameRevenue Enterprise intelligence layer +
# regression guards on the pre-existing estimator/optimizer engine.
#
# Run:  python tools/test_engine.py     (no Streamlit, no network)

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Windows consoles default to cp1252 — force UTF-8 so prints never crash.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FAILURES: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"[{'ok' if cond else 'FAIL'}] {msg}")
    if not cond:
        FAILURES.append(msg)


# ── Regression guards: existing engine unchanged ─────────────────────────────

def test_engine_regression():
    from src.revenue_optimizer import (
        build_price_curve, compute_breakeven, get_asp_factor, get_sale_uplift)

    check(abs(get_asp_factor("indie", "very_positive") - 0.95) < 1e-9,
          "ASP factor (indie, very_positive) still 0.95")
    check(abs(get_sale_uplift("tentpole", 33) - 7.0) < 1e-9,
          "tentpole 33% uplift still 7.0x")
    # 25% → 5.0x, 33% → 7.0x; at 26.5% linear interp = 5.0 + (1.5/8)*2 = 5.375
    check(abs(get_sale_uplift("tentpole", 26.5) - 5.375) < 0.01,
          "uplift interpolation between anchors works")

    curve = build_price_curve(10_000, 25_000, 62_500, 19.99, "indie",
                              "mostly_positive", -1.0)
    base = next(r for r in curve if r.is_base_price)
    check(base.units_p50 == 25_000, "curve preserves base-tier P50 units")
    best = next(r for r in curve if r.revenue_maximizing)
    check(best.net_p50 == max(r.net_p50 for r in curve), "revenue-maximizing tier is the max")

    # 100K / (19.99 × 0.92 ASP × 0.70 share × 0.88 VAT) ≈ 8,827 units
    be = compute_breakeven(100_000, 19.99, "indie", "mostly_positive")
    check(8700 < be < 8950, f"breakeven math sane (got {be:,.0f})")


# ── State ────────────────────────────────────────────────────────────────────

def test_state_roundtrip():
    from src.state import GameProject, demo_project

    demo = demo_project()
    clone = GameProject.from_json(demo.to_json())
    check(clone.name == demo.name and len(clone.comps) == len(demo.comps)
          and len(clone.events) == len(demo.events),
          "GameProject JSON round-trip preserves comps and events")
    check(clone.events[0].duration_days == demo.events[0].duration_days,
          "SaleEvent dates rehydrate")


# ── Similarity ───────────────────────────────────────────────────────────────

def test_similarity():
    from src.similarity import (apply_similarity_weights, comp_percentiles,
                                comp_set_confidence, flag_outliers)
    from src.state import demo_project

    p = demo_project()
    apply_similarity_weights(p)
    same = next(c for c in p.comps if c.title == "Riftbound")        # same genre/tier/price
    far = next(c for c in p.comps if c.title == "Ashen Covenant")    # diff genre, AA, $35
    check(same.similarity > far.similarity,
          f"closer comp scores higher similarity ({same.similarity} > {far.similarity})")
    mean_w = sum(c.weight for c in p.comps) / len(p.comps)
    check(abs(mean_w - 1.0) < 0.05, "weights normalize to ~1.0 mean")

    flag_outliers(p)
    pct = comp_percentiles(p)
    check(pct["n"] >= 3 and pct["p25"] <= pct["p50"] <= pct["p75"],
          "weighted percentiles ordered")
    cs = comp_set_confidence(p)
    check(0 <= cs["score"] <= 100, f"comp-set confidence in range ({cs['score']})")


# ── Pricing ──────────────────────────────────────────────────────────────────

def test_pricing():
    from src import pricing
    from src.state import demo_project

    p = demo_project()
    curve = pricing.project_curve(p)
    rec = pricing.recommend_price(p, curve)
    check(rec is not None, "recommendation produced with comp median")
    check(rec.band_low <= rec.rec_price <= rec.band_high,
          f"recommended price inside band ({rec.band_low}-{rec.band_high}, rec {rec.rec_price})")
    # mostly_positive band = 0.80-1.00 of median 19.99 → 14.99-19.99
    check(rec.band_high <= 19.99 + 0.01, "mostly_positive band capped at comp median")

    tri = pricing.scenario_triad(p, rec, curve)
    check([s.label for s in tri] == ["Conservative", "Base", "Aggressive"], "scenario triad present")
    check(tri[0].price <= tri[2].price, "conservative price <= aggressive price")

    p.sentiment = "very_positive"
    rec2 = pricing.recommend_price(p, curve)
    check(rec2.rec_price >= rec.rec_price, "better sentiment never lowers the recommendation")


# ── Insights ─────────────────────────────────────────────────────────────────

def test_insights():
    from src.insights import composite_confidence, generate_insights
    from src.state import SaleEvent, demo_project

    p = demo_project()
    ins = generate_insights(p)
    check(len(ins) >= 3, f"demo project yields multiple insights ({len(ins)})")
    ids = {i.id for i in ins}
    check("price_in_band" in ids, "in-band price detected as info")
    check(any(i.id.startswith("outlier_") for i in ins), "outlier comp surfaced")
    sevs = [i.severity for i in ins]
    check(sevs == sorted(sevs, key=lambda s: {"risk": 0, "opportunity": 1, "watch": 2, "info": 3}[s]),
          "insights ordered risk-first")

    conf = composite_confidence(p)
    check(0 <= conf["score"] <= 100, f"composite confidence in range ({conf['score']})")

    # Breakeven risk fires when dev cost exceeds what P50 can return.
    p2 = demo_project()
    p2.dev_cost = 5_000_000
    ids2 = {i.id for i in generate_insights(p2)}
    check("breakeven_above_p50" in ids2, "breakeven risk fires on heavy dev cost")

    # Cannibalization fires for back-to-back events.
    p3 = demo_project()
    p3.events.append(SaleEvent(name="Flash Sale", start="2026-12-05", end="2026-12-10",
                               discount_pct=30, event_type="custom"))
    ins3 = generate_insights(p3)
    check(any(i.id.startswith("cannibalization") for i in ins3),
          "cannibalization fires for <30 day gap")

    # No-tentpole opportunity is quantified.
    p4 = demo_project()
    p4.events = []
    ins4 = generate_insights(p4)
    tp = next((i for i in ins4 if i.id == "no_tentpoles"), None)
    check(tp is not None and (tp.dollar_impact or 0) > 0,
          "missing-tentpole opportunity quantified in dollars")


# ── Opportunities + brief ────────────────────────────────────────────────────

def test_pipeline_and_brief():
    from src.brief import executive_brief
    from src.insights import generate_insights
    from src.opportunities import build_pipeline, pipeline_totals
    from src.state import demo_project

    p = demo_project()
    p.events = []          # creates a quantified tentpole opportunity
    p.dev_cost = 5_000_000  # creates a quantified breakeven risk
    ins = generate_insights(p)
    pipe = build_pipeline(p, ins)
    check(len(pipe) >= 2, f"pipeline has quantified rows ({len(pipe)})")
    check(all(pipe[i].risk_adjusted >= pipe[i + 1].risk_adjusted for i in range(len(pipe) - 1)),
          "pipeline sorted by risk-adjusted value")
    check(all(o.rank == i + 1 for i, o in enumerate(pipe)), "ranks sequential")
    totals = pipeline_totals(pipe)
    check(totals["count"] == len(pipe), "totals count matches")

    doc = executive_brief(p, ins, pipe)
    for token in ("# Revenue Strategy Brief", "## Recommendation", "## Top risks",
                  "## Next-best actions", "Composite confidence"):
        check(token in doc, f"brief contains '{token}'")


if __name__ == "__main__":
    test_engine_regression()
    test_state_roundtrip()
    test_similarity()
    test_pricing()
    test_insights()
    test_pipeline_and_brief()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILURE(S):")
        for f in FAILURES:
            print(f"  - {f}")
        sys.exit(1)
    print("All engine tests passed.")
