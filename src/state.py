# src/state.py
# GameProject — the single source of truth shared across all pages.
#
# Replaces the loose ro_* / dp_* / csb_* session keys with one typed object,
# while keeping a LEGACY BRIDGE so anything still reading ro_* keys keeps
# working. Save/load round-trips through JSON for project export/import.

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import date

import streamlit as st

_KEY = "gre_project"


@dataclass
class CompRow:
    """One analyzed comparable title (engine outputs flattened for the UI)."""
    appid: int = 0
    title: str = ""
    genre: str = "Other"
    tier: str = "indie"
    price: float | None = None
    age_months: float | None = None
    reviews_yr1: int = 0
    reviews_total: int = 0
    sentiment: float = 0.0
    multiplier: float = 0.0
    units_p10: int = 0
    units_p50: int = 0
    units_p90: int = 0
    flags: list[str] = field(default_factory=list)
    # Set by src.similarity
    similarity: float = 1.0
    weight: float = 1.0
    is_outlier: bool = False
    outlier_reason: str = ""


@dataclass
class SaleEvent:
    """One planned discount event (ISO date strings for serializability)."""
    name: str = ""
    start: str = ""           # YYYY-MM-DD
    end: str = ""             # YYYY-MM-DD
    discount_pct: float = 20.0
    event_type: str = "custom"   # tentpole | themed | custom

    @property
    def start_date(self) -> date:
        return date.fromisoformat(self.start)

    @property
    def end_date(self) -> date:
        return date.fromisoformat(self.end)

    @property
    def duration_days(self) -> int:
        return max(1, (self.end_date - self.start_date).days)


@dataclass
class GameProject:
    name: str = ""
    genres: list[str] = field(default_factory=lambda: ["Action RPG"])
    tier: str = "indie"                      # indie | aa | aaa
    sentiment: str = "mostly_positive"       # very_positive | mostly_positive | mixed
    base_price: float = 19.99
    comp_median_price: float | None = None
    units_p10: int = 0
    units_p50: int = 0
    units_p90: int = 0
    positioning: str = "Median"
    elasticity: float | None = None          # None = use genre default
    dev_cost: float | None = None
    launch_date: str = ""                    # YYYY-MM-DD; "" = unset
    comps: list[CompRow] = field(default_factory=list)
    events: list[SaleEvent] = field(default_factory=list)
    is_demo: bool = False

    # ── Convenience ──────────────────────────────────────────────────────
    @property
    def has_forecast(self) -> bool:
        return self.units_p50 > 0

    @property
    def launch(self) -> date | None:
        try:
            return date.fromisoformat(self.launch_date) if self.launch_date else None
        except ValueError:
            return None

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @staticmethod
    def from_json(payload: str) -> "GameProject":
        raw = json.loads(payload)
        comps = [CompRow(**c) for c in raw.pop("comps", [])]
        events = [SaleEvent(**e) for e in raw.pop("events", [])]
        known = {f for f in GameProject.__dataclass_fields__}
        clean = {k: v for k, v in raw.items() if k in known}
        return GameProject(**clean, comps=comps, events=events)


# ── Session-state access ─────────────────────────────────────────────────────

def load_project() -> GameProject:
    """Return the active project, hydrating from legacy ro_* keys if present."""
    if _KEY in st.session_state:
        return st.session_state[_KEY]

    # LEGACY BRIDGE: pick up anything an old page left behind.
    ss = st.session_state
    proj = GameProject(
        name=ss.get("ro_game_name", "") or "",
        genres=list(ss.get("ro_genres", ["Action RPG"]) or ["Action RPG"]),
        tier=ss.get("ro_tier", "indie"),
        base_price=float(ss.get("ro_base_price", 19.99)),
        comp_median_price=ss.get("ro_comp_median_price"),
        units_p10=int(ss.get("ro_units_p10", 0) or 0),
        units_p50=int(ss.get("ro_units_p50", 0) or 0),
        units_p90=int(ss.get("ro_units_p90", 0) or 0),
        elasticity=ss.get("ro_elasticity"),
    )
    st.session_state[_KEY] = proj
    return proj


