# src/format.py
# Shared number/currency formatters. Previously duplicated in every page.

from __future__ import annotations


def fmt_usd(v: float | None, decimals_under_1k: int = 0) -> str:
    """$1.25M / $640K / $850 — compact currency for KPI display."""
    if v is None:
        return "—"
    neg = v < 0
    v = abs(v)
    if v >= 1_000_000:
        s = f"${v / 1_000_000:.2f}M"
    elif v >= 1_000:
        s = f"${v / 1_000:.0f}K"
    else:
        s = f"${v:.{decimals_under_1k}f}"
    return f"-{s}" if neg else s


def fmt_units(n: float | None) -> str:
    """1.2M / 45K / 850 — compact unit counts."""
    if n is None:
        return "—"
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}K"
    return str(n)


def fmt_price(v: float | None) -> str:
    return f"${v:.2f}" if v is not None else "—"


def fmt_pct(v: float | None, decimals: int = 0) -> str:
    """0.34 → 34%. Accepts fractions, not percent-points."""
    if v is None:
        return "—"
    return f"{v * 100:.{decimals}f}%"


def fmt_signed_usd(v: float | None) -> str:
    if v is None:
        return "—"
    sign = "+" if v >= 0 else ""
    return f"{sign}{fmt_usd(v)}"
