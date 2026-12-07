"""Whole-market stock selection for Tiberius AI.

Answers "what should I buy" across the entire NSE in three stages, recording
every decision in the reasoning trace:

1. Breadth - every NSE equity with a live quote (or the nightly trained
   snapshot) is filtered for liquidity, size and trend, then ranked on a
   cheap first pass (1-year change, distance from the 200-day average and
   from the 52-week high). The best ~36 go forward.
2. Depth - up to five years of daily prices for the shortlist: return over
   the period the user asked about, volatility, worst fall, multi-year
   consistency and trend, plus the market-trained quant model. Scored with
   weights that depend on the user's risk appetite.
3. Portfolio - picks are taken best-first, but a candidate that moves almost
   in lockstep with one already chosen (daily-return correlation above 0.75)
   is skipped, so the list is genuinely diversified.
"""

from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path

from app.config import get_settings
from app.services.advisor.analytics import cagr_pct, trend_label
from app.services.advisor.reasoning import Reasoning, period
from app.services.advisor.universes import display_name

logger = logging.getLogger("tiberius.advisor.scan")

SHORTLIST = 36
CORRELATION_LIMIT = 0.75
TRAINED_SNAPSHOT_MAX_AGE_DAYS = 8

# How much each piece of evidence counts, by risk appetite.
WEIGHTS = {
    "low": {"risk_adjusted": 0.30, "stability": 0.20, "resilience": 0.20, "consistency": 0.20, "trend": 0.10},
    "medium": {"risk_adjusted": 0.35, "raw": 0.15, "consistency": 0.20, "resilience": 0.15, "trend": 0.15},
    "high": {"raw": 0.35, "risk_adjusted": 0.30, "trend": 0.20, "consistency": 0.15},
}
WEIGHT_LABELS = {"risk_adjusted": "return per unit of risk", "raw": "raw return", "stability": "low volatility",
                 "resilience": "smallest worst-fall", "consistency": "3-5 year consistency", "trend": "current trend"}
SIZE_LIMITS = {"low": 150, "medium": 400, "high": 800}            # market-cap rank cut-off when no scope is given
MIN_TURNOVER = {"low": 1e8, "medium": 1e8, "high": 3e7}           # average daily value traded, ₹
SCOPE_RANKS = {"nifty50": (1, 50), "largecap": (1, 100), "midcap": (101, 250), "smallcap": (251, 750)}


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _rank(values: dict[str, float]) -> dict[str, float]:
    """0..1 by rank - robust to outliers."""
    ordered = sorted(values, key=lambda k: values[k])
    n = len(ordered)
    return {k: (i / (n - 1) if n > 1 else 0.5) for i, k in enumerate(ordered)}


def window_key(years: float) -> str:
    if years <= 0.1:
        return "1m"
    if years <= 0.3:
        return "3m"
    if years <= 0.75:
        return "6m"
    if years <= 1.6:
        return "1y"
    if years <= 3.5:
        return "3y"
    return "5y"


# ──────────────────────────────────────────────────────────────────────────
# The nightly trained snapshot (written by app.training.train_market)
# ──────────────────────────────────────────────────────────────────────────

