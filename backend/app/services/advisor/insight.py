"""Data-driven commentary for Tiberius AI.

Nothing here is canned: every sentence is chosen and filled from numbers
measured for this answer - market breadth, valuations, each stock's own
history, how the picks move together, what changed since the last scan. So
two answers to the same question differ exactly when the market (or the
user's situation) has changed, and stay consistent when it hasn't.
"""

from __future__ import annotations

import json
import math
import statistics
import time

from app.services.advisor.reasoning import inr, period
from app.services.memory_store import store

HISTORY_TTL = 14 * 86400


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _median(values) -> float | None:
    clean = [v for v in values if v is not None]
    return statistics.median(clean) if clean else None


# ──────────────────────────────────────────────────────────────────────────
# Market backdrop
# ──────────────────────────────────────────────────────────────────────────

def market_regime(rows: list[dict]) -> dict | None:
    """Breadth, momentum and valuation of the liquid market, with what it means for entry."""
    liquid = []
    for r in rows:
        price = _num(r.get("ltp") or r.get("last"))
        turnover = _num(r.get("avg_turnover"))
        if turnover is None and price and _num(r.get("average_volume")):
            turnover = price * _num(r["average_volume"])
        if price and price >= 20 and turnover and turnover >= 5e7:
            liquid.append((r, price))
    if len(liquid) < 30:
        return None
    above = [p > _num(r["two_hundred_day_average"]) for r, p in liquid if _num(r.get("two_hundred_day_average"))]
    one_year = [(_num((r.get("returns") or {}).get("1y")) if r.get("returns") else _num(r.get("fifty_two_week_change_pct")))
                for r, _ in liquid]
    near_high = [p >= 0.95 * _num(r["fifty_two_week_high"]) for r, p in liquid if _num(r.get("fifty_two_week_high"))]
    pes = [_num(r.get("trailing_pe")) for r, _ in liquid if (_num(r.get("trailing_pe")) or 0) > 0]
    breadth = 100 * sum(above) / len(above) if above else None
    median_1y = _median(one_year)
    highs = 100 * sum(near_high) / len(near_high) if near_high else None
    median_pe = _median(pes) if len(pes) >= 30 else None

    if breadth is None:
        label, tone = "unclear", "neutral"
    elif breadth >= 65 and (highs or 0) >= 25:
        label, tone = "broad and extended uptrend", "hot"
    elif breadth >= 55:
        label, tone = "healthy uptrend", "positive"
    elif breadth >= 40:
        label, tone = "mixed, stock-specific market", "neutral"
    else:
        label, tone = "weak, correcting market", "weak"
    entry_weeks = {"hot": "8-12", "positive": "6-8", "neutral": "6-10", "weak": "10-16"}[tone]
    return {"label": label, "tone": tone, "breadth": breadth, "median_1y": median_1y, "near_high": highs,
            "median_pe": median_pe, "count": len(liquid), "entry_weeks": entry_weeks}


def regime_sentence(regime: dict) -> str:
    bits = []
    if regime.get("breadth") is not None:
        bits.append(f"{regime['breadth']:.0f}% of {regime['count']:,} liquid NSE stocks are above their 200-day average")
    if regime.get("median_1y") is not None:
        bits.append(f"the typical stock is {regime['median_1y']:+.0f}% over a year")
    if regime.get("near_high") is not None:
        bits.append(f"{regime['near_high']:.0f}% trade within 5% of their 52-week high")
    if regime.get("median_pe"):
        bits.append(f"the median P/E is {regime['median_pe']:.0f}")
    return "; ".join(bits)


def regime_advice(regime: dict | None) -> str:
    if not regime:
        return ""
    return {
        "hot": "The market is running hot - many stocks are near their highs, so new money should go in slowly; a 5-10% "
               "pullback in the coming months would be normal and is an opportunity, not a reason to panic.",
        "positive": "The backdrop is supportive - most stocks are in uptrends, so it's a reasonable time to build positions "
                    "steadily rather than wait for a perfect dip.",
        "neutral": "It's a stock-picker's market - roughly half of stocks are trending up, so selection matters more than "
                   "timing; spread entries out and favour the steadier names.",
        "weak": "The market is correcting - most stocks are below their 200-day averages. Leaders in a weak market can "
                "be genuinely strong, but keep entries small and spread out, and hold more in your index core until breadth improves.",
    }.get(regime["tone"], "")