def save_project(proj: GameProject) -> None:
    """Persist the project and mirror core fields to legacy keys."""
    st.session_state[_KEY] = proj
    # LEGACY BRIDGE (write side) — keeps any not-yet-migrated reader working.
    st.session_state["ro_game_name"] = proj.name
    st.session_state["ro_genres"] = proj.genres
    st.session_state["ro_tier"] = proj.tier
    st.session_state["ro_base_price"] = proj.base_price
    if proj.comp_median_price is not None:
        st.session_state["ro_comp_median_price"] = proj.comp_median_price
    if proj.units_p50:
        st.session_state["ro_units_p10"] = proj.units_p10
        st.session_state["ro_units_p50"] = proj.units_p50
        st.session_state["ro_units_p90"] = proj.units_p90
    if proj.elasticity is not None:
        st.session_state["ro_elasticity"] = proj.elasticity


# ── Demo project ─────────────────────────────────────────────────────────────
# Used by the Command Center's empty state so the product demonstrates itself
# before the user enters anything. Clearly labeled as demo data everywhere.

def demo_project() -> GameProject:
    comps = [
        CompRow(appid=1, title="Emberfall Chronicle", genre="Action RPG", tier="indie",
                price=24.99, age_months=22, reviews_yr1=8400, reviews_total=15300,
                sentiment=0.91, multiplier=27.5, units_p10=92_000, units_p50=231_000,
                units_p90=578_000, similarity=0.92, weight=1.18),
        CompRow(appid=2, title="Riftbound", genre="Action RPG", tier="indie",
                price=19.99, age_months=14, reviews_yr1=4100, reviews_total=4900,
                sentiment=0.86, multiplier=29.0, units_p10=48_000, units_p50=119_000,
                units_p90=297_000, similarity=0.95, weight=1.22),
        CompRow(appid=3, title="Ashen Covenant", genre="Soulslike", tier="aa",
                price=34.99, age_months=30, reviews_yr1=11200, reviews_total=23800,
                sentiment=0.78, multiplier=21.0, units_p10=94_000, units_p50=235_000,
                units_p90=588_000, similarity=0.71, weight=0.91),
        CompRow(appid=4, title="Hollow Citadel", genre="Metroidvania", tier="indie",
                price=19.99, age_months=40, reviews_yr1=6300, reviews_total=14900,
                sentiment=0.94, multiplier=30.5, units_p10=77_000, units_p50=192_000,
                units_p90=480_000, similarity=0.68, weight=0.87),
        CompRow(appid=5, title="Voidline Drifters", genre="Action RPG", tier="indie",
                price=14.99, age_months=9, reviews_yr1=1900, reviews_total=1900,
                sentiment=0.71, multiplier=24.0, units_p10=18_000, units_p50=46_000,
                units_p90=115_000, similarity=0.83, weight=1.06,
                is_outlier=True, outlier_reason="Implied multiplier well below set median"),
    ]
    return GameProject(
        name="Starfall Tactics (demo)",
        genres=["Action RPG"],
        tier="indie",
        sentiment="mostly_positive",
        base_price=19.99,
        comp_median_price=19.99,
        units_p10=48_000,
        units_p50=119_000,
        units_p90=297_000,
        positioning="Median",
        dev_cost=850_000,
        launch_date="2026-09-15",
        comps=comps,
        # Names/dates match config/steam_calendar.yaml so the Promotion
        # Workbench recognizes the seasonal pick; the custom sale sits 9 days
        # before Winter Sale to demonstrate the cannibalization detector.
        events=[
            SaleEvent(name="Winter Sale", start="2026-12-17", end="2027-01-04",
                      discount_pct=20, event_type="tentpole"),
            SaleEvent(name="Holiday Kickoff Sale", start="2026-12-03", end="2026-12-08",
                      discount_pct=30, event_type="custom"),
        ],
        is_demo=True,
    )