def snapshot_path() -> Path:
    path = Path(get_settings().ai_market_snapshot_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[3] / path
    return path


def load_trained_snapshot() -> dict | None:
    path = snapshot_path()
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    age_days = (time.time() - float(data.get("generated_at", 0))) / 86400
    if age_days > TRAINED_SNAPSHOT_MAX_AGE_DAYS or not data.get("rows"):
        return None
    return data


# ──────────────────────────────────────────────────────────────────────────
# Stage 1 - breadth
# ──────────────────────────────────────────────────────────────────────────

def shortlist(rows: list[dict], q, rs: Reasoning, *, source: str, limit: int = SHORTLIST) -> list[dict]:
    risk = q.risk or "medium"
    lookback = q.lookback_years or 1.0
    total = len(rows)

    # Size: rank everything by market cap (or by trading value if caps are missing).
    capped = sorted((r for r in rows if _num(r.get("market_cap"))), key=lambda r: -_num(r["market_cap"]))
    size_basis = "market cap"
    if len(capped) < len(rows) / 2:
        capped = sorted((r for r in rows if _num(r.get("avg_turnover"))), key=lambda r: -_num(r["avg_turnover"]))
        size_basis = "trading value"
    cap_rank = {r["symbol"]: i + 1 for i, r in enumerate(capped)}
    if q.scope in SCOPE_RANKS:
        lo, hi = SCOPE_RANKS[q.scope]
        size_rule = f"ranked {lo}-{hi} by {size_basis}"
    else:
        lo, hi = 1, SIZE_LIMITS[risk]
        size_rule = f"in the top {hi} by {size_basis} ({risk} risk)"
    min_turnover = MIN_TURNOVER[risk] if q.scope != "smallcap" else 3e7

    kept, spikes, below_trend = [], 0, 0
    for r in rows:
        price = _num(r.get("ltp") or r.get("last"))
        if price is None or price < 20:
            continue
        rank = cap_rank.get(r["symbol"])
        if rank is None or not lo <= rank <= hi:
            continue
        turnover = _num(r.get("avg_turnover"))
        if turnover is None:
            avg_volume = _num(r.get("average_volume"))
            turnover = price * avg_volume if avg_volume else None
        if turnover is None or turnover < min_turnover:
            continue
        one_year = _num((r.get("returns") or {}).get("1y")) if r.get("returns") else _num(r.get("fifty_two_week_change_pct"))
        if one_year is not None and one_year > 300 and risk != "high":
            spikes += 1
            continue
        dma200 = _num(r.get("two_hundred_day_average"))
        if risk == "low" and dma200 and price < dma200:
            below_trend += 1
            continue
        kept.append({**r, "_price": price, "_turnover": turnover, "_rank": rank, "_one_year": one_year})

    rs.add("Filtered for quality",
           f"Of {total:,} NSE stocks{source}, {len(kept):,} pass: price at least ₹20, average daily turnover above "
           f"₹{min_turnover / 1e7:,.0f} crore (so you can buy and sell easily), and {size_rule}."
           + (f" I dropped {spikes} that rose more than 300% in a year - usually special situations, not repeatable."
              if spikes else "")
           + (f" For low risk I also skipped {below_trend} trading below their 200-day average." if below_trend else ""))
    if not kept:
        return []

    # First-pass score: performance over the window, trend and closeness to the high.
    key = window_key(lookback)
    perf, trend, near_high = {}, {}, {}
    proxy = False
    for r in kept:
        sym = r["symbol"]
        if r.get("returns"):
            value = _num(r["returns"].get(key))
        elif key == "1y":
            value = r["_one_year"]
        else:
            value = None
        if value is None:
            low52 = _num(r.get("fifty_two_week_low"))
            value = (r["_price"] / low52 - 1) * 100 if low52 else None
            proxy = proxy or value is not None
        if value is not None:
            perf[sym] = value
        avg = _num(r.get("two_hundred_day_average") if lookback >= 0.75 else r.get("fifty_day_average"))
        if avg:
            trend[sym] = r["_price"] / avg
        high52 = _num(r.get("fifty_two_week_high"))
        if high52:
            near_high[sym] = r["_price"] / high52
    p, t, h = _rank(perf), _rank(trend), _rank(near_high)
    w_perf = 0.6 if lookback >= 0.75 else 0.45
    w_rest = (1 - w_perf) / 2
    for r in kept:
        sym = r["symbol"]
        r["_stage1"] = w_perf * p.get(sym, 0.3) + w_rest * t.get(sym, 0.3) + w_rest * h.get(sym, 0.3)
    kept.sort(key=lambda r: r["_stage1"], reverse=True)
    chosen = kept[:limit]
    rs.add("Shortlisted the strongest",
           f"Ranked those {len(kept):,} on their performance over the last {period(lookback)}"
           + (" (Yahoo didn't supply that window for every stock, so I used the rise from the 52-week low as a first-pass stand-in)"
              if proxy else "")
           + f", trend versus the {'200' if lookback >= 0.75 else '50'}-day average and closeness to the 52-week high, "
             f"and took the top {len(chosen)} forward for a deep look.")
    return chosen


# ──────────────────────────────────────────────────────────────────────────
# Stage 2 - depth
# ──────────────────────────────────────────────────────────────────────────

def deep_score(symbols: list[str], stats: dict[str, dict], q, rs: Reasoning, quant: dict | None,
               names: dict[str, str] | None = None, extras: dict[str, dict] | None = None) -> list[dict]:
    risk = q.risk or "medium"
    lookback = q.lookback_years or 1.0
    key = window_key(lookback)
    names = names or {}
    metrics: dict[str, dict] = {}
    for sym in symbols:
        st = stats.get(sym)
        if not st:
            continue
        ret = _num(st.get("return_pct", {}).get(key))
        vol = _num(st.get("annualised_volatility_pct_1y"))
        if ret is None or not vol:
            continue
        long_run, window = cagr_pct(st)
        metrics[sym] = {
            "ret": ret, "vol": vol, "dd": _num(st.get("max_drawdown_pct_1y")) or 0.0,
            "long": long_run if window in ("3y", "5y") else None, "long_window": window,
            "trend": trend_label(st), "off_high": _num(st.get("pct_below_52w_high")),
            "rsi": _num(st.get("technicals", {}).get("rsi14")), "last": _num(st.get("last_close")),
            "ret_1y": _num(st.get("return_pct", {}).get("1y")), "ret_3m": _num(st.get("return_pct", {}).get("3m")),
        }
    if not metrics:
        return []
    annual = (lambda r: r / max(lookback, 1 / 12)) if lookback < 1 else (lambda r: r)
    components = {
        "risk_adjusted": _rank({s: annual(m["ret"]) / max(m["vol"], 12.0) for s, m in metrics.items()}),
        "raw": _rank({s: m["ret"] for s, m in metrics.items()}),
        "stability": _rank({s: -m["vol"] for s, m in metrics.items()}),
        "resilience": _rank({s: m["dd"] for s, m in metrics.items()}),
        "consistency": _rank({s: m["long"] for s, m in metrics.items() if m["long"] is not None}),
        "trend": {s: {"uptrend": 1.0, "sideways": 0.5, "downtrend": 0.0}[m["trend"]] for s, m in metrics.items()},
    }
    weights = WEIGHTS[risk]
    rs.add("Weighed the evidence",
           f"Measured {len(metrics)} of {len(symbols)} shortlisted stocks on up to 5 years of daily prices "
           f"({len(symbols) - len(metrics)} lacked enough history). For {risk} risk the score is "
           + ", ".join(f"{WEIGHT_LABELS[k]} {v:.0%}" for k, v in weights.items()) + ".")

    proven = bool(quant) and quant.get("track_record", {}).get("verdict") in ("edge", "weak_edge")
    q_rank, conviction, q_rows = {}, {}, {}
    if quant:
        q_rows = {row["symbol"]: row for row in quant.get("ranking", [])}
        conviction = {row["symbol"]: row.get("conviction", "none") for row in quant.get("consensus", [])}
        if proven:
            q_rank = _rank({s: r["score"] for s, r in q_rows.items() if s in metrics})
        verdict = quant.get("track_record", {}).get("verdict", "unknown").replace("_", " ")
        rs.add("Asked the trained quant model",
               f"The reinforcement-learning model (5, 10 and 20-day agents trained on the NSE) ranked the shortlist. "
               f"Its own out-of-sample track record here says: **{verdict}**, so it "
               + ("gets 25% of the final score, plus a small bonus where all three agents agree." if proven else
                  "is shown for reference but given no weight - I don't let an unproven model move your money."))
    else:
        rs.add("Asked the trained quant model", "The quant model didn't respond in time, so the ranking uses price evidence only.")

    # Valuation: price history can't see it, so check P/E and earnings where the quote feed has them.
    extras = extras or {}
    pes = {s: _num(extras.get(s, {}).get("trailing_pe")) for s in metrics}
    pes = {s: v for s, v in pes.items() if v and v > 0}
    median_pe = sorted(pes.values())[len(pes) // 2] if len(pes) >= 5 else None
    loss_makers = [s for s in metrics if (_num(extras.get(s, {}).get("eps_ttm")) or 0) < 0]
    pricey = [s for s, v in pes.items() if median_pe and v >= 2.5 * median_pe]
    excluded = set(loss_makers) if risk == "low" else set()
    if pes or loss_makers:
        rs.add("Checked valuations",
               (f"P/E was available for {len(pes)} of {len(metrics)}; the shortlist median is {median_pe:.0f}. " if median_pe else
                f"P/E was available for only {len(pes)} of {len(metrics)}, too few to compare. ")
               + (f"{len(pricey)} priced at over 2.5x that median lose points ({risk} risk). " if pricey else "")
               + (f"{len(loss_makers)} {'are' if len(loss_makers) != 1 else 'is'} loss-making - "
                  + ("excluded for low risk." if risk == "low" else "marked down.") if loss_makers else ""))
    else:
        rs.add("Checked valuations", "The quote feed didn't include P/E for these stocks, so valuation couldn't be "
                                     "weighed - check it yourself before buying.")
    val_penalty = {"low": (0.08, 0.10), "medium": (0.05, 0.08), "high": (0.02, 0.02)}[risk]

    out = []
    for sym, m in metrics.items():
        if sym in excluded:
            continue
        score = sum(w * components[k].get(sym, 0.4) for k, w in weights.items())
        if sym in pricey:
            score -= val_penalty[0]
        if sym in loss_makers:
            score -= val_penalty[1]
        if q_rank:
            score = 0.75 * score + 0.25 * q_rank.get(sym, 0.5)
            score += {"high": 0.05, "medium": 0.02}.get(conviction.get(sym, "none"), 0.0)
        flags = []
        stretched = annual(m["ret"]) > 120 and risk != "high"
        if stretched:
            score -= 0.08
            flags.append(f"up {m['ret']:.0f}% in {period(lookback)} - a big run; stagger entries")
        if m["rsi"] is not None and m["rsi"] > 75:
            flags.append(f"RSI {m['rsi']:.0f}, short-term overbought")
        if m["trend"] == "downtrend":
            flags.append("in a downtrend right now")
        ex = extras.get(sym, {})
        out.append({"symbol": sym, "name": names.get(sym) or display_name(sym), "score": round(score, 4), **m,
                    "pe": pes.get(sym), "eps": _num(ex.get("eps_ttm")), "dividend_yield": _num(ex.get("dividend_yield_pct")),
                    "median_pe": median_pe,
                    "conviction": conviction.get(sym, "n/a") if proven else "n/a",
                    "model_reasons": q_rows.get(sym, {}).get("reasons", []) if proven else [], "flags": flags})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out


# ──────────────────────────────────────────────────────────────────────────
# Stage 3 - portfolio construction
# ──────────────────────────────────────────────────────────────────────────

def _correlation(a: list[float], b: list[float]) -> float | None:
    n = min(len(a), len(b))
    if n < 60:
        return None
    ra = [math.log(y / x) for x, y in zip(a[-n:], a[-n + 1:]) if x > 0 and y > 0]
    rb = [math.log(y / x) for x, y in zip(b[-n:], b[-n + 1:]) if x > 0 and y > 0]
    m = min(len(ra), len(rb))
    ra, rb = ra[-m:], rb[-m:]
    if m < 40:
        return None
    ma, mb = sum(ra) / m, sum(rb) / m
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else None


def diversify(ranked: list[dict], closes: dict[str, list[float]], count: int, rs: Reasoning) -> list[dict]:
    chosen: list[dict] = []
    skipped = []
    for row in ranked:
        if len(chosen) >= count:
            break
        clash = None
        for pick in chosen:
            corr = _correlation(closes.get(row["symbol"], []), closes.get(pick["symbol"], []))
            if corr is not None and corr > CORRELATION_LIMIT:
                clash = (pick["name"], corr)
                break
        if clash:
            skipped.append(f"{row['name']} (moves with {clash[0]}, correlation {clash[1]:.2f})")
            continue
        chosen.append(row)
    rs.add("Built a diversified list",
           f"Took the highest scores first, skipping any stock whose daily moves track an existing pick too closely "
           f"(correlation above {CORRELATION_LIMIT})"
           + (": skipped " + "; ".join(skipped[:4]) + "." if skipped else " - none needed skipping."))
    return chosen
