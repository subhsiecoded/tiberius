import math
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
TRADING_DAYS = 252


def day_of(ts: float) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d")


def daily_closes(candles: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for c in sorted(candles or [], key=lambda c: c.get("ts") or 0):
        close = c.get("close")
        if isinstance(close, (int, float)) and math.isfinite(close) and close > 0 and c.get("ts"):
            out[day_of(c["ts"])] = float(close)
    return out


def align(series: dict[str, dict[str, float]]) -> tuple[list[str], dict[str, list[float]]]:
    if not series:
        return [], {}
    common = set.intersection(*(set(s) for s in series.values()))
    dates = sorted(common)
    return dates, {k: [s[d] for d in dates] for k, s in series.items()}


def returns(values: list[float]) -> list[float]:
    return [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1] > 0]


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def stdev(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def covariance(xs: list[float], ys: list[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    xs, ys = xs[-n:], ys[-n:]
    mx, my = mean(xs), mean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (n - 1)


def correlation(xs: list[float], ys: list[float]) -> float | None:
    sx, sy = stdev(xs), stdev(ys)
    if sx == 0 or sy == 0:
        return None
    return covariance(xs, ys) / (sx * sy)


def percentile(xs: list[float], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def max_drawdown(values: list[float], dates: list[str] | None = None) -> dict:
    peak, peak_i, worst, start, end = -math.inf, 0, 0.0, 0, 0
    for i, v in enumerate(values):
        if v > peak:
            peak, peak_i = v, i
        dd = v / peak - 1 if peak > 0 else 0.0
        if dd < worst:
            worst, start, end = dd, peak_i, i
    out = {"pct": round(worst * 100, 2)}
    if dates and values:
        out.update(peak=dates[start], trough=dates[end])
    return out


def annual_vol(rets: list[float]) -> float:
    return stdev(rets) * math.sqrt(TRADING_DAYS)


def cagr(start: float, end: float, first: str, last: str) -> float | None:
    days = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days
    if start <= 0 or end <= 0 or days < 30:
        return None
    return (end / start) ** (365.25 / days) - 1


def period_return(values: list[float], bars: int) -> float | None:
    if len(values) <= bars or values[-1 - bars] <= 0:
        return None
    return values[-1] / values[-1 - bars] - 1


def pct(x: float | None, digits: int = 2) -> float | None:
    return None if x is None or not math.isfinite(x) else round(x * 100, digits)


def downsample(dates: list[str], values: list[float], limit: int = 400) -> list[list]:
    if len(dates) <= limit:
        return [[d, round(v, 4)] for d, v in zip(dates, values)]
    step = (len(dates) - 1) / (limit - 1)
    idx = sorted({round(i * step) for i in range(limit)})
    return [[dates[i], round(values[i], 4)] for i in idx]


def compare(closes: dict[str, dict[str, float]]) -> dict:
    dates, cols = align(closes)
    if len(dates) < 20:
        return {"error": "Not enough overlapping trading days to compare these symbols.", "days": len(dates)}
    rets = {k: returns(v) for k, v in cols.items()}
    rows = []
    for k, v in cols.items():
        rows.append({
            "symbol": k, "first": round(v[0], 2), "last": round(v[-1], 2),
            "return_pct": pct(v[-1] / v[0] - 1), "cagr_pct": pct(cagr(v[0], v[-1], dates[0], dates[-1])),
            "vol_pct": pct(annual_vol(rets[k])), "max_drawdown": max_drawdown(v, dates),
            "best_day_pct": pct(max(rets[k])), "worst_day_pct": pct(min(rets[k])),
        })
    keys = list(cols)
    matrix = [[1.0 if a == b else (round(c, 2) if (c := correlation(rets[a], rets[b])) is not None else None)
               for b in keys] for a in keys]
    return {
        "from": dates[0], "to": dates[-1], "days": len(dates), "rows": rows,
        "series": {k: downsample(dates, [x / v[0] * 100 for x in v]) for k, v in cols.items()},
        "correlation": {"symbols": keys, "matrix": matrix},
    }


def sma(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        if i >= n - 1:
            out[i] = total / n
    return out


def ema(values: list[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    k = 2 / (n + 1)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(values: list[float], n: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) <= n:
        return out
    gains = [max(values[i] - values[i - 1], 0) for i in range(1, len(values))]
    losses = [max(values[i - 1] - values[i], 0) for i in range(1, len(values))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n

    def value(g, l):
        return 100.0 if l == 0 else 100 - 100 / (1 + g / l)

    out[n] = value(ag, al)
    for i in range(n, len(gains)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
        out[i + 1] = value(ag, al)
    return out


STRATEGIES = {
    "sma": "Moving-average crossover: long while the fast average is above the slow one",
    "ema": "Exponential moving-average crossover: long while the fast EMA is above the slow EMA",
    "rsi": "RSI mean reversion: buy when RSI drops below the low level, sell when it rises above the high level",
    "breakout": "Channel breakout: buy a close above the prior N-day high, sell a close below the prior M-day low",
    "macd": "MACD trend: long while the MACD line (12, 26) is above its 9-day signal line",
    "buyhold": "Buy and hold",
}


def _targets(strategy: str, o, h, l, c, p: dict) -> tuple[list[bool | None], int]:
    n = len(c)
    target: list[bool | None] = [None] * n
    if strategy in ("sma", "ema"):
        fast, slow = int(p.get("fast", 20)), int(p.get("slow", 50))
        if not 1 <= fast < slow:
            raise ValueError("fast must be smaller than slow")
        f = (sma if strategy == "sma" else ema)(c, fast)
        s = (sma if strategy == "sma" else ema)(c, slow)
        for i in range(n):
            if f[i] is not None and s[i] is not None:
                target[i] = f[i] > s[i]
        return target, slow - 1
    if strategy == "rsi":
        period, low, high = int(p.get("period", 14)), float(p.get("low", 30)), float(p.get("high", 70))
        if not 0 < low < high < 100:
            raise ValueError("RSI levels must satisfy 0 < low < high < 100")
        r = rsi(c, period)
        state = False
        for i in range(n):
            if r[i] is None:
                continue
            if not state and r[i] < low:
                state = True
            elif state and r[i] > high:
                state = False
            target[i] = state
        return target, period
    if strategy == "breakout":
        entry, exit_ = int(p.get("entry", 55)), int(p.get("exit", 20))
        state = False
        for i in range(max(entry, exit_), n):
            hi = max(h[i - entry:i])
            lo = min(l[i - exit_:i])
            if not state and c[i] > hi:
                state = True
            elif state and c[i] < lo:
                state = False
            target[i] = state
        return target, max(entry, exit_)
    if strategy == "macd":
        e12, e26 = ema(c, 12), ema(c, 26)
        line = [a - b if a is not None and b is not None else None for a, b in zip(e12, e26)]
        start = next((i for i, v in enumerate(line) if v is not None), n)
        sig_part = ema([v for v in line[start:]], 9)
        signal = [None] * start + sig_part
        for i in range(n):
            if line[i] is not None and signal[i] is not None:
                target[i] = line[i] > signal[i]
        return target, start + 8
    if strategy == "buyhold":
        return [True] * n, 0
    raise ValueError(f"unknown strategy '{strategy}'")


def _equity_stats(dates: list[str], equity: list[float]) -> dict:
    rets = returns(equity)
    vol = annual_vol(rets)
    downside = [r for r in rets if r < 0]
    down_dev = math.sqrt(sum(r * r for r in downside) / len(rets)) * math.sqrt(TRADING_DAYS) if rets else 0
    ann = mean(rets) * TRADING_DAYS
    return {
        "return_pct": pct(equity[-1] / equity[0] - 1), "cagr_pct": pct(cagr(equity[0], equity[-1], dates[0], dates[-1])),
        "vol_pct": pct(vol), "sharpe": round(ann / vol, 2) if vol else None,
        "sortino": round(ann / down_dev, 2) if down_dev else None, "max_drawdown": max_drawdown(equity, dates),
    }


def backtest(candles: list[dict], strategy: str = "sma", params: dict | None = None, cost_pct: float = 0.1,
             capital: float = 100000.0) -> dict:
    params = params or {}
    bars = sorted((c for c in candles or [] if all(isinstance(c.get(k), (int, float)) and c[k] > 0
                                                   for k in ("open", "high", "low", "close"))), key=lambda c: c["ts"])
    if len(bars) < 60:
        return {"error": "Need at least 60 daily bars to backtest.", "bars": len(bars)}
    if not 0 <= cost_pct <= 2:
        raise ValueError("cost must be between 0% and 2% per side")
    dates = [day_of(b["ts"]) for b in bars]
    o, h, l, c = ([b[k] for b in bars] for k in ("open", "high", "low", "close"))
    target, warm = _targets(strategy, o, h, l, c, params)
    start = warm + 1
    if start >= len(bars) - 20:
        return {"error": "Not enough history after the indicator warm-up period.", "bars": len(bars)}
    fee = cost_pct / 100
    cash, shares, entry_px, entry_day, entry_value = capital, 0.0, 0.0, "", 0.0
    equity: list[float] = []
    trades: list[dict] = []
    in_market = 0
    for i in range(start, len(bars)):
        want = target[i - 1]
        if want and shares == 0:
            shares = cash * (1 - fee) / o[i]
            entry_px, entry_day, entry_value = o[i], dates[i], cash
            cash = 0.0
        elif want is False and shares > 0:
            cash = shares * o[i] * (1 - fee)
            trades.append({"entry": entry_day, "exit": dates[i], "entry_px": round(entry_px, 2), "exit_px": round(o[i], 2),
                           "return_pct": pct(cash / entry_value - 1), "days": (datetime.fromisoformat(dates[i]) - datetime.fromisoformat(entry_day)).days})
            shares = 0.0
        if shares > 0:
            in_market += 1
        equity.append(cash + shares * c[i])
    span = dates[start:]
    marks = dates[start - 1:]
    bh_shares = capital * (1 - fee) / o[start]
    bh = [bh_shares * c[i] for i in range(start, len(bars))]
    open_trade = None
    if shares > 0:
        open_trade = {"entry": entry_day, "entry_px": round(entry_px, 2), "mark_px": round(c[-1], 2),
                      "return_pct": pct(shares * c[-1] / entry_value - 1)}
    wins = [t for t in trades if (t["return_pct"] or 0) > 0]
    losses = [t for t in trades if (t["return_pct"] or 0) <= 0]
    gross_win = sum(t["return_pct"] for t in wins)
    gross_loss = -sum(t["return_pct"] for t in losses)
    stats = _equity_stats(marks, [capital] + equity)
    stats.update({
        "trades": len(trades), "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else None,
        "avg_trade_pct": round(mean([t["return_pct"] for t in trades]), 2) if trades else None,
        "avg_win_pct": round(mean([t["return_pct"] for t in wins]), 2) if wins else None,
        "avg_loss_pct": round(mean([t["return_pct"] for t in losses]), 2) if losses else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "avg_days_held": round(mean([t["days"] for t in trades]), 1) if trades else None,
        "exposure_pct": round(in_market / len(span) * 100, 1),
        "final_value": round(equity[-1], 2),
    })
    return {
        "strategy": strategy, "description": STRATEGIES.get(strategy, ""), "params": params, "cost_pct_per_side": cost_pct,
        "capital": capital, "from": span[0], "to": span[-1], "bars": len(span), "stats": stats,
        "buy_hold": {**_equity_stats(marks, [capital] + bh), "final_value": round(bh[-1], 2)},
        "equity": downsample(span, equity), "benchmark": downsample(span, bh),
        "trades": trades[-50:], "open_trade": open_trade,
        "method": ("Signals use each day's close; trades fill at the next day's open, so the test never uses a price it "
                   "could not have known. Costs are charged on every buy and sell. Prices are split-adjusted; "
                   "dividends are not included. Long only, no leverage, fully invested when in a trade."),
    }


def portfolio(holdings: list[dict], closes: dict[str, dict[str, float]], benchmark: dict[str, float],
              quotes: dict[str, dict] | None = None, sectors: dict[str, str] | None = None,
              bench_label: str = "Nifty 50") -> dict:
    quotes, sectors = quotes or {}, sectors or {}
    rows, missing = [], []
    for hold in holdings:
        sym, qty, avg = hold["symbol"], hold["qty"], hold.get("avg")
        series = closes.get(sym) or {}
        q = quotes.get(sym) or {}
        ltp = q.get("ltp") or (series[max(series)] if series else None)
        if not ltp:
            missing.append(sym)
            continue
        prev = q.get("prev_close")
        rows.append({"symbol": sym, "qty": qty, "avg": avg, "ltp": round(ltp, 2), "value": qty * ltp,
                     "cost": qty * avg if avg else None, "day_pnl": qty * (ltp - prev) if prev else None,
                     "sector": sectors.get(sym) or "Other"})
    total = sum(r["value"] for r in rows)
    if not rows or total <= 0:
        return {"error": "None of these holdings could be priced.", "missing": missing}
    for r in rows:
        r["weight_pct"] = round(r["value"] / total * 100, 2)
        r["pnl"] = round(r["value"] - r["cost"], 2) if r["cost"] else None
        r["pnl_pct"] = pct(r["value"] / r["cost"] - 1) if r["cost"] else None
        r["value"] = round(r["value"], 2)
        r["day_pnl"] = round(r["day_pnl"], 2) if r["day_pnl"] is not None else None
    cost = sum(r["cost"] for r in rows if r["cost"])
    priced_cost = all(r["cost"] for r in rows)
    sector_w: dict[str, float] = {}
    for r in rows:
        sector_w[r["sector"]] = sector_w.get(r["sector"], 0) + r["weight_pct"]
    hhi = sum((r["weight_pct"] / 100) ** 2 for r in rows)
    day_known = [r["day_pnl"] for r in rows if r["day_pnl"] is not None]
    summary = {
        "value": round(total, 2), "cost": round(cost, 2) if priced_cost else None,
        "pnl": round(total - cost, 2) if priced_cost else None, "pnl_pct": pct(total / cost - 1) if priced_cost and cost else None,
        "day_pnl": round(sum(day_known), 2) if len(day_known) == len(rows) else None,
        "holdings": len(rows), "largest": max(rows, key=lambda r: r["weight_pct"])["symbol"],
        "effective_holdings": round(1 / hhi, 1) if hhi else None,
    }
    syms = [r["symbol"] for r in rows]
    series = {s: closes[s] for s in syms if closes.get(s)}
    risk: dict = {"available": False}
    if len(series) == len(syms) and benchmark:
        dates, cols = align({**series, "__bench__": benchmark})
        if len(dates) >= 60:
            qty = {r["symbol"]: r["qty"] for r in rows}
            values = [sum(qty[s] * cols[s][i] for s in syms) for i in range(len(dates))]
            rp, rb = returns(values), returns(cols["__bench__"])
            var_b = stdev(rb) ** 2
            beta = covariance(rp, rb) / var_b if var_b else None
            asset_rets = {s: returns(cols[s]) for s in syms}
            w = [r["weight_pct"] / 100 for r in rows]
            cov = [[covariance(asset_rets[a], asset_rets[b]) for b in syms] for a in syms]
            sw = [sum(cov[i][j] * w[j] for j in range(len(syms))) for i in range(len(syms))]
            var_p = sum(w[i] * sw[i] for i in range(len(syms)))
            q05, q01 = percentile(rp, 0.05), percentile(rp, 0.01)
            tail = [x for x in rp if x <= q05]

            def worst(window: int) -> dict | None:
                if len(values) <= window:
                    return None
                best_i = min(range(window, len(values)), key=lambda i: values[i] / values[i - window])
                return {"pct": pct(values[best_i] / values[best_i - window] - 1), "from": dates[best_i - window], "to": dates[best_i]}

            perf = {}
            for label, n in (("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252)):
                pr, br = period_return(values, n), period_return(cols["__bench__"], n)
                if pr is not None and br is not None:
                    perf[label] = {"portfolio_pct": pct(pr), "benchmark_pct": pct(br), "difference_pct": pct(pr - br)}
            te = stdev([a - b for a, b in zip(rp, rb)]) * math.sqrt(TRADING_DAYS)
            risk = {
                "available": True, "from": dates[0], "to": dates[-1], "days": len(dates), "benchmark": bench_label,
                "beta": round(beta, 2) if beta is not None else None,
                "correlation_to_benchmark": round(c, 2) if (c := correlation(rp, rb)) is not None else None,
                "vol_pct": pct(annual_vol(rp)), "benchmark_vol_pct": pct(annual_vol(rb)),
                "tracking_error_pct": pct(te),
                "var_95": {"pct": pct(-q05), "amount": round(-q05 * total, 2)},
                "var_99": {"pct": pct(-q01), "amount": round(-q01 * total, 2)},
                "cvar_95": {"pct": pct(-mean(tail)), "amount": round(-mean(tail) * total, 2)} if tail else None,
                "max_drawdown": max_drawdown(values, dates),
                "worst_day": worst(1), "worst_week": worst(5), "worst_month": worst(21),
                "risk_contribution": sorted(({"symbol": s, "weight_pct": rows[i]["weight_pct"],
                                              "risk_pct": round(w[i] * sw[i] / var_p * 100, 1) if var_p else None}
                                             for i, s in enumerate(syms)), key=lambda x: -(x["risk_pct"] or 0)),
                "stress": [{"scenario": f"{bench_label} {shock:+d}%", "pct": round(beta * shock, 2),
                            "amount": round(beta * shock / 100 * total, 2)} for shock in (-5, -10, -20)] if beta is not None else [],
                "performance": perf,
                "correlation": {"symbols": syms, "matrix": [[1.0 if a == b else (round(c, 2) if (c := correlation(asset_rets[a], asset_rets[b])) is not None else None)
                                                              for b in syms] for a in syms]},
                "series": downsample(dates, [v / values[0] * 100 for v in values]),
                "benchmark_series": downsample(dates, [v / cols["__bench__"][0] * 100 for v in cols["__bench__"]]),
            }
    return {
        "summary": summary, "holdings": sorted(rows, key=lambda r: -r["weight_pct"]),
        "sectors": sorted(({"sector": k, "weight_pct": round(v, 2)} for k, v in sector_w.items()), key=lambda x: -x["weight_pct"]),
        "risk": risk, "missing": missing,
        "method": ("Risk figures replay today's holdings over the past year of daily closes. VaR is historical: the "
                   "loss on the 5th (or 1st) worst percentile day. Stress tests scale a fall in the benchmark by the "
                   "portfolio's beta. Prices are split-adjusted; dividends are not included."),
    }


def parse_holdings(raw: str, limit: int = 30) -> list[dict]:
    out, seen = [], set()
    for part in (raw or "").split(","):
        bits = part.strip().split(":")
        if not bits or not bits[0]:
            continue
        if len(bits) < 2:
            raise ValueError(f"'{part.strip()}' needs a quantity, like RELIANCE:10:2450")
        sym = bits[0].strip().upper()
        try:
            qty = float(bits[1])
            avg = float(bits[2]) if len(bits) > 2 and bits[2].strip() else None
        except ValueError as exc:
            raise ValueError(f"'{part.strip()}' has a quantity or price that is not a number") from exc
        if qty <= 0 or (avg is not None and avg <= 0):
            raise ValueError(f"'{part.strip()}' needs a positive quantity and price")
        if sym in seen:
            raise ValueError(f"{sym} is listed twice")
        seen.add(sym)
        out.append({"symbol": sym, "qty": qty, "avg": avg})
        if len(out) > limit:
            raise ValueError(f"At most {limit} holdings")
    if not out:
        raise ValueError("Add at least one holding, like RELIANCE:10:2450")
    return out
