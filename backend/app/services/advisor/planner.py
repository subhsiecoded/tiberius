"""Rules-based portfolio construction - the "professional plan" layer.

Follows conventional, widely taught practice: emergency fund first; equity
share set by risk appetite and stretched or capped by horizon; a low-cost
index core with a small, capped satellite of model picks; gold as a
diversifier; debt for stability and near-term needs; staggered deployment
of lump sums; annual rebalancing. Pure functions - no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.advisor.universes import ETFS, SECTORS, display_name

EQUITY_BASE = {"low": 0.35, "medium": 0.60, "high": 0.80}
SATELLITE_SHARE = {"low": 0.15, "medium": 0.30, "high": 0.40}   # of the equity sleeve
STOCK_CAP = {"low": 0.04, "medium": 0.07, "high": 0.10}         # of the whole portfolio
RISK_WORDS = {"low": "conservative", "medium": "moderate", "high": "aggressive"}


@dataclass
class Line:
    name: str
    symbol: str | None
    weight: float
    role: str


@dataclass
class Plan:
    risk: str
    horizon_years: float
    amount: float | None
    monthly: float | None
    equity: float
    debt: float
    gold: float
    lines: list[Line] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)


def equity_share(risk: str, horizon: float) -> float:
    base = EQUITY_BASE[risk]
    if horizon < 1:
        return min(base, 0.10)
    if horizon < 3:
        return min(base, {"low": 0.20, "medium": 0.35, "high": 0.50}[risk])
    if horizon < 5:
        return base
    if horizon < 10:
        return min(base + 0.10, 0.90)
    return min(base + 0.15, 0.90)


def build_plan(
    risk: str | None,
    horizon_years: float | None,
    amount: float | None = None,
    monthly: float | None = None,
    sector: str | None = None,
    picks: list[dict] | None = None,
    model_proven: bool = False,
    pick_role: str = "satellite · model pick",
) -> Plan:
    assumptions = []
    if risk not in EQUITY_BASE:
        risk = "medium"
        assumptions.append("moderate risk appetite (not stated)")
    if not horizon_years:
        horizon_years = 5.0
        assumptions.append("a 5-year horizon (not stated)")

    equity = equity_share(risk, horizon_years)
    gold = 0.0 if horizon_years < 1 else 0.10
    debt = round(1.0 - equity - gold, 4)
    plan = Plan(risk, horizon_years, amount, monthly, equity, debt, gold, assumptions=assumptions)

    satellite = equity * SATELLITE_SHARE[risk] if equity >= 0.2 else 0.0
    core = equity - satellite
    sector_etf = SECTORS.get(sector or "", {}).get("etf")

    # Satellite: model picks (only when the model has earned it), capped per stock.
    stock_lines: list[Line] = []
    if satellite > 0 and model_proven and picks:
        cap = STOCK_CAP[risk]
        raw = {p["symbol"]: max(float(p.get("suggested_weight_pct") or 0), 0.0) for p in picks}
        total = sum(raw.values()) or float(len(raw))
        used = 0.0
        for p in picks:
            w = min(satellite * ((raw[p["symbol"]] or 1.0) / total), cap)
            if w >= 0.01:
                stock_lines.append(Line(p.get("name") or display_name(p["symbol"]), p["symbol"], w, pick_role))
                used += w
        satellite_left = satellite - used
    else:
        satellite_left = satellite
    if satellite_left > 0.005:
        if sector_etf:
            stock_lines.append(Line(f"{SECTORS[sector]['label']} ETF", sector_etf, satellite_left, "satellite · sector exposure"))
        else:
            core += satellite_left

    if core > 0:
        if risk == "low" or core < 0.2:
            plan.lines.append(Line("Nifty 50 index fund / ETF", ETFS["core"], core, "core equity"))
        else:
            plan.lines.append(Line("Nifty 50 index fund / ETF", ETFS["core"], core * 0.7, "core equity"))
            plan.lines.append(Line("Nifty Next 50 index fund / ETF", ETFS["next50"], core * 0.3, "core equity · mid/large"))
    plan.lines.extend(stock_lines)
    if debt > 0:
        debt_name = "Liquid fund / bank FD" if horizon_years < 1 else "Short-duration debt fund / liquid ETF"
        plan.lines.append(Line(debt_name, ETFS["liquid"], debt, "stability & near-term needs"))
    if gold > 0:
        plan.lines.append(Line("Gold ETF", ETFS["gold"], gold, "diversifier"))

    # Normalise rounding so weights sum to exactly 100%.
    total = sum(line.weight for line in plan.lines)
    for line in plan.lines:
        line.weight = line.weight / total if total else 0

    steps = ["Keep 6 months of expenses in a savings account or liquid fund as an emergency fund **before** investing this money."]
    if amount and equity > 0:
        if horizon_years >= 3:
            steps.append("Put the debt and gold portions in now; move the equity portion in over **3–6 months** "
                         "(weekly/monthly tranches or an STP from a liquid fund) to avoid investing everything at a market peak.")
        else:
            steps.append("With a short horizon, invest the debt portion now and add equity in 2–3 tranches.")
    if monthly:
        steps.append("Run the monthly amount as SIPs in the same proportions; step the SIP up ~10% each year as income grows.")
    steps.append("Review once a year and **rebalance** back to these weights if any part drifts by more than 5 percentage points.")
    if stock_lines and any(l.role.startswith("satellite · ") and l.role != "satellite · sector exposure" for l in stock_lines):
        steps.append(f"Treat individual stocks as a satellite: no single stock above {STOCK_CAP[risk]:.0%} of the portfolio; "
                     "re-run ai-suggest monthly and replace names the model turns against.")
    if horizon_years < 3:
        steps.append("Money needed within ~3 years should not depend on the stock market - keep it mostly in debt.")
    plan.steps = steps
    return plan


def _inr(value: float) -> str:
    if value >= 1e7:
        return f"₹{value / 1e7:,.2f} Cr"
    if value >= 1e5:
        return f"₹{value / 1e5:,.2f} L"
    return f"₹{value:,.0f}"


def plan_markdown(plan: Plan) -> str:
    head = (f"**Profile:** {RISK_WORDS[plan.risk]} risk · {plan.horizon_years:g}-year horizon"
            + (f" · lump sum {_inr(plan.amount)}" if plan.amount else "")
            + (f" · SIP {_inr(plan.monthly)}/month" if plan.monthly else ""))
    if plan.assumptions:
        head += f"  \n_Assumed {', '.join(plan.assumptions)} - tell me yours for a sharper plan._"
    cols = ["Instrument", "Ticker", "Weight"]
    if plan.amount:
        cols.append("Lump sum")
    if plan.monthly:
        cols.append("Monthly")
    cols.append("Role")
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for line in plan.lines:
        cells = [line.name, line.symbol or "-", f"{line.weight:.0%}"]
        if plan.amount:
            cells.append(_inr(plan.amount * line.weight))
        if plan.monthly:
            cells.append(_inr(plan.monthly * line.weight))
        cells.append(line.role)
        rows.append("| " + " | ".join(cells) + " |")
    mix = f"**Asset mix:** equity {plan.equity:.0%} · debt {plan.debt:.0%} · gold {plan.gold:.0%}"
    steps = "\n".join(f"{i}. {step}" for i, step in enumerate(plan.steps, 1))
    return f"{head}\n\n{mix}\n\n" + "\n".join(rows) + f"\n\n**How to execute**\n{steps}"
