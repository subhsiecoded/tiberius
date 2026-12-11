from __future__ import annotations

import asyncio
import logging
import math
import statistics
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

from app.services import live_quotes
from app.services.advisor import insight, market_scan, market_state, technicals
from app.services.advisor.universes import display_name

logger = logging.getLogger("tiberius.advisor.horizons")

IST = timezone(timedelta(hours=5, minutes=30))
HORIZONS = {
    "intraday": {"label": "Intraday", "holding": "Same session - square off by 15:15 IST", "risk_pct": 0.5, "cap_pct": 25.0},
    "swing": {"label": "Swing", "holding": "3 to 15 trading days", "risk_pct": 1.0, "cap_pct": 20.0},
    "positional": {"label": "Positional", "holding": "1 to 6 months", "risk_pct": 1.25, "cap_pct": 15.0},
    "longterm": {"label": "Long term", "holding": "3 years or more", "risk_pct": None, "cap_pct": 12.0},
}
CACHE_TTL = {"intraday": 45, "swing": 20 * 60, "positional": 2 * 3600, "longterm": 6 * 3600}
CLOSED_TTL = {"intraday": 15 * 60}
_cache: dict[str, tuple[float, dict]] = {}
_locks: dict[str, asyncio.Lock] = {}


@dataclass
class Profile:
    capital: float = 100_000.0
    risk_pct: float | None = None
    appetite: str = "medium"
    max_positions: int = 5

    @classmethod
    def from_params(cls, capital=None, risk_pct=None, appetite=None, max_positions=None) -> "Profile":
        def num(v, lo, hi, default):
            try:
                x = float(v)
            except (TypeError, ValueError):
                return default
            return default if not math.isfinite(x) else min(hi, max(lo, x))
        app = (appetite or "medium").lower()
        return cls(capital=num(capital, 1_000, 1e10, 100_000.0),
                   risk_pct=num(risk_pct, 0.1, 5.0, None) if risk_pct not in (None, "") else None,
                   appetite=app if app in ("low", "medium", "high") else "medium",
                   max_positions=int(num(max_positions, 1, 20, 5)))


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _round_price(x: float) -> float:
    tick = 0.05 if x < 1000 else 0.1 if x < 5000 else 0.5
    return round(round(x / tick) * tick, 2)