# ──────────────────────────────────────────────────────────────────────────
# Single stocks
# ──────────────────────────────────────────────────────────────────────────

def archetype(m: dict, lookback: float) -> tuple[str, str]:
    """(label, one-line thesis) from the stock's own numbers."""
    ret, vol, dd, long_run = m.get("ret"), m.get("vol") or 0, m.get("dd") or 0, m.get("long")
    annual = ret / lookback if (ret is not None and lookback < 1) else ret
    off_high = m.get("off_high") or 0
    if long_run is not None and long_run >= 15 and vol <= 26 and dd >= -20:
        return "Steady compounder", (f"{long_run:.0f}% a year over {m.get('long_window', '3y')} with only {vol:.0f}% volatility "
                                     f"and a worst fall of {dd:.0f}%")
    if annual is not None and annual >= 50 and m.get("trend") == "uptrend":
        return "Momentum leader", (f"{ret:+.0f}% over {period(lookback)} and still in an uptrend - strong demand, but "
                                   f"expect sharper swings ({vol:.0f}% volatility)")
    if off_high <= -20 and m.get("trend") != "downtrend" and (ret or 0) > 0:
        return "Recovery candidate", (f"{abs(off_high):.0f}% below its 52-week high yet {ret:+.0f}% over {period(lookback)} "
                                      f"- regaining ground, with room to the old high")
    if vol <= 20 and dd >= -15:
        return "Defensive holding", f"low volatility ({vol:.0f}%) and a shallow worst fall ({dd:.0f}%) - steadies a portfolio"
    if vol >= 35 and (long_run or 0) >= 20:
        return "High-growth, high-swing", (f"{long_run:.0f}% a year long-run but {vol:.0f}% volatility - size it smaller "
                                           f"than your other picks")
    return "Balanced performer", (f"{ret:+.0f}% over {period(lookback)} at {vol:.0f}% volatility"
                                  + (f", {long_run:.0f}% a year over {m['long_window']}" if long_run is not None else ""))


def valuation_note(pe: float | None, eps: float | None, median_pe: float | None, basis: str | None = None) -> str | None:
    """basis names whose median it is (market, shortlist, sector, peer) so nothing downstream mislabels it."""
    of = f"the {basis} median" if basis else "the median"
    if eps is not None and eps < 0:
        return "loss-making on the last twelve months' earnings - the price rests on a turnaround"
    if not pe or pe <= 0:
        return None
    if median_pe:
        ratio = pe / median_pe
        if ratio >= 2:
            return f"P/E {pe:.0f}, {ratio:.1f}x {of} of {median_pe:.0f} - the price already assumes strong growth"
        if ratio <= 0.7:
            return f"P/E {pe:.0f}, below {of} of {median_pe:.0f} - relatively cheap for its record"
        return f"P/E {pe:.0f}, close to {of} of {median_pe:.0f}"
    return f"P/E {pe:.0f}"


