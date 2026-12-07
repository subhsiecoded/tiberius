"""Exact investment arithmetic: SIP and lump-sum future value, the monthly
SIP needed for a goal, and CAGR. Monthly compounding with SIP instalments at
the start of each month (the convention most Indian SIP calculators use)."""

from __future__ import annotations

import re

DEFAULT_RATES = (8.0, 10.0, 12.0)   # % a year - debt-heavy, balanced, equity-heavy
INFLATION = 6.0


def sip_future_value(monthly: float, years: float, annual_rate_pct: float) -> float:
    n = round(years * 12)
    r = annual_rate_pct / 100 / 12
    if r == 0:
        return monthly * n
    return monthly * (((1 + r) ** n - 1) / r) * (1 + r)


def lump_future_value(amount: float, years: float, annual_rate_pct: float) -> float:
    return amount * (1 + annual_rate_pct / 100) ** years


def sip_needed(goal: float, years: float, annual_rate_pct: float) -> float:
    unit = sip_future_value(1.0, years, annual_rate_pct)
    return goal / unit if unit else float("inf")


def cagr(start: float, end: float, years: float) -> float:
    return ((end / start) ** (1 / years) - 1) * 100


def inflation_adjusted(value: float, years: float, inflation_pct: float = INFLATION) -> float:
    return value / (1 + inflation_pct / 100) ** years


def _inr(value: float) -> str:
    if value >= 1e7:
        return f"₹{value / 1e7:,.2f} Cr"
    if value >= 1e5:
        return f"₹{value / 1e5:,.2f} L"
    return f"₹{value:,.0f}"


def _rate_from(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent|pc)\b", text, re.IGNORECASE)
    if m:
        value = float(m.group(1))
        return value if 0 < value <= 40 else None
    return None


def wants_calculation(text: str) -> bool:
    return bool(re.search(
        r"how much (will|would|do i|should i|can)|will (it|this|that|my money) (become|grow|be)|grow to|future value|"
        r"\bbecome\b|calculat|\breturns? (on|of|from)\b|\bworth\b|\breach\b|accumulate|corpus of|target of|goal of|"
        r"to (get|make|build) (₹|rs|inr|\d)|\bcagr\b|grew from|from .* to .* in \d+|\bat \d+(?:\.\d+)?\s*%",
        text, re.IGNORECASE))


def compute(text: str, amounts: list[float], monthly: float | None, years: float | None) -> str | None:
    """Pick the right calculation for the question; None if it doesn't fit."""
    rate = _rate_from(text)
    low = text.lower()
    rates = (rate,) if rate else DEFAULT_RATES
    if not years:
        return None

    if re.search(r"\bcagr\b|grew from|from .* to .*|became", low) and len(amounts) >= 2:
        start, end = amounts[0], amounts[1]
        if start > 0 and end > 0:
            return (f"## CAGR\nGrowing **{_inr(start)} → {_inr(end)}** over **{years:g} years** is a compound annual growth rate of "
                    f"**{cagr(start, end, years):.2f}% a year** (absolute gain {((end / start) - 1) * 100:.0f}%).")

    goal_words = re.search(r"reach|accumulate|corpus|target|goal|to (get|make|build)|need|retire with", low)
    if goal_words and amounts and not monthly:
        goal = max(amounts)
        rows = ["| Expected return | Monthly SIP needed | Total you invest | Goal in today's money |", "|---|---|---|---|"]
        for r in rates:
            need = sip_needed(goal, years, r)
            rows.append(f"| {r:g}% a year | **{_inr(need)}** | {_inr(need * round(years * 12))} | "
                        f"{_inr(inflation_adjusted(goal, years))} |")
        return (f"## Reaching {_inr(goal)} in {years:g} years\n" + "\n".join(rows)
                + f"\n\nThe last column shows what {_inr(goal)} will buy in today's prices at {INFLATION:g}% inflation - "
                  "raise the goal if you meant today's value. Stepping the SIP up 10% a year cuts the starting amount sharply. "
                  "Equity-heavy portfolios have historically earned toward the upper rate over long periods, with no guarantee.")

    if monthly:
        rows = ["| Return | You invest | Value | Gain | In today's money |", "|---|---|---|---|---|"]
        invested = monthly * round(years * 12)
        for r in rates:
            fv = sip_future_value(monthly, years, r)
            rows.append(f"| {r:g}% a year | {_inr(invested)} | **{_inr(fv)}** | {_inr(fv - invested)} | {_inr(inflation_adjusted(fv, years))} |")
        return (f"## SIP of {_inr(monthly)}/month for {years:g} years\n" + "\n".join(rows)
                + f"\n\n_Monthly compounding, instalments at the start of each month; 'today's money' deflates by {INFLATION:g}% inflation. "
                  "Returns are assumptions, not promises._")

    if amounts:
        amount = amounts[0]
        rows = ["| Return | Value | Gain | In today's money |", "|---|---|---|---|"]
        for r in rates:
            fv = lump_future_value(amount, years, r)
            rows.append(f"| {r:g}% a year | **{_inr(fv)}** | {_inr(fv - amount)} | {_inr(inflation_adjusted(fv, years))} |")
        return (f"## {_inr(amount)} invested once for {years:g} years\n" + "\n".join(rows)
                + f"\n\n_Annual compounding; 'today's money' deflates by {INFLATION:g}% inflation. Returns are assumptions, not promises._")
    return None
