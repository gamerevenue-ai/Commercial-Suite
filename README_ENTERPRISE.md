# GameRevenue Enterprise

**Branch:** `enterprise-game-revenue-platform` — a full product rebuild of the Steam
Commercial Suite into an enterprise revenue-intelligence platform. `main` is untouched.

## The product

One shared **project** (your game: genre, tier, expected reception, price, forecast,
comp set, promo plan) flows through five connected views:

| Page | What it answers |
|---|---|
| **Revenue Command Center** | What should we charge, what will year 1 make, how confident are we, what are the top risks, and what should we do next — on one screen, with an exportable executive brief. |
| **Pricing Strategy Workbench** | Where the comp-supported price band sits, the Conservative/Base/Aggressive scenarios, the price–revenue frontier with P10–P90 uncertainty and breakeven overlay, and the revenue-vs-units tradeoff per tier. |
| **Promotion Strategy Workbench** | Which sale events to run, at what depth — every event judged against its full-price counterfactual (incremental net), with cooldown conflicts, exposure control, and Do/Avoid/Monitor guidance. |
| **Comp Intelligence** | Which comps matter (similarity weighting), which are outliers (IQR fences), how much to trust the set (confidence score), and the positioning-derived P10/P50/P90 forecast. |
| **Opportunity Pipeline** | Every dollar-quantified finding, ranked by risk-adjusted value with confidence/effort/risk and the recommended action. |

## Architecture

```
app.py                  sectioned navigation (thin)
pages/                  presentation only — no business logic
src/
  estimator.py          calibrated Boxleiter engine        (pre-existing, preserved)
  revenue_optimizer.py  price curve, uplift, breakeven     (pre-existing, preserved)
  steam_client.py       Steam API client                   (pre-existing, preserved)
  pricing.py            comp-anchored recommendation, scenario triad, curve nets
  similarity.py         comp weighting, outliers, comp-set confidence
  insights.py           Strategic Insight Engine + composite confidence
  opportunities.py      ranked, risk-adjusted opportunity pipeline
  brief.py              executive brief generator
  state.py              GameProject shared state (+ JSON export, legacy-key bridge)
  sidebar.py            one shared project sidebar for all pages
  theme.py / ui.py / format.py   design system, components, formatters
config/                 assumptions.yaml, steam_calendar.yaml (pre-existing, extended use)
tools/test_engine.py    35 checks incl. regression guards on the original engine
```

**Design rule:** insight detectors consume the *same* functions the charts plot, so the
narrative can never disagree with the numbers. Only dollar-quantified findings enter the
pipeline — context without a defensible number stays qualitative on the Command Center.

## Run

```bash
pip install -r requirements.txt   # unchanged — no new dependencies
streamlit run app.py
python tools/test_engine.py       # engine + intelligence smoke tests
```

The Command Center opens with a clearly-labeled **demo project** so the product
demonstrates itself; building a comp set or editing the sidebar replaces it.

## What was preserved vs replaced

- **Preserved verbatim:** the calibrated estimator (volume decay, Game Pass suppression,
  ASP blending, distortion flags), the price-curve/uplift/breakeven engine, both YAML
  configs, and the P10/P50/P90 + provenance discipline. Regression tests pin the numbers.
- **Replaced:** the three original pages (Comp Set Builder, Revenue Optimizer, Discount
  Planner). Their *logic* was already in `src/`; their UI was rebuilt into the five pages
  above. Git history retains the originals.
- **Fixed along the way:** `estimator.py` loaded `config/assumptions.yaml` relative to the
  process cwd (broke when launched from another directory) — now file-relative; the price
  recommendation now picks the revenue-maximizing tier *within* the comp band, and all
  price-vs-price comparisons use elasticity-adjusted nets (previously a recommended price
  could show negative "upside" against its own model).

## Assumptions & limits

1. **Heuristic model, honestly labeled.** Multipliers, uplifts, elasticities, and ASP
   factors come from `assumptions.yaml` / calibrated constants — directional planning
   numbers with ranges and confidence labels, not guarantees.
2. **Streamlit styling ceiling.** The design system gets to "clean B2B product," not a
   custom React app. All CSS overrides live in `src/theme.py` to limit version fragility.
3. Single-project sessions; export/import via project JSON. No auth/multi-user.
4. Steam-only market data (unauthenticated public endpoints, cached 1–24h).
5. Desktop-first; mobile out of scope for this branch.

## Suggested next steps

- Wire ITAD discount history into the Promotion Workbench (real depth ladders per comp).
- Calendar-adjusted forecast: feed the promo plan's blended ASP back into the Command
  Center headline (engine support already exists in `DiscountCalendarResult`).
- Portfolio mode: N projects, shared comp pools, publisher-level pipeline.
- Fit elasticity and uplift anchors against observed sale outcomes instead of priors.