def shares_line(amount: float, price: float | None) -> str:
    if not price or price <= 0:
        return inr(amount)
    shares = int(amount // price)
    return f"{inr(amount)} ≈ {shares:,} share{'s' if shares != 1 else ''} at ₹{price:,.0f}" if shares else \
        f"{inr(amount)} (one share costs ₹{price:,.0f} - consider the sector ETF instead)"


def standouts(picks: list[dict]) -> dict[str, str]:
    """What sets each pick apart from the others in this answer - one distinct strength each where possible."""
    tests = [
        ("long", max, lambda v: "the fastest long-run compounder of the group"),
        ("vol", min, lambda v: "the steadiest of the group"),
        ("pe", min, lambda v: f"the cheapest on earnings (P/E {v:.0f})"),
        ("ret", max, lambda v: f"the strongest recent performer ({v:+.0f}%)"),
        ("dd", max, lambda v: "the most resilient through the past year's dips"),
        ("dividend_yield", max, lambda v: f"the best dividend payer ({v:.1f}% yield)"),
    ]
    out: dict[str, str] = {}
    for key, best, text in tests:
        values = [(p[key], p["symbol"]) for p in picks if p.get(key) is not None]
        if len(values) < 2:
            continue
        value, symbol = best(values)
        if symbol not in out and sum(1 for v, _ in values if v == value) == 1:
            out[symbol] = text(value)
    return out


# ──────────────────────────────────────────────────────────────────────────
# The picks as a portfolio
# ──────────────────────────────────────────────────────────────────────────

def _returns(closes: list[float], n: int) -> list[float]:
    tail = closes[-(n + 1):]
    return [math.log(b / a) for a, b in zip(tail, tail[1:]) if a > 0 and b > 0]


def portfolio_stats(symbols: list[str], closes: dict[str, list[float]]) -> dict | None:
    """Equal-weight volatility, diversification benefit and worst fall over the last year."""
    series = [closes.get(s) or [] for s in symbols]
    n = min((len(c) for c in series), default=0) - 1
    if len(symbols) < 2 or n < 60:
        return None
    rets = [_returns(c, n) for c in series]
    m = min(len(r) for r in rets)
    rets = [r[-m:] for r in rets]
    daily = [sum(day) / len(rets) for day in zip(*rets)]
    def ann_vol(r):
        mu = sum(r) / len(r)
        return math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252) * 100
    port_vol = ann_vol(daily)
    avg_single = sum(ann_vol(r) for r in rets) / len(rets)
    corrs = []
    for i in range(len(rets)):
        for j in range(i + 1, len(rets)):
            a, b = rets[i], rets[j]
            ma, mb = sum(a) / m, sum(b) / m
            va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
            if va > 0 and vb > 0:
                corrs.append(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb))
    value, peak, worst = 1.0, 1.0, 0.0
    for r in daily:
        value *= math.exp(r)
        peak = max(peak, value)
        worst = min(worst, value / peak - 1)
    return {"vol": port_vol, "avg_single_vol": avg_single, "benefit": (1 - port_vol / avg_single) * 100 if avg_single else 0,
            "avg_corr": sum(corrs) / len(corrs) if corrs else None, "worst_fall": worst * 100,
            "growth": (value - 1) * 100, "days": m}


def confidence(ranked: list[dict], picks: list[dict], proven: bool, regime: dict | None, coverage: float) -> tuple[str, list[str]]:
    reasons, points = [], 0
    if len(ranked) > len(picks) + 3:
        next_scores = [r["score"] for r in ranked[len(picks): len(picks) + 10]]
        gap = picks[-1]["score"] - statistics.median(next_scores)
        if gap >= 0.08:
            points += 1
            reasons.append(f"the picks are clearly ahead of the next ten (score gap {gap:.2f})")
        else:
            reasons.append(f"the next ten score almost as well (gap {gap:.2f}), so treat the picks as a group, not a strict ranking")
    if proven:
        points += 1
        reasons.append("the trained model has a proven edge here and was used")
    else:
        reasons.append("the trained model has no proven edge here, so the view rests on price history alone")
    if coverage >= 0.9:
        points += 1
    else:
        reasons.append(f"only {coverage:.0%} of the shortlist had full price history")
    if regime and regime["tone"] in ("weak", "hot"):
        reasons.append("the market backdrop is " + ("fragile" if regime["tone"] == "weak" else "stretched"))
    else:
        points += 1
    label = "high" if points >= 4 else "moderate" if points >= 2 else "low"
    return label, reasons


