"""Technical read of a price history: trend, momentum and the price levels that matter.

Pure functions over daily candles ({open, high, low, close, volume}), oldest
first. Everything here is derived from prices alone - it describes what the
chart shows, it doesn't forecast.
"""

from __future__ import annotations

import math


def _closes(candles: list[dict]) -> list[float]:
    return [float(c["close"]) for c in candles if c.get("close") is not None]


def ema(values: list[float], span: int) -> list[float]:
    if not values:
        return []
    k = 2 / (span + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def sma(values: list[float], n: int) -> float | None:
    return sum(values[-n:]) / n if len(values) >= n else None


def rsi(values: list[float], n: int = 14) -> float | None:
    """Wilder's RSI."""
    if len(values) <= n:
        return None
    gains = [max(0.0, b - a) for a, b in zip(values, values[1:])]
    losses = [max(0.0, a - b) for a, b in zip(values, values[1:])]
    avg_g, avg_l = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):
        avg_g = (avg_g * (n - 1) + g) / n
        avg_l = (avg_l * (n - 1) + l) / n
    if avg_l == 0:
        return 100.0
    return 100 - 100 / (1 + avg_g / avg_l)


def macd(values: list[float]) -> dict | None:
    if len(values) < 35:
        return None
    line = [a - b for a, b in zip(ema(values, 12), ema(values, 26))]
    signal = ema(line, 9)
    hist = line[-1] - signal[-1]
    prev_hist = line[-2] - signal[-2]
    if hist > 0 and prev_hist <= 0:
        cross = "bullish crossover today"
    elif hist < 0 and prev_hist >= 0:
        cross = "bearish crossover today"
    else:
        cross = "above its signal line" if hist > 0 else "below its signal line"
    return {"macd": line[-1], "signal": signal[-1], "histogram": hist, "state": cross}


def atr(candles: list[dict], n: int = 14) -> float | None:
    rows = [c for c in candles if c.get("high") is not None and c.get("low") is not None and c.get("close") is not None]
    if len(rows) <= n:
        return None
    trs = []
    for prev, cur in zip(rows, rows[1:]):
        h, l, pc = float(cur["high"]), float(cur["low"]), float(prev["close"])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    value = sum(trs[:n]) / n
    for tr in trs[n:]:
        value = (value * (n - 1) + tr) / n
    return value


def bollinger(values: list[float], n: int = 20, k: float = 2.0) -> dict | None:
    if len(values) < n:
        return None
    window = values[-n:]
    mid = sum(window) / n
    sd = math.sqrt(sum((v - mid) ** 2 for v in window) / n)
    upper, lower = mid + k * sd, mid - k * sd
    pos = (values[-1] - lower) / (upper - lower) if upper > lower else 0.5
    return {"upper": upper, "middle": mid, "lower": lower, "position": pos, "width_pct": 100 * (upper - lower) / mid if mid else None}


def pivots(candle: dict) -> dict:
    """Classic floor-trader pivots from the last completed session."""
    h, l, c = float(candle["high"]), float(candle["low"]), float(candle["close"])
    p = (h + l + c) / 3
    return {"pivot": p, "r1": 2 * p - l, "s1": 2 * p - h, "r2": p + (h - l), "s2": p - (h - l)}


def swing_levels(candles: list[dict], price: float, window: int = 5, lookback: int = 250, tolerance: float = 0.015) -> dict:
    """Support and resistance from swing highs/lows, clustered; strength = how often price turned there."""
    rows = [c for c in candles[-lookback:] if c.get("high") is not None and c.get("low") is not None]
    points = []
    for i in range(window, len(rows) - window):
        hi, lo = float(rows[i]["high"]), float(rows[i]["low"])
        neighbours = rows[i - window:i] + rows[i + 1:i + 1 + window]
        if all(hi >= float(r["high"]) for r in neighbours):
            points.append(hi)
        if all(lo <= float(r["low"]) for r in neighbours):
            points.append(lo)
    clusters: list[list[float]] = []
    for value in sorted(points):
        if clusters and abs(value - clusters[-1][-1]) / clusters[-1][-1] <= tolerance:
            clusters[-1].append(value)
        else:
            clusters.append([value])
    levels = [{"level": sum(c) / len(c), "touches": len(c)} for c in clusters]
    support = sorted((x for x in levels if x["level"] < price * (1 - 0.003)), key=lambda x: -x["level"])[:3]
    resistance = sorted((x for x in levels if x["level"] > price * (1 + 0.003)), key=lambda x: x["level"])[:3]
    return {"support": support, "resistance": resistance}


def read(candles: list[dict]) -> dict | None:
    """Everything a chart reader would note, with a one-line verdict. Never raises."""
    try:
        return _read(candles)
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        return None


def _read(candles: list[dict]) -> dict | None:
    closes = _closes(candles)
    if len(closes) < 30:
        return None
    price = closes[-1]
    r = rsi(closes)
    m = macd(closes)
    a = atr(candles)
    b = bollinger(closes)
    s20, s50, s200 = sma(closes, 20), sma(closes, 50), sma(closes, 200)
    levels = swing_levels(candles, price)
    piv = pivots(candles[-1]) if all(candles[-1].get(k) is not None for k in ("high", "low", "close")) else None
    highs = [float(c["high"]) for c in candles[-250:] if c.get("high") is not None] or closes[-250:]
    lows = [float(c["low"]) for c in candles[-250:] if c.get("low") is not None] or closes[-250:]
    hi52, lo52 = max(highs), min(lows)
    vols = [float(c.get("volume") or 0) for c in candles[-21:]]
    vol_ratio = (vols[-1] / (sum(vols[:-1]) / max(len(vols) - 1, 1))) if len(vols) > 5 and sum(vols[:-1]) else None

    score = 0
    notes = []
    if s50 and s200:
        if price > s50 > s200:
            score += 2; notes.append("price above rising 50- and 200-day averages (uptrend)")
        elif price < s50 < s200:
            score -= 2; notes.append("price below falling 50- and 200-day averages (downtrend)")
        elif s50 > s200:
            score += 1; notes.append("50-day average above the 200-day (golden-cross structure)")
        else:
            score -= 1; notes.append("50-day average below the 200-day (death-cross structure)")
    if m:  # momentum nudges the read; the moving-average structure decides it
        score += 0.5 if m["histogram"] > 0 else -0.5
    if r is not None:
        if r >= 70:
            notes.append(f"RSI {r:.0f} - overbought, prone to a pause")
        elif r <= 30:
            notes.append(f"RSI {r:.0f} - oversold, prone to a bounce")
    breakout = price >= 0.99 * hi52
    breakdown = price <= 1.01 * lo52
    if breakout and vol_ratio and vol_ratio >= 1.5:
        notes.append(f"at a 52-week high on {vol_ratio:.1f}x normal volume - a breakout")
    elif breakout:
        notes.append("testing its 52-week high")
    if breakdown:
        notes.append("at its 52-week low - no support from recent history")
    bias = "bullish" if score >= 1.5 else "bearish" if score <= -1.5 else "neutral"
    return {
        "price": price, "bias": bias, "notes": notes,
        "rsi14": r, "macd": m, "atr14": a, "atr_pct": 100 * a / price if a else None,
        "bollinger": b, "sma20": s20, "sma50": s50, "sma200": s200,
        "pivots": piv, "support": levels["support"], "resistance": levels["resistance"],
        "high_52w": hi52, "low_52w": lo52, "volume_vs_20d": vol_ratio,
        "breakout": bool(breakout and vol_ratio and vol_ratio >= 1.5),
    }