def size_position(profile: Profile, horizon: str, entry: float, stop: float | None) -> dict:
    spec = HORIZONS[horizon]
    cap_value = profile.capital * spec["cap_pct"] / 100
    if stop is None or spec["risk_pct"] is None:
        qty = int(cap_value // entry) if entry > 0 else 0
        return {"qty": qty, "capital": round(qty * entry, 2), "risk_amount": None, "weight_pct": round(100 * qty * entry / profile.capital, 1)}
    risk_pct = profile.risk_pct if profile.risk_pct is not None else spec["risk_pct"] * {"low": 0.6, "medium": 1.0, "high": 1.5}[profile.appetite]
    per_share = abs(entry - stop)
    if per_share <= 0 or entry <= 0:
        return {"qty": 0, "capital": 0.0, "risk_amount": 0.0, "weight_pct": 0.0}
    by_risk = profile.capital * risk_pct / 100 / per_share
    qty = int(max(0, min(by_risk, cap_value / entry)))
    return {"qty": qty, "capital": round(qty * entry, 2), "risk_amount": round(qty * per_share, 2),
            "weight_pct": round(100 * qty * entry / profile.capital, 1), "risk_pct": round(risk_pct, 2)}


def finish_idea(idea: dict, profile: Profile, horizon: str) -> dict:
    entry, stop = idea["entry"], idea.get("stop")
    out = {**idea, **size_position(profile, horizon, entry, stop)}
    if stop is not None and idea.get("targets"):
        risk = abs(entry - stop)
        out["rr"] = round(abs(idea["targets"][-1] - entry) / risk, 1) if risk else None
    return out


def _rank(values: dict[str, float]) -> dict[str, float]:
    ordered = sorted(values, key=values.get)
    n = max(len(ordered) - 1, 1)
    return {s: i / n for i, s in enumerate(ordered)}


async def _bounded(coro, seconds: float, default=None):
    try:
        return await asyncio.wait_for(coro, timeout=seconds)
    except Exception as exc:
        logger.info("advisor step failed: %s", type(exc).__name__)
        return default


async def _universe_rows() -> tuple[list[dict], str]:
    snap = market_scan.load_trained_snapshot()
    if snap and snap.get("rows"):
        return snap["rows"], "nightly snapshot of the NSE"
    try:
        from app.services.india_screener import market_rows
        live = await asyncio.wait_for(market_rows("EQ"), timeout=25)
        rows = live.get("rows") or []
        for r in rows:
            if r.get("avg_turnover") is None and r.get("turnover"):
                r["avg_turnover"] = r["turnover"]
        if rows:
            return rows, "live NSE screen"
    except Exception as exc:
        logger.info("market rows unavailable: %s", type(exc).__name__)
    from app.services.market_board import constituents
    return [{"symbol": c["symbol"], "name": c.get("name"), "avg_turnover": 1e9} for c in constituents()], "Nifty 50"


def _liquid(rows: list[dict], n: int, min_turnover: float, min_price: float = 20) -> list[dict]:
    out = [r for r in rows if r.get("symbol", "").endswith(".NS") and (_f(r.get("avg_turnover")) or 0) >= min_turnover
           and (_f(r.get("ltp")) or min_price) >= min_price]
    out.sort(key=lambda r: -(_f(r.get("avg_turnover")) or 0))
    return out[:n]


def movers_from_state(state: dict | None, limit: int = 60) -> list[str]:
    out: list[str] = []
    for key in ("volume_shockers", "gainers", "losers", "breakouts_52w", "breakdowns_52w", "most_active"):
        for row in ((state or {}).get("leaders") or {}).get(key) or []:
            sym = row.get("symbol")
            if sym and sym.endswith(".NS") and sym not in out:
                out.append(sym)
    return out[:limit]


SHORT_SIZE = {"risk_on": 0.5, "constructive": 0.75, "mixed": 0.75, "cautious": 1.0, "risk_off": 1.0}
ALIGN_WEIGHT = {"intraday": 8, "swing": 6, "positional": 4, "longterm": 0}


def size_multiplier(state: dict | None, side: str) -> float:
    reg = (state or {}).get("regime") or {}
    key = reg.get("key") or "mixed"
    if reg.get("score") is None:
        return 1.0
    if side == "short":
        return SHORT_SIZE.get(key, 0.75)
    return float((reg.get("stance") or {}).get("size_multiplier") or 1.0)


def apply_market(ideas: list[dict], horizon: str, state: dict | None) -> list[dict]:
    if not state:
        return ideas
    reg = state.get("regime") or {}
    score = reg.get("score")
    bias = float((reg.get("stance") or {}).get("long_bias") or 0.0) if score is not None else 0.0
    groups = {g["industry"]: g for g in state.get("industries") or []}
    out = []
    for idea in ideas:
        i = dict(idea)
        reasons, risks = list(i.get("reasons") or []), list(i.get("risks") or [])
        sign = 1 if i.get("side", "long") == "long" else -1
        industry = i.get("industry") or market_state.industry_of(i.get("symbol", ""))
        tilt = 0.0
        if industry:
            i["industry"] = industry
            g = groups.get(industry)
            if g and horizon != "longterm":
                tilt = max(-8.0, min(8.0, 4 * g["strength"] * sign))
                if tilt >= 2:
                    reasons.append(f"Sector tailwind: {industry} {g['median_change_pct']:+.2f}% today, {g['pct_advancing']:.0f}% of its stocks up")
                elif tilt <= -2:
                    risks.append(f"Sector headwind: {industry} {g['median_change_pct']:+.2f}% today, {g['pct_advancing']:.0f}% of its stocks up")
        align = bias * sign * ALIGN_WEIGHT[horizon]
        if score is not None and align >= 3:
            reasons.append(f"With the market: {reg.get('label', 'mixed').lower()} tape ({score:+d}/100)")
        elif score is not None and align <= -3:
            risks.append(f"Against the market: the tape is {reg.get('label', 'mixed').lower()} ({score:+d}/100) - size is cut, or wait")
        if isinstance(i.get("confidence"), (int, float)):
            i["confidence"] = int(max(5, min(95, round(i["confidence"] + tilt + align))))
        i["market_fit"] = round(tilt + align, 1)
        i["reasons"], i["risks"] = reasons[:6], risks[:5]
        out.append(i)
    if horizon == "intraday":
        prefer_short = bias < -0.25
        out.sort(key=lambda i: ((i.get("side") == "short") != prefer_short, -(i.get("confidence") or 0)))
    elif horizon != "longterm":
        out.sort(key=lambda i: -(i.get("confidence") or 0))
    return out


def state_summary(state: dict | None, horizon: str) -> dict | None:
    if not state:
        return None
    reg = state.get("regime") or {}
    stance = reg.get("stance") or {}
    return {"label": reg.get("label"), "key": reg.get("key"), "score": reg.get("score"), "headline": reg.get("headline"),
            "components": reg.get("components") or [], "favour": stance.get("favour") or [], "avoid": stance.get("avoid") or [],
            "size_multiplier": stance.get("size_multiplier"), "playbook": (state.get("playbook") or {}).get(horizon),
            "narrative": state.get("narrative"), "as_of": state.get("as_of"), "coverage": state.get("coverage")}


def _session_label(session: str) -> str:
    return {"open": "Market open", "pre-open": "Pre-open", "closed": "Market closed"}[session]


def _minutes_since_open(now: datetime) -> float:
    start = now.replace(hour=9, minute=15, second=0, microsecond=0)
    return min(375.0, max(0.0, (now - start).total_seconds() / 60))


def expected_volume_fraction(minutes: float) -> float:
    return min(1.0, max(0.04, (minutes / 375) ** 0.75))


def vwap(bars: list[dict]) -> float | None:
    pv = sum(((b["high"] + b["low"] + b["close"]) / 3) * (b.get("volume") or 0) for b in bars)
    vol = sum(b.get("volume") or 0 for b in bars)
    return pv / vol if vol else None


def intraday_read(bars: list[dict]) -> dict | None:
    if len(bars) < 4:
        return None
    closes = [b["close"] for b in bars]
    opening = bars[:3]
    orh, orl = max(b["high"] for b in opening), min(b["low"] for b in opening)
    trs = [max(b["high"] - b["low"], abs(b["high"] - p["close"]), abs(b["low"] - p["close"])) for p, b in zip(bars, bars[1:])]
    atr = statistics.mean(trs[-14:]) if trs else bars[-1]["high"] - bars[-1]["low"]
    e9, e21 = technicals.ema(closes, 9)[-1], technicals.ema(closes, 21)[-1]
    return {"orh": orh, "orl": orl, "vwap": vwap(bars), "atr": atr, "ema9": e9, "ema21": e21,
            "day_high": max(b["high"] for b in bars), "day_low": min(b["low"] for b in bars),
            "last_bar_high": bars[-1]["high"], "last_bar_low": bars[-1]["low"], "bars": len(bars)}


def _today_bars(candles: list[dict], today) -> list[dict]:
    out = []
    for c in candles:
        try:
            ts = float(c["ts"]) if not isinstance(c["ts"], str) else datetime.fromisoformat(c["ts"].replace("Z", "+00:00")).timestamp()
        except (KeyError, ValueError, TypeError):
            continue
        if datetime.fromtimestamp(ts, IST).date() == today and all(_f(c.get(k)) for k in ("high", "low", "close")):
            out.append({"high": float(c["high"]), "low": float(c["low"]), "close": float(c["close"]),
                        "open": _f(c.get("open")) or float(c["close"]), "volume": _f(c.get("volume")) or 0, "ts": ts})
    return sorted(out, key=lambda b: b["ts"])


async def _bars_5m(symbol: str, today) -> list[dict]:
    from app.services.candle_history import get_candle_snapshot
    candles = await get_candle_snapshot(symbol, "5m", fresh_ttl=60)
    return _today_bars(candles, today)


def quote_metrics(q: dict, avg_volume: float | None, nifty_chg: float, minutes: float) -> dict | None:
    ltp, prev = _f(q.get("ltp")), _f(q.get("prev_close"))
    if not ltp or not prev:
        return None
    hi, lo, op = _f(q.get("high")) or ltp, _f(q.get("low")) or ltp, _f(q.get("open")) or prev
    chg = 100 * (ltp / prev - 1)
    rng = hi - lo
    pos = (ltp - lo) / rng if rng > 0 else 0.5
    avgp = _f(q.get("avg_price"))
    vol = _f(q.get("volume"))
    rvol = vol / (avg_volume * expected_volume_fraction(minutes)) if vol and avg_volume else None
    buy, sell = _f(q.get("total_buy_qty")), _f(q.get("total_sell_qty"))
    imbalance = (buy - sell) / (buy + sell) if buy and sell and buy + sell > 0 else 0.0
    upper, lower = _f(q.get("upper_circuit")), _f(q.get("lower_circuit"))
    near_circuit = bool((upper and ltp >= upper * 0.99) or (lower and ltp <= lower * 1.01))
    return {"ltp": ltp, "prev": prev, "open": op, "high": hi, "low": lo, "chg": chg, "gap": 100 * (op / prev - 1),
            "range_pos": pos, "vwap": avgp, "vs_vwap": 100 * (ltp / avgp - 1) if avgp else None, "rvol": rvol,
            "rs": chg - nifty_chg, "imbalance": imbalance, "near_circuit": near_circuit, "volume": vol}


def score_intraday(m: dict, side: str) -> float | None:
    sign = 1 if side == "long" else -1
    if m["near_circuit"] or abs(m["gap"]) > 8:
        return None
    rs, pos = sign * m["rs"], m["range_pos"] if side == "long" else 1 - m["range_pos"]
    if rs < 0.3 or pos < 0.55 or sign * m["chg"] < 0.4:
        return None
    if m["vs_vwap"] is not None and sign * m["vs_vwap"] < 0:
        return None
    rv = m["rvol"]
    rv_term = math.log(max(rv, 0.2)) if rv else 0.0
    return 0.4 * min(rs, 6) / 6 + 0.25 * max(-1.0, min(rv_term, 2)) / 2 + 0.2 * pos + 0.15 * sign * m["imbalance"]


def build_intraday_idea(symbol: str, side: str, m: dict, read: dict | None, nifty_chg: float, score: float) -> dict | None:
    sign = 1 if side == "long" else -1
    ltp = m["ltp"]
    reasons, risks = [], []
    if read:
        vw = read["vwap"] or m["vwap"] or ltp
        trend_ok = (read["ema9"] > read["ema21"]) if side == "long" else (read["ema9"] < read["ema21"])
        broke = ltp > read["orh"] if side == "long" else ltp < read["orl"]
        if broke and trend_ok:
            setup = "Opening-range breakout" if side == "long" else "Opening-range breakdown"
            trigger = max(read["orh"], read["last_bar_high"]) if side == "long" else min(read["orl"], read["last_bar_low"])
            entry = trigger + sign * max(0.0005 * ltp, 0.05)
        elif trend_ok and abs(ltp / vw - 1) < 0.004:
            setup = "VWAP pullback" if side == "long" else "VWAP rejection"
            entry = ltp
        elif trend_ok:
            setup = "Trend continuation"
            entry = (read["last_bar_high"] if side == "long" else read["last_bar_low"]) + sign * max(0.0005 * ltp, 0.05)
        else:
            return None
        atr = max(read["atr"], 0.0015 * ltp)
        structural = (max(vw, read["orl"]) if side == "long" else min(vw, read["orh"]))
        stop = entry - sign * max(1.5 * atr, abs(entry - structural) if sign * (entry - structural) > 0 else 1.5 * atr)
        stop_dist = abs(entry - stop)
        if stop_dist > 0.025 * entry:
            stop = entry - sign * 0.025 * entry
        reasons.append(f"{'Above' if side == 'long' else 'Below'} the opening range ({read['orl']:.2f}-{read['orh']:.2f}) "
                       f"and {'above' if side == 'long' else 'below'} VWAP ({vw:.2f})")
        reasons.append(f"5-minute trend {'up' if side == 'long' else 'down'} (EMA9 {read['ema9']:.2f} vs EMA21 {read['ema21']:.2f})")
    else:
        setup = "Day-high breakout" if side == "long" else "Day-low breakdown"
        entry = (m["high"] if side == "long" else m["low"]) + sign * max(0.0005 * ltp, 0.05)
        stop = entry - sign * max(0.5 * (m["high"] - m["low"]), 0.006 * entry)
        reasons.append(f"Trading in the {'top' if side == 'long' else 'bottom'} {int(100 * (m['range_pos'] if side == 'long' else 1 - m['range_pos']))}% of today's range")
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    targets = [_round_price(entry + sign * risk), _round_price(entry + sign * 2 * risk)]
    reasons.insert(0, f"{'Up' if m['chg'] > 0 else 'Down'} {abs(m['chg']):.2f}% vs Nifty {nifty_chg:+.2f}% "
                      f"(relative strength {m['rs']:+.2f} pts)")
    if m["rvol"]:
        reasons.append(f"Volume {m['rvol']:.1f}x normal for this time of day")
        if m["rvol"] < 1:
            risks.append("Volume is below normal - moves on thin volume fade more often")
    if abs(m["gap"]) > 3:
        risks.append(f"Opened with a {m['gap']:+.1f}% gap - gaps often partially fill")
    if sign * nifty_chg < -0.5:
        risks.append(f"Against the market: Nifty is {nifty_chg:+.2f}% today")
    risks.append("Exit by 15:15 IST whatever happens; intraday positions are auto-squared off around 15:20")
    confidence = int(max(20, min(85, 35 + 50 * score + (8 if (m["rvol"] or 0) > 1.5 else 0) - (10 if sign * nifty_chg < -0.5 else 0))))
    return {"symbol": symbol, "name": display_name(symbol), "side": side, "setup": setup, "entry": _round_price(entry),
            "entry_note": f"{'Buy above' if side == 'long' else 'Sell below'} {_round_price(entry):,.2f}" if setup != "VWAP pullback" and setup != "VWAP rejection" else f"{'Buy' if side == 'long' else 'Sell'} near {_round_price(entry):,.2f}",
            "stop": _round_price(stop), "targets": targets, "ltp": ltp, "change_pct": round(m["chg"], 2),
            "confidence": confidence, "score": round(score, 3), "reasons": reasons, "risks": risks,
            "time_exit": "15:15 IST", "metrics": {"rvol": round(m["rvol"], 2) if m["rvol"] else None, "vs_vwap_pct": round(m["vs_vwap"], 2) if m["vs_vwap"] is not None else None,
                                                    "range_position": round(m["range_pos"], 2), "gap_pct": round(m["gap"], 2)}}


def build_next_session_idea(symbol: str, m: dict, atr_pct: float | None) -> dict | None:
    if m["near_circuit"] or m["chg"] < 1.5 or m["range_pos"] < 0.85 or (m["rvol"] or 0) < 1.3:
        return None
    entry = _round_price(m["high"] * 1.001)
    day_range = m["high"] - m["low"]
    stop = _round_price(max(m["low"], entry - max(day_range * 0.6, (atr_pct or 2) / 100 * entry * 0.6)))
    risk = entry - stop
    if risk <= 0:
        return None
    return {"symbol": symbol, "name": display_name(symbol), "side": "long", "setup": "Strong close - continuation watch",
            "entry": entry, "entry_note": f"Next session: buy only above {entry:,.2f} after 09:30", "stop": stop,
            "targets": [_round_price(entry + risk), _round_price(entry + 2 * risk)], "ltp": m["ltp"], "change_pct": round(m["chg"], 2),
            "confidence": int(min(70, 30 + 10 * min(m["rvol"] or 1, 3) + 5 * min(m["chg"], 4))), "score": round(m["chg"] * (m["rvol"] or 1), 3),
            "reasons": [f"Closed {m['chg']:+.2f}% in the top {int(100 * (1 - m['range_pos'])) or 1}% of its range",
                        f"Volume {m['rvol']:.1f}x normal" if m["rvol"] else "Above-normal participation"],
            "risks": ["A gap-up open can run past the entry - skip it if it opens more than 2% above",
                      "Valid for the next session only"], "time_exit": "15:15 IST"}


async def scan_intraday(now: datetime | None = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    session = live_quotes.session(now)
    rows, source = await _universe_rows()
    universe = _liquid(rows, 500, 1e8)
    if len(universe) < 30:
        universe = _liquid(rows, 500, 2e7)
    avg_vol = {r["symbol"]: (_f(r.get("avg_turnover")) or 0) / (_f(r.get("ltp")) or 1) for r in universe}
    atr_pct = {r["symbol"]: (_f(r.get("volatility_pct")) or 30) / math.sqrt(252) for r in universe}
    symbols = [r["symbol"] for r in universe]
    state = await _bounded(market_state.snapshot(), 20)
    whole = (state or {}).get("coverage", {}).get("stocks") or 0
    for s in movers_from_state(state):
        if s not in avg_vol:
            symbols.append(s)
            avg_vol[s] = None
    quotes = await _bounded(live_quotes.get(symbols + ["^NSEI"]), 25, {}) or {}
    nifty = quotes.get("^NSEI") or {}
    nifty_chg = _f(nifty.get("change_pct")) or 0.0
    minutes = _minutes_since_open(now) if session == "open" else 375.0
    metrics = {}
    for s in symbols:
        q = quotes.get(s)
        if q:
            m = quote_metrics(q, avg_vol.get(s), nifty_chg, minutes)
            if m:
                metrics[s] = m
    up = sum(1 for m in metrics.values() if m["chg"] > 0)
    down = sum(1 for m in metrics.values() if m["chg"] < 0)
    market = {"nifty_change_pct": round(nifty_chg, 2), "nifty": _f(nifty.get("ltp")), "advancers": up, "decliners": down,
              "tone": "broad buying" if down and up / down >= 1.5 else "broad selling" if up and down / up >= 1.5 else "mixed"}
    method = [(f"Read all {whole:,} listed NSE stocks for breadth, sector strength and unusual volume, then " if whole else "")
              + f"scanned {len(metrics)} liquid stocks ({source} plus today's whole-market movers) on live exchange quotes",
              "Ranked on strength versus the Nifty, volume versus normal for this time of day, position in today's range, "
              "VWAP and order-book imbalance",
              "Read 5-minute charts of the leaders for the opening range, VWAP and short-term trend, then set entries, "
              "stops (1.5x 5-minute ATR or the structure) and targets at 1R and 2R"]
    ideas: list[dict] = []
    if session == "closed":
        for s, m in metrics.items():
            idea = build_next_session_idea(s, m, atr_pct.get(s))
            if idea:
                ideas.append(idea)
        ideas.sort(key=lambda i: -i["score"])
        method[0] = f"Scanned {len(metrics)} liquid NSE stocks on the last session's closing quotes"
        method[2] = "Picked strong closes on heavy volume as watch-list setups for the next session"
        return {"mode": "next_session", "market": market, "method": method, "ideas": ideas[:10], "session": session}
    if minutes < 15:
        method.append("The opening range is still forming in the first 15 minutes - treat these as early reads and wait for the trigger")
    longs = sorted(((s, sc) for s, m in metrics.items() if (sc := score_intraday(m, "long")) is not None), key=lambda x: -x[1])[:12]
    shorts = sorted(((s, sc) for s, m in metrics.items() if (sc := score_intraday(m, "short")) is not None), key=lambda x: -x[1])[:6]
    today = now.date()
    gate = asyncio.Semaphore(8)

    async def read_one(s):
        async with gate:
            bars = await _bounded(_bars_5m(s, today), 8, [])
            return s, intraday_read(bars) if bars else None
    reads = dict(await asyncio.gather(*(read_one(s) for s, _ in longs + shorts)))
    for side, group in (("long", longs), ("short", shorts)):
        for s, sc in group:
            try:
                idea = build_intraday_idea(s, side, metrics[s], reads.get(s), nifty_chg, sc)
            except (ValueError, ZeroDivisionError, KeyError, TypeError):
                idea = None
            if idea:
                ideas.append(idea)
    if nifty_chg < -0.75:
        ideas.sort(key=lambda i: (i["side"] != "short", -i["confidence"]))
    else:
        ideas.sort(key=lambda i: (i["side"] != "long", -i["confidence"]))
    return {"mode": "live", "market": market, "method": method, "ideas": ideas[:12], "session": session}


async def _daily_stats(symbols: list[str], budget: float = 40.0) -> dict[str, dict]:
    from app.services.advisor import engine
    trace: list[dict] = []
    return await engine._stats(symbols, trace, budget=budget, concurrency=8) or {}


async def _quant_scores(symbols: list[str], horizon_days: int, risk: str) -> dict:
    from app.services import ai_runtime
    result = await _bounded(ai_runtime.run_quant(symbols, universe="custom", horizon=horizon_days, risk=risk, top=5, ensemble=True), 30)
    if not result:
        return {"edge": False, "scores": {}}
    edge = (result.get("track_record") or {}).get("verdict") in ("edge", "weak_edge")
    return {"edge": edge, "scores": {r["symbol"]: r for r in result.get("ranking", [])}}


def swing_setup(st: dict) -> dict | None:
    t = st.get("_tech")
    if not t:
        return None
    price, atr = t["price"], t.get("atr14") or 0
    if not atr or t["bias"] == "bearish":
        return None
    rsi = t.get("rsi14") or 50
    sma20, sma50 = t.get("sma20"), t.get("sma50")
    vol_ratio = t.get("volume_vs_20d") or 1
    res = [x["level"] for x in t.get("resistance") or []]
    sup = [x["level"] for x in t.get("support") or []]
    near_high = price >= 0.97 * t["high_52w"]
    if near_high and vol_ratio >= 1.3 and rsi < 80:
        trigger = max(price, t["high_52w"])
        entry = trigger * 1.002
        stop = max(entry - 2 * atr, (sup[0] if sup else entry - 2.5 * atr))
        kind, why = "Breakout", f"At its 52-week high on {vol_ratio:.1f}x normal volume"
    elif t["bias"] == "bullish" and sma20 and sma50 and 38 <= rsi <= 58 and (abs(price / sma20 - 1) < 0.025 or abs(price / sma50 - 1) < 0.03):
        anchor = sma20 if abs(price / sma20 - 1) < 0.025 else sma50
        entry = price * 1.003
        stop = min(anchor * 0.975, entry - 1.5 * atr)
        kind, why = "Pullback in an uptrend", f"Uptrend pulling back to its {'20' if anchor == sma20 else '50'}-day average with RSI {rsi:.0f}"
    elif t.get("macd") and t["macd"]["state"] == "bullish crossover today" and sma50 and price > sma50:
        entry = price * 1.003
        stop = entry - 2 * atr
        kind, why = "Momentum turn", "MACD turned up today above the 50-day average"
    else:
        return None
    risk = entry - stop
    if risk <= 0 or risk > 0.1 * entry:
        return None
    above = [r for r in res if r > entry * 1.01]
    t1 = min(above[0], entry + 3 * risk) if above else entry + 1.5 * risk
    t1 = max(t1, entry + 1.2 * risk)
    t2 = entry + 2.5 * risk
    return {"setup": kind, "entry": _round_price(entry), "stop": _round_price(stop), "targets": [_round_price(t1), _round_price(t2)],
            "why": why, "rsi": rsi, "atr_pct": t.get("atr_pct"), "bias": t["bias"]}


def _ret(row: dict, k: str) -> float | None:
    if isinstance(row.get("returns"), dict):
        return _f(row["returns"].get(k))
    year = _f(row.get("fifty_two_week_change_pct"))
    if k == "1m":
        ltp, d50 = _f(row.get("ltp")), _f(row.get("fifty_day_average"))
        return 100 * (ltp / d50 - 1) if ltp and d50 else None
    scale = {"3m": 0.25, "6m": 0.5, "1y": 1.0}.get(k)
    return year * scale if year is not None and scale else None


async def scan_swing(appetite: str = "medium") -> dict:
    rows, source = await _universe_rows()
    pool = [r for r in _liquid(rows, 900, 5e7, 50) if r.get("trend") != "downtrend"]
    pre = {}
    for r in pool:
        r1m, r3m = _ret(r, "1m"), _ret(r, "3m")
        if r1m is None and r3m is None:
            continue
        hi = _f(r.get("fifty_two_week_high")) or 0
        ltp = _f(r.get("ltp")) or 0
        near = ltp / hi if hi else 0.8
        pre[r["symbol"]] = 0.45 * (r3m or 0) / 30 + 0.25 * (r1m or 0) / 10 + 0.3 * near
    shortlist = sorted(pre, key=pre.get, reverse=True)[:45]
    stats = await _daily_stats(shortlist)
    quant = await _quant_scores(list(stats)[:30], 10, appetite)
    candidates = []
    for s in shortlist:
        st = stats.get(s)
        setup = swing_setup(st) if st else None
        if not setup:
            continue
        q = quant["scores"].get(s) or {}
        q_score = _f(q.get("score")) or 0
        rr = (setup["targets"][-1] - setup["entry"]) / (setup["entry"] - setup["stop"])
        base = {"Breakout": 0.7, "Pullback in an uptrend": 0.65, "Momentum turn": 0.55}[setup["setup"]]
        score = base + 0.15 * pre.get(s, 0) + (0.25 * max(-1, min(1, q_score * 10)) if quant["edge"] else 0)
        reasons = [setup["why"], f"3-month return {_ret_or(st, '3m')}, 1-month {_ret_or(st, '1m')}"]
        if quant["edge"] and q:
            reasons.append(f"Trained 10-day model: {q.get('signal')} (expected {q.get('expected_return_pct', 0):+.1f}%)")
        risks = []
        if setup["rsi"] > 70:
            risks.append(f"RSI {setup['rsi']:.0f} - stretched; a pause or dip is common before follow-through")
        if (setup.get("atr_pct") or 0) > 3.5:
            risks.append(f"Volatile: moves about {setup['atr_pct']:.1f}% a day - size accordingly")
        risks.append("Exit if it closes below the stop, or after 15 trading days if the target hasn't come")
        candidates.append({"symbol": s, "name": display_name(s), "side": "long", "setup": setup["setup"], "entry": setup["entry"],
                           "entry_note": f"Buy above {setup['entry']:,.2f} (daily close or intraday)", "stop": setup["stop"],
                           "targets": setup["targets"], "ltp": st.get("last_close"), "change_pct": None,
                           "confidence": int(max(25, min(85, 40 + 40 * score - (10 if setup["rsi"] > 72 else 0)))),
                           "score": round(score, 3), "reasons": reasons, "risks": risks, "time_exit": "15 trading days",
                           "metrics": {"rsi": round(setup["rsi"], 1), "atr_pct": round(setup["atr_pct"], 2) if setup.get("atr_pct") else None, "rr": round(rr, 1)}})
    candidates.sort(key=lambda c: -c["score"])
    method = [f"Started from {len(pool)} liquid NSE stocks not in downtrends ({source})",
              f"Shortlisted {len(shortlist)} on 1- and 3-month strength and closeness to the 52-week high",
              "Read each daily chart for breakouts on volume, pullbacks to the 20/50-day average in uptrends and fresh MACD turns",
              "Stops at structure or 1.5-2x ATR, first target at the next resistance, second at 2.5R"
              + ("; the trained 10-day model's ranking adds to the score" if quant["edge"] else "")]
    return {"mode": "live", "method": method, "ideas": candidates[:10]}


def _ret_or(st: dict, k: str) -> str:
    v = (st.get("return_pct") or {}).get(k)
    return f"{v:+.1f}%" if v is not None else "n/a"


async def scan_positional(appetite: str = "medium") -> dict:
    rows, source = await _universe_rows()
    pool = _liquid(rows, 700, 1e8, 50)
    pre = {}
    for r in pool:
        r3, r6, r1y = _ret(r, "3m"), _ret(r, "6m"), _ret(r, "1y")
        ltp, d200 = _f(r.get("ltp")), _f(r.get("two_hundred_day_average"))
        if r6 is None or (ltp and d200 and ltp < d200):
            continue
        vol = _f(r.get("volatility_pct")) or 30
        pre[r["symbol"]] = (0.4 * (r6 or 0) + 0.35 * (r3 or 0) + 0.25 * (r1y or 0)) / max(vol, 12)
    shortlist = sorted(pre, key=pre.get, reverse=True)[:40]
    stats = await _daily_stats(shortlist)
    quant = await _quant_scores(list(stats)[:30], 20, appetite)
    picks = []
    for s in shortlist:
        st = stats.get(s)
        t = (st or {}).get("_tech")
        if not t or t["bias"] == "bearish":
            continue
        price = t["price"]
        atr = t.get("atr14") or price * 0.02
        sma50 = t.get("sma50") or price * 0.92
        stop = min(sma50 * 0.97, price - 3 * atr)
        if price - stop > 0.15 * price:
            stop = price * 0.87
        risk = price - stop
        q = quant["scores"].get(s) or {}
        qs = _f(q.get("score")) or 0
        score = pre[s] + (0.3 * max(-1, min(1, qs * 10)) if quant["edge"] else 0)
        reasons = [f"6-month return {_ret_or(st, '6m')}, 3-month {_ret_or(st, '3m')}, above its rising 200-day average",
                   f"Chart bias {t['bias']}" + (f"; {t['notes'][0]}" if t.get("notes") else "")]
        if quant["edge"] and q:
            reasons.append(f"Trained 20-day model: {q.get('signal')}")
        risks = ["Trail the stop up to just under the 50-day average as it rises",
                 "Momentum leadership rotates - review every two weeks"]
        if (t.get("rsi14") or 50) > 72:
            risks.insert(0, f"RSI {t['rsi14']:.0f}: extended - consider buying half now and half on a dip to the 20-day average")
        picks.append({"symbol": s, "name": display_name(s), "side": "long", "setup": "Relative-strength leader",
                      "entry": _round_price(price), "entry_note": f"Buy around {_round_price(price):,.2f}; add on dips to the 20-day average",
                      "stop": _round_price(stop), "targets": [_round_price(price + 2 * risk), _round_price(price + 3 * risk)],
                      "ltp": price, "change_pct": None, "confidence": int(max(30, min(85, 45 + 25 * math.tanh(score)))),
                      "score": round(score, 3), "reasons": reasons, "risks": risks, "time_exit": "6 months, review fortnightly",
                      "metrics": {"return_6m_pct": (st.get("return_pct") or {}).get("6m"), "volatility_pct": st.get("annualised_volatility_pct_1y")}})
    picks.sort(key=lambda p: -p["score"])
    picks = await _attach_fundamentals(picks[:12], strict=False)
    method = [f"Started from {len(pool)} liquid NSE stocks ({source}) and kept those above their 200-day average",
              f"Ranked on 3/6/12-month return per unit of volatility; read {len(stats)} charts in depth",
              "Checked fundamentals (earnings growth, debt) for the finalists",
              "Stops below the 50-day average or 3x ATR (max 13%), targets at 2R and 3R"
              + ("; the trained 20-day model adds to the score" if quant["edge"] else "")]
    return {"mode": "live", "method": method, "ideas": picks[:10]}


async def _attach_fundamentals(ideas: list[dict], strict: bool) -> list[dict]:
    from app.services import research_data
    gate = asyncio.Semaphore(6)

    async def one(idea):
        async with gate:
            prof = await _bounded(research_data.company_profile(idea["symbol"]), 8)
        if not prof:
            return idea
        g, b, p, v = (prof.get(k) or {} for k in ("growth", "balance_sheet", "profitability", "valuation"))
        eg, de, roe, pe = g.get("earnings_growth_pct"), b.get("debt_to_equity"), p.get("roe_pct"), v.get("trailing_pe")
        idea = {**idea, "fundamentals": {"roe_pct": roe, "debt_to_equity": de, "earnings_growth_pct": eg, "pe": pe,
                                         "sector": prof.get("sector")}}
        bits = []
        if roe is not None:
            bits.append(f"ROE {roe:.0f}%")
        if eg is not None:
            bits.append(f"earnings {eg:+.0f}% yoy")
        if de is not None:
            bits.append(f"debt/equity {de:.2f}")
        if pe:
            bits.append(f"P/E {pe:.0f}")
        if bits:
            idea["reasons"] = idea["reasons"] + ["Business: " + ", ".join(bits)]
        penalty = 0
        if eg is not None and eg < -10:
            penalty += 10
            idea["risks"] = ["Earnings are shrinking - the price trend may be ahead of the business"] + idea["risks"]
        if de is not None and de > 1.5 and not (prof.get("sector") or "").lower().startswith("financial"):
            penalty += 8
            idea["risks"] = [f"High debt (debt/equity {de:.1f})"] + idea["risks"]
        if strict and roe is not None and roe < 8:
            penalty += 10
        idea["confidence"] = max(20, idea["confidence"] - penalty)
        return idea
    return list(await asyncio.gather(*(one(i) for i in ideas)))


async def scan_longterm(appetite: str = "medium") -> dict:
    rows, source = await _universe_rows()
    capped = [r for r in rows if _f(r.get("market_cap"))]
    if len(capped) > 200:
        pool = sorted(capped, key=lambda r: -_f(r["market_cap"]))[: {"low": 100, "medium": 250, "high": 500}[appetite]]
        basis = "market cap"
    else:
        pool = _liquid(rows, {"low": 100, "medium": 250, "high": 500}[appetite], 1e8, 50)
        basis = "trading value"
    pre = {}
    for r in pool:
        r3y, r5y, r1y = _ret(r, "3y"), _ret(r, "5y"), _ret(r, "1y")
        dd, vol = _f(r.get("max_drawdown_pct")), _f(r.get("volatility_pct")) or 30
        if r3y is None and r1y is None:
            continue
        cagr3 = 100 * ((1 + r3y / 100) ** (1 / 3) - 1) if r3y is not None and r3y > -100 else (r1y or 0) * 0.7
        cagr5 = 100 * ((1 + r5y / 100) ** (1 / 5) - 1) if r5y is not None and r5y > -100 else cagr3
        consistency = 1.0 if (r1y or 0) > 0 and cagr3 > 0 and cagr5 > 0 else 0.5
        pre[r["symbol"]] = (0.45 * cagr5 + 0.35 * cagr3) / max(vol, 15) * consistency + 0.002 * (dd or -30)
    shortlist = sorted(pre, key=pre.get, reverse=True)[:30]
    stats = await _daily_stats(shortlist, budget=45)
    picks = []
    for s in shortlist:
        st = stats.get(s)
        if not st:
            continue
        price = st.get("last_close") or (st.get("_tech") or {}).get("price")
        if not price:
            continue
        r = st.get("return_pct") or {}
        cagr = lambda years, key: 100 * ((1 + r[key] / 100) ** (1 / years) - 1) if r.get(key) is not None and r[key] > -100 else None
        c3, c5 = cagr(3, "3y"), cagr(5, "5y")
        reasons = [f"Compounded {c5:.0f}% a year over 5 years" if c5 is not None else f"Compounded {c3:.0f}% a year over 3 years",
                   f"Volatility {st.get('annualised_volatility_pct_1y', 0):.0f}%, worst fall in the last year {st.get('max_drawdown_pct_1y', 0):.0f}%"]
        picks.append({"symbol": s, "name": display_name(s), "side": "long", "setup": "Quality compounder", "entry": _round_price(price),
                      "entry_note": "Accumulate in 3-6 monthly instalments (or a monthly SIP)", "stop": None, "targets": [],
                      "ltp": price, "change_pct": None, "confidence": int(max(30, min(85, 45 + 30 * math.tanh(pre[s] * 2)))),
                      "score": round(pre[s], 3), "reasons": reasons,
                      "risks": ["Review once a quarter on results; sell only if the business case breaks, not on price alone",
                                "Past compounding doesn't guarantee the next five years"],
                      "time_exit": "3+ years", "metrics": {"cagr_3y_pct": round(c3, 1) if c3 is not None else None,
                                                           "cagr_5y_pct": round(c5, 1) if c5 is not None else None}})
    picks.sort(key=lambda p: -p["score"])
    picks = await _attach_fundamentals(picks[:14], strict=True)
    picks.sort(key=lambda p: -p["confidence"])
    method = [f"Started from the {len(pool)} largest NSE companies by {basis} ({source})",
              "Ranked on 3- and 5-year compounding per unit of volatility, rewarding consistency and small drawdowns",
              "Checked return on equity, debt and earnings growth for the finalists and marked down weak businesses",
              "No stop-losses: long-term holdings are reviewed on the business, and spread across 8-12 names with an index fund as the core"]
    return {"mode": "live", "method": method, "ideas": picks[:10]}


SCANNERS = {"intraday": lambda appetite: scan_intraday(), "swing": scan_swing, "positional": scan_positional, "longterm": scan_longterm}


async def _scan_cached(horizon: str, appetite: str) -> dict:
    key = f"{horizon}:{appetite if horizon != 'intraday' else '-'}"
    session = live_quotes.session()
    ttl = CACHE_TTL[horizon] if session == "open" else CLOSED_TTL.get(horizon, CACHE_TTL[horizon])
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        try:
            result = await asyncio.wait_for(SCANNERS[horizon](appetite), timeout=85)
        except Exception as exc:
            logger.warning("advisor scan %s failed: %s", horizon, type(exc).__name__)
            if hit:
                return {**hit[1], "stale": True}
            result = {"mode": "unavailable", "method": [], "ideas": [],
                      "error": "The market scan couldn't complete just now. Try again in a minute."}
            return result
        result = {**result, "generated_at": time.time()}
        _cache[key] = (time.time(), result)
        return result


async def advise(horizon: str, profile: Profile) -> dict:
    if horizon not in HORIZONS:
        raise ValueError(f"horizon must be one of {', '.join(HORIZONS)}")
    raw, state = await asyncio.gather(_scan_cached(horizon, profile.appetite), _bounded(market_state.snapshot(), 20))
    spec = HORIZONS[horizon]
    session = live_quotes.session()
    base_risk = profile.risk_pct if profile.risk_pct is not None else (
        spec["risk_pct"] * {"low": 0.6, "medium": 1.0, "high": 1.5}[profile.appetite] if spec["risk_pct"] else None)
    ideas = []
    for idea in apply_market(raw.get("ideas") or [], horizon, state):
        mult = size_multiplier(state, idea.get("side", "long"))
        sized = replace(profile, risk_pct=round(base_risk * mult, 3)) if base_risk is not None and mult != 1.0 else profile
        done = finish_idea(idea, sized, horizon)
        if mult != 1.0:
            done["size_note"] = f"Risk per trade {'cut' if mult < 1 else 'kept'} to {mult:.0%} of normal for today's market"
        ideas.append(done)
    ideas = [i for i in ideas if i.get("qty", 0) > 0 or horizon == "longterm"]
    if horizon == "longterm" and ideas:
        satellite = {"low": 0.3, "medium": 0.45, "high": 0.6}[profile.appetite]
        picks = ideas[: max(3, min(profile.max_positions * 2, 10))]
        per = profile.capital * satellite / len(picks)
        for i in picks:
            qty = int(per // i["entry"]) if i["entry"] else 0
            i.update(qty=qty, capital=round(qty * i["entry"], 2), weight_pct=round(100 * qty * i["entry"] / profile.capital, 1))
        plan = {"core_index_pct": round(100 * (1 - satellite)), "stocks_pct": round(100 * satellite),
                "note": f"Put about {round(100 * (1 - satellite))}% in a Nifty 50 / Nifty 500 index fund as the core and spread "
                        f"{round(100 * satellite)}% across these stocks, bought in instalments."}
        ideas = picks
    else:
        plan = None
    factor = float((((state or {}).get("regime") or {}).get("stance") or {}).get("max_positions_factor") or 1.0)
    slots = max(1, min(profile.max_positions, round(profile.max_positions * factor)))
    budget_used = sum(i.get("capital") or 0 for i in ideas[:slots])
    risk_used = sum(i.get("risk_amount") or 0 for i in ideas[:slots])
    regime = None
    if horizon != "intraday" and not (state and (state.get("regime") or {}).get("score") is not None):
        rows, _ = await _universe_rows()
        regime = insight.market_regime(rows)
    summary = _summary(horizon, raw, ideas, replace(profile, max_positions=slots), regime)
    market_view = state_summary(state, horizon)
    regime_line = (market_view["headline"] if market_view and market_view.get("score") is not None
                   else insight.regime_sentence(regime) if regime else None)
    return {
        "horizon": horizon, "label": spec["label"], "holding": spec["holding"], "session": session,
        "session_label": _session_label(session), "mode": raw.get("mode"), "generated_at": raw.get("generated_at"),
        "stale": raw.get("stale", False), "error": raw.get("error"), "market": raw.get("market"),
        "regime": regime_line, "summary": summary, "market_state": market_view,
        "method": raw.get("method") or [], "ideas": ideas, "plan": plan,
        "profile": {"capital": profile.capital, "risk_pct": profile.risk_pct, "appetite": profile.appetite, "max_positions": profile.max_positions},
        "exposure": {"positions": min(len(ideas), slots), "capital": round(budget_used, 2), "risk": round(risk_used, 2),
                     "slots": slots, "slots_note": (f"Open at most {slots} of your {profile.max_positions} positions in this market"
                                                    if slots < profile.max_positions else None)},
        "disclaimer": "Research ideas generated from market data and tiberius's models, not personalised advice from a "
                      "SEBI-registered adviser. Markets can move against any setup; use the stops.",
    }


def _summary(horizon: str, raw: dict, ideas: list[dict], profile: Profile, regime: dict | None) -> str:
    if raw.get("error"):
        return raw["error"]
    if not ideas:
        if horizon == "intraday" and raw.get("mode") == "live":
            return "Nothing meets the bar right now - no clean intraday setup with strength, volume and trend lined up. Sitting out is a position."
        if horizon == "intraday":
            return "No strong closes worth carrying into the next session today."
        return "No stock clears every check right now. Waiting is fine - the scan refreshes through the day."
    top = ideas[0]
    if horizon == "intraday":
        m = raw.get("market") or {}
        if raw.get("mode") == "live":
            lead = f"Nifty {m.get('nifty_change_pct', 0):+.2f}% with {m.get('tone', 'mixed')} trade."
            return f"{lead} Best setup: {top['name']} - {top['setup'].lower()}, {top['entry_note'].lower()}, stop {top['stop']:,.2f}."
        return f"Market closed. Watch list for the next session: {', '.join(i['name'] for i in ideas[:4])}."
    if horizon == "longterm":
        return f"{len(ideas)} quality compounders to accumulate, led by {top['name']}. Build slowly around an index-fund core."
    return f"{len(ideas)} setups; strongest is {top['name']} ({top['setup'].lower()}). Take at most {profile.max_positions} at a time."


def markdown(result: dict) -> str:
    lines = [f"## {result['label']} ideas - {result['holding']}", result.get("summary") or ""]
    if result.get("regime"):
        lines.append(f"_{result['regime']}_")
    mv = result.get("market_state") or {}
    if mv.get("playbook"):
        lines.append(f"**Playbook for this market:** {mv['playbook']}"
                     + (f" Favour {', '.join(mv['favour'])}." if mv.get("favour") else "")
                     + (f" Avoid {', '.join(mv['avoid'])}." if mv.get("avoid") else ""))
    if (result.get("exposure") or {}).get("slots_note"):
        lines.append(result["exposure"]["slots_note"] + ".")
    rows = []
    for i in result.get("ideas") or []:
        tgt = " / ".join(f"{t:,.2f}" for t in i.get("targets") or []) or "-"
        rows.append(f"| **{i['name']}** | {'Long' if i['side'] == 'long' else 'Short'} - {i['setup']} | {i['entry_note']} | "
                    f"{i['stop']:,.2f} | {tgt} | {i.get('rr') or '-'} | {i.get('qty') or '-'} | {i['confidence']}% |"
                    if i.get("stop") is not None else
                    f"| **{i['name']}** | {i['setup']} | {i['entry_note']} | - | - | - | {i.get('qty') or '-'} | {i['confidence']}% |")
    if rows:
        lines.append("| Stock | Setup | Entry | Stop | Targets | R:R | Qty | Confidence |\n|---|---|---|---|---|---|---|---|\n" + "\n".join(rows))
        why = [f"- **{i['name']}:** " + "; ".join(i["reasons"][:3]) + (f". _Risk: {i['risks'][0]}_" if i.get("risks") else "")
               for i in (result.get("ideas") or [])[:5]]
        lines.append("## Why\n" + "\n".join(why))
    if result.get("plan"):
        lines.append(result["plan"]["note"])
    p = result["profile"]
    lines.append(f"_Sized for ₹{p['capital']:,.0f} capital"
                 + (f", risking {p['risk_pct']}% per trade" if p.get("risk_pct") else "") + f", {p['appetite']} risk. "
                 "Set your own capital and risk in the Advisor tab._")
    lines.append("## How I scanned\n" + "\n".join(f"- {m}" for m in result.get("method") or []))
    lines.append(f"_{result['disclaimer']}_")
    return "\n\n".join(x for x in lines if x)