def counter_case(picks: list[dict], regime: dict | None, lookback: float, port: dict | None, median_pe: float | None,
                 basis: str = "market") -> list[str]:
    """The strongest data-backed reasons this list could disappoint."""
    out = []
    hot = [p["name"] for p in picks if (p.get("rsi") or 0) > 70 or (p.get("ret") or 0) / max(lookback, 1 / 12) > 80]
    if hot:
        out.append(f"**Chasing strength:** {', '.join(hot)} {'has' if len(hot) == 1 else 'have'} run hard; momentum "
                   f"leaders often give back 15-25% in a market pullback before resuming.")
    rich = [p["name"] for p in picks if p.get("pe") and median_pe and p["pe"] >= 2 * median_pe]
    if rich:
        out.append(f"**Valuation:** {', '.join(rich)} trade{'s' if len(rich) == 1 else ''} at over twice the {basis} median "
                   f"P/E ({median_pe:.0f}) - a single disappointing quarter can cut such prices sharply.")
    if port and port.get("avg_corr") is not None and port["avg_corr"] > 0.45:
        out.append(f"**Moving together:** the picks' average correlation is {port['avg_corr']:.2f}, so they'll tend to fall "
                   f"together - the list is less diversified than five names suggests.")
    if regime and regime["tone"] == "weak":
        out.append("**Weak market:** when fewer than 40% of stocks are in uptrends, even leaders struggle to hold gains.")
    if regime and regime["tone"] == "hot":
        out.append("**Extended market:** with this many stocks near their highs, the next few months carry more downside "
                   "risk than usual for everything, including these picks.")
    if lookback <= 0.3:
        out.append(f"**Short window:** {period(lookback)} of returns is mostly noise - a single result or news event can "
                   "explain it, and it rarely predicts the next year.")
    if not out:
        out.append("**The unknowns:** price data can't see management changes, debt or regulation - read each company's "
                   "latest results before buying.")
    return out


def lookback_guidance(lookback: float) -> str:
    if lookback <= 0.1:
        return ("A one-month record is closer to news flow than to quality - use it to spot what's moving, then check "
                "the 1-3 year picture before investing.")
    if lookback <= 0.3:
        return ("Three months captures recent results and sentiment shifts; it's useful for timing entries but too short "
                "to judge a business.")
    if lookback <= 1.6:
        return ("Six to twelve months is the window where strength has historically tended to persist for a few more "
                "months (the momentum effect); past roughly a year that edge fades and can reverse.")
    return ("Over three to five years, returns reflect the business itself more than market mood - the most reliable "
            "window for long-term holdings, though it reacts slowly to a company that's changing.")


# ──────────────────────────────────────────────────────────────────────────
# What changed since the last time this was asked
# ──────────────────────────────────────────────────────────────────────────

def history_key(q) -> str:
    parts = [q.intent, q.scope or "market", ",".join(q.sectors), ",".join(q.symbols), str(q.lookback_years or 1.0),
             q.risk or "medium"]
    return "advisor:last:" + "|".join(parts)


def changes_since_last(key: str, picks: list[dict]) -> str | None:
    current = [{"symbol": p["symbol"], "name": p["name"], "score": p["score"]} for p in picks]
    previous = None
    raw = store.get(key)
    if raw:
        try:
            previous = json.loads(raw)
        except ValueError:
            previous = None
    store.set(key, json.dumps({"at": time.time(), "picks": current}), HISTORY_TTL)
    if not previous or not previous.get("picks"):
        return None
    ago = time.time() - float(previous.get("at", 0))
    if ago < 600:
        return None  # a quick repeat - nothing meaningful will have changed
    when = f"{ago / 3600:.0f} hours ago" if ago < 2 * 86400 else f"{ago / 86400:.0f} days ago"
    before = {p["symbol"]: i for i, p in enumerate(previous["picks"], 1)}
    now = {p["symbol"]: i for i, p in enumerate(current, 1)}
    names = {p["symbol"]: p["name"] for p in previous["picks"] + current}
    new = [names[s] for s in now if s not in before]
    gone = [names[s] for s in before if s not in now]
    moved = [f"{names[s]} {before[s]}→{now[s]}" for s in now if s in before and before[s] != now[s]]
    if not (new or gone or moved):
        return f"Same picks in the same order as when this was last asked ({when}) - the evidence hasn't shifted."
    bits = []
    if new:
        bits.append("new: " + ", ".join(new))
    if gone:
        bits.append("dropped: " + ", ".join(gone))
    if moved:
        bits.append("re-ranked: " + ", ".join(moved))
    return f"Compared with the last scan ({when}): " + "; ".join(bits) + "."
