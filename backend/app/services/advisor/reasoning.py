"""Tiberius AI's visible chain of thought.

Every step recorded here is something the engine actually did or decided -
how it read the question, which data it pulled, what it filtered out, how it
weighted the evidence and why the final answer came out the way it did. It
is shown to the user as "How Tiberius reasoned", so it must never contain
anything that didn't happen.
"""

from __future__ import annotations

from app.services.advisor.universes import SECTORS, display_name

SCOPE_LABELS = {
    "market": "the whole NSE market",
    "largecap": "large caps",
    "midcap": "mid caps",
    "smallcap": "small caps",
    "nifty50": "the 50 largest companies (close to the Nifty 50)",
}
INTENT_LABELS = {
    "pick": "stock picks",
    "analyze": "an assessment of one stock",
    "compare": "a head-to-head comparison",
    "plan": "an investment plan",
    "calc": "a returns calculation",
    "learn": "an explanation",
    "movers": "today's biggest moves",
    "briefing": "a read on the market today",
    "ipo": "the IPO calendar",
    "help": "a general answer",
}


def period(years: float | None) -> str:
    if years is None:
        return "-"
    if years < 0.1:
        return "1 month"
    if years < 0.3:
        return "3 months"
    if years < 0.75:
        return "6 months"
    if abs(years - round(years)) < 1e-6:
        return f"{int(round(years))} year" + ("s" if round(years) != 1 else "")
    return f"{years:g} years"


def inr(value: float) -> str:
    if value >= 1e7:
        return f"₹{value / 1e7:,.2f} crore".replace(".00 ", " ")
    if value >= 1e5:
        return f"₹{value / 1e5:,.2f} lakh".replace(".00 ", " ")
    return f"₹{value:,.0f}"


class Reasoning:
    def __init__(self) -> None:
        self.steps: list[dict] = []

    def add(self, title: str, detail: str) -> None:
        detail = " ".join(detail.split())
        if detail:
            self.steps.append({"title": title, "detail": detail})

    def understood(self, q, profile_used: list[str]) -> None:
        """Step one: restate the question as Tiberius read it."""
        bits = [f"You're asking for {INTENT_LABELS.get(q.intent, 'an answer')}"]
        if q.symbols:
            bits.append("on " + ", ".join(display_name(s) for s in q.symbols[:6]))
        if q.sectors:
            bits.append("in " + ", ".join(SECTORS[s]["label"] for s in q.sectors if s in SECTORS))
        if q.scope:
            bits.append("across " + SCOPE_LABELS.get(q.scope, q.scope))
        if q.lookback_years:
            bits.append(f"judged on the last {period(q.lookback_years)} of performance")
        if q.horizon_years:
            bits.append(f"for a holding period of about {period(q.horizon_years)}")
        if q.amount:
            bits.append(f"with {inr(q.amount)} to invest")
        if q.monthly:
            bits.append(f"investing {inr(q.monthly)} a month")
        if q.risk:
            bits.append(f"at {q.risk} risk")
        if q.count:
            bits.append(f"and you want {q.count}")
        text = " ".join(bits) + "."
        if q.corrected:
            text += " (I " + "; ".join(q.corrected) + ".)"
        if profile_used:
            text += " From your saved profile I used: " + ", ".join(profile_used) + "."
        assumptions = []
        if q.intent in ("pick", "analyze", "compare"):
            if q.risk is None:
                assumptions.append("medium risk")
            if q.horizon_years is None:
                assumptions.append("a holding period of about 5 years")
        if assumptions:
            text += " You didn't say, so I assumed " + " and ".join(assumptions) + "."
        self.add("Understood the question", text)
