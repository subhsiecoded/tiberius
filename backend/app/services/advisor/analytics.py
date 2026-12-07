"""Price-history analytics shared by Tiberius AI's instant engine and research-mode tools."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from app.services import indicators


def _round(value: float | None, digits: int = 2) -> float | None:
    return None if value is None or not math.isfinite(value) else round(value, digits)


def price_history_stats(candles: list[dict]) -> dict:
    rows = sorted((c for c in candles if c.get("close")), key=lambda c: c["ts"])
    if len(rows) < 2:
        raise ValueError("not enough price history")
    closes = [float(c["close"]) for c in rows]
    last = closes[-1]

    def ret(bars: int) -> float | None:
        return _round((last / closes[-1 - bars] - 1) * 100) if len(closes) > bars else None

    log_rets = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
    recent = log_rets[-252:]
    vol = None
    if len(recent) > 20:
        mean = sum(recent) / len(recent)
        vol = math.sqrt(sum((r - mean) ** 2 for r in recent) / (len(recent) - 1)) * math.sqrt(252) * 100
    year = closes[-252:]
    peak, max_dd = year[0], 0.0
    for price in year:
        peak = max(peak, price)
        max_dd = min(max_dd, price / peak - 1)
    stats = {
        "as_of": datetime.fromtimestamp(rows[-1]["ts"], tz=timezone.utc).strftime("%Y-%m-%d"),
        "last_close": _round(last, 4),
        "return_pct": {"1w": ret(5), "1m": ret(21), "3m": ret(63), "6m": ret(126), "1y": ret(252),
                       "3y": ret(756), "5y": ret(1260)},
        "annualised_volatility_pct_1y": _round(vol),
        "max_drawdown_pct_1y": _round(max_dd * 100),
        "high_52w": _round(max(year), 4),
        "low_52w": _round(min(year), 4),
        "pct_below_52w_high": _round((last / max(year) - 1) * 100),
        "bars": len(closes),
    }
    technicals = indicators.compute_all(closes)
    stats["technicals"] = {k: _round(v, 4) for k, v in technicals.items()}
    return stats


def cagr_pct(stats: dict) -> tuple[float | None, str]:
    """Best available annualised return: 5y, else 3y, else 1y."""
    returns = stats.get("return_pct", {})
    for key, years in (("5y", 5), ("3y", 3), ("1y", 1)):
        value = returns.get(key)
        if value is not None and value > -100:
            return ((1 + value / 100) ** (1 / years) - 1) * 100, key
    return None, "-"


def long_term_score(stats: dict) -> float | None:
    """Risk-adjusted long-run quality from prices alone: annualised return per
    unit of volatility, lightly penalised for the past year's worst drawdown."""
    cagr, _ = cagr_pct(stats)
    vol = stats.get("annualised_volatility_pct_1y")
    if cagr is None or not vol:
        return None
    drawdown = abs(stats.get("max_drawdown_pct_1y") or 0)
    return cagr / max(vol, 5.0) - 0.01 * drawdown


def trend_label(stats: dict) -> str:
    tech = stats.get("technicals", {})
    last, sma = stats.get("last_close"), tech.get("sma20")
    off_high = stats.get("pct_below_52w_high") or 0
    r3m = stats.get("return_pct", {}).get("3m")
    if last and sma and last > sma and (r3m or 0) > 0 and off_high > -10:
        return "uptrend"
    if last and sma and last < sma and (r3m or 0) < 0 and off_high < -20:
        return "downtrend"
    return "sideways"
