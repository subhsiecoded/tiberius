from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import statistics
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.services import live_quotes, market_data

logger = logging.getLogger("tiberius.market_state")
IST = timezone(timedelta(hours=5, minutes=30))

OPEN_TTL = 20.0
CLOSED_TTL = 300.0
INDEX_TTL = 24 * 3600
CHAIN_TTL = 180.0
FLOWS_TTL = 1800.0
GLOBAL_TTL = 60.0
NEWS_TTL = 600.0
MIN_LIQUID_TURNOVER = 5e7
LEADER_TURNOVER = 1e8

NIFTY500_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
FLOWS_URL = "https://www.nseindia.com/api/fiidiiTradeReact"
GLOBAL_CUES = [
    ("S&P 500 futures", "ES=F", "us"), ("Nasdaq futures", "NQ=F", "us"), ("S&P 500", "^GSPC", "us"),
    ("Nasdaq", "^IXIC", "us"), ("Dow Jones", "^DJI", "us"), ("Nikkei 225", "^N225", "asia"),
    ("Hang Seng", "^HSI", "asia"), ("Shanghai", "000001.SS", "asia"), ("FTSE 100", "^FTSE", "europe"),
    ("DAX", "^GDAXI", "europe"), ("US 10Y yield", "^TNX", "rates"), ("Dollar index", "DX-Y.NYB", "fx"),
    ("USD/INR", "USDINR=X", "fx"), ("Brent crude", "BZ=F", "commodity"), ("Gold", "GC=F", "commodity"),
    ("Bitcoin", "BTC-USD", "crypto"),
]
WEIGHTS = {"trend": 0.20, "breadth": 0.20, "appetite": 0.15, "volatility": 0.15, "positioning": 0.10, "flows": 0.10,
           "global": 0.10}
COMPONENT_LABELS = {"trend": "Trend", "breadth": "Breadth", "appetite": "Risk appetite", "volatility": "Volatility",
                    "positioning": "Options positioning", "flows": "Institutional flows", "global": "Global cues"}

_state: dict = {"at": 0.0, "value": None, "task": None}
_lock = asyncio.Lock()
_aux: dict[str, tuple[float, object]] = {}


def _f(value) -> float | None:
    try:
        number = float(str(value).replace(",", "")) if isinstance(value, str) else float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _clip(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _median(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 2) if values else None


def _aux_get(key: str, ttl: float):
    hit = _aux.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    return None


def _aux_put(key: str, value):
    _aux[key] = (time.time(), value)
    return value


def _aux_stale(key: str):
    hit = _aux.get(key)
    return hit[1] if hit else None


async def _bounded(coro, seconds: float, default=None):
    try:
        return await asyncio.wait_for(coro, timeout=seconds)
    except Exception as exc:
        logger.info("market state step failed: %s", type(exc).__name__)
        return default


def session_now(now: datetime | None = None) -> str:
    return live_quotes.session(now)


def ttl_for(session: str) -> float:
    return OPEN_TTL if session in ("open", "pre-open") else CLOSED_TTL


def parse_index_csv(text: str) -> dict[str, dict]:
    members: dict[str, dict] = {}
    for row in csv.DictReader(io.StringIO(text)):
        symbol = (row.get("Symbol") or "").strip().upper()
        if not symbol or not symbol.replace("-", "").replace("&", "").isalnum():
            continue
        members[f"{symbol}.NS"] = {"name": (row.get("Company Name") or symbol).strip(),
                                    "industry": (row.get("Industry") or "Other").strip() or "Other"}
    return members


async def index_members() -> dict[str, dict]:
    if (hit := _aux_get("nifty500", INDEX_TTL)) is not None:
        return hit
    from app.services.nse_universe import _HEADERS as NSE_HEADERS
    try:
        async with httpx.AsyncClient(timeout=10.0, headers=NSE_HEADERS, follow_redirects=True) as client:
            response = await client.get(NIFTY500_URL)
            response.raise_for_status()
        members = parse_index_csv(response.text)
        if len(members) >= 300:
            return _aux_put("nifty500", members)
    except (httpx.HTTPError, ValueError, csv.Error) as exc:
        logger.info("Nifty 500 list unavailable: %s", type(exc).__name__)
    stale = _aux_stale("nifty500")
    if stale:
        return stale
    from app.services.market_board import constituents
    return {c["symbol"]: {"name": c.get("name") or c["symbol"], "industry": c.get("industry") or "Other"} for c in constituents()}


def parse_flows(payload) -> dict | None:
    rows = payload if isinstance(payload, list) else (payload or {}).get("data") or []
    out: dict = {}
    for row in rows:
        category = str(row.get("category") or "").upper()
        key = "fii" if "FII" in category or "FPI" in category else "dii" if "DII" in category else None
        if not key:
            continue
        out[key] = {"buy_cr": _f(row.get("buyValue")), "sell_cr": _f(row.get("sellValue")), "net_cr": _f(row.get("netValue"))}
        out["date"] = row.get("date")
    return out if ("fii" in out or "dii" in out) else None


async def institutional_flows() -> dict | None:
    if (hit := _aux_get("flows", FLOWS_TTL)) is not None:
        return hit
    from app.services.research_data import UA
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True,
                                     headers={**UA, "Referer": "https://www.nseindia.com/reports/fii-dii"}) as client:
            await client.get("https://www.nseindia.com/reports/fii-dii")
            response = await client.get(FLOWS_URL)
            response.raise_for_status()
            flows = parse_flows(response.json())
        if flows:
            return _aux_put("flows", flows)
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("institutional flows unavailable: %s", type(exc).__name__)
    return _aux_stale("flows")


async def derivatives() -> dict | None:
    if (hit := _aux_get("chains", CHAIN_TTL)) is not None:
        return hit
    from app.services.research_data import option_chain

    async def one(name: str):
        chain = await _bounded(option_chain(name), 12)
        if not chain:
            return None
        return {k: chain.get(k) for k in ("expiry", "spot", "days_to_expiry", "pcr_oi", "positioning", "max_pain",
                                          "atm_iv_pct", "expected_range_1sd", "resistance_call_oi", "support_put_oi")}
    nifty, bank = await asyncio.gather(one("NIFTY"), one("BANKNIFTY"))
    value = {"nifty": nifty, "bank_nifty": bank} if (nifty or bank) else None
    if value:
        return _aux_put("chains", value)
    return _aux_stale("chains")


async def global_cues() -> list[dict]:
    if (hit := _aux_get("global", GLOBAL_TTL)) is not None:
        return hit
    quotes = await _bounded(market_data.get_quotes([s for _, s, _ in GLOBAL_CUES]), 10, {}) or {}
    rows = []
    for label, symbol, group in GLOBAL_CUES:
        q = quotes.get(symbol)
        if q and _f(q.get("ltp")):
            rows.append({"label": label, "symbol": symbol, "group": group, "ltp": _f(q.get("ltp")),
                         "change_pct": round(_f(q.get("change_pct")) or 0.0, 2)})
    if rows:
        return _aux_put("global", rows)
    return _aux_stale("global") or []


async def headlines() -> list[dict]:
    if (hit := _aux_get("news", NEWS_TTL)) is not None:
        return hit
    from app.services.research_data import news_headlines
    items = await _bounded(news_headlines("Sensex Nifty stock market today", 6), 8, None)
    if items:
        return _aux_put("news", [{"title": i.get("title"), "source": i.get("source"), "url": i.get("url"),
                                   "published": i.get("published")} for i in items[:6]])
    return _aux_stale("news") or []


def overlay_live(rows: list[dict], live: dict[str, dict]) -> int:
    count = 0
    for r in rows:
        q = live.get(r.get("symbol"))
        if not q or not _f(q.get("ltp")):
            continue
        r["ltp"] = _f(q["ltp"])
        if _f(q.get("change_pct")) is not None:
            r["change_pct"] = _f(q["change_pct"])
        if _f(q.get("volume")):
            r["volume"] = int(_f(q["volume"]))
            r["turnover"] = round(r["ltp"] * r["volume"], 2)
            avg = _f(r.get("average_volume"))
            if avg:
                r["relative_volume"] = round(r["volume"] / avg, 2)
        for src, dst in (("high", "day_high"), ("low", "day_low")):
            if _f(q.get(src)):
                r[dst] = _f(q[src])
        r["live"] = q.get("feed") == "exchange"
        count += 1
    return count


def size_buckets(rows: list[dict]) -> dict[str, str]:
    ranked = sorted((r for r in rows if _f(r.get("market_cap"))), key=lambda r: -_f(r["market_cap"]))
    out = {}
    for i, r in enumerate(ranked):
        out[r["symbol"]] = "large" if i < 100 else "mid" if i < 250 else "small" if i < 500 else "micro"
    return out


def breadth_stats(rows: list[dict]) -> dict:
    changes = [_f(r.get("change_pct")) for r in rows]
    changes = [c for c in changes if c is not None]
    adv = sum(c > 0 for c in changes)
    dec = sum(c < 0 for c in changes)
    highs = sum(1 for r in rows if _f(r.get("fifty_two_week_high")) and _f(r.get("ltp"))
                and _f(r["ltp"]) >= 0.995 * _f(r["fifty_two_week_high"]))
    lows = sum(1 for r in rows if _f(r.get("fifty_two_week_low")) and _f(r.get("ltp"))
               and _f(r["ltp"]) <= 1.005 * _f(r["fifty_two_week_low"]))

    def pct_above(key: str) -> float | None:
        pairs = [(_f(r.get("ltp")), _f(r.get(key))) for r in rows]
        pairs = [(p, a) for p, a in pairs if p and a]
        return round(100 * sum(p > a for p, a in pairs) / len(pairs), 1) if len(pairs) >= 30 else None
    surge = [r for r in rows if (_f(r.get("relative_volume")) or 0) >= 2 and (_f(r.get("turnover")) or 0) >= 2e7]
    return {
        "total": len(changes), "advancers": adv, "decliners": dec, "unchanged": len(changes) - adv - dec,
        "ad_ratio": round(adv / dec, 2) if dec else None,
        "pct_advancing": round(100 * adv / len(changes), 1) if changes else None,
        "up_3pct": sum(c >= 3 for c in changes), "down_3pct": sum(c <= -3 for c in changes),
        "new_52w_highs": highs, "new_52w_lows": lows,
        "pct_above_50dma": pct_above("fifty_day_average"), "pct_above_200dma": pct_above("two_hundred_day_average"),
        "median_change_pct": _median(changes),
        "volume_surges_up": sum(1 for r in surge if (_f(r.get("change_pct")) or 0) > 0),
        "volume_surges_down": sum(1 for r in surge if (_f(r.get("change_pct")) or 0) < 0),
        "turnover_cr": round(sum(_f(r.get("turnover")) or 0 for r in rows) / 1e7),
    }


def segment_stats(rows: list[dict], buckets: dict[str, str]) -> list[dict]:
    groups: dict[str, list[float]] = {}
    for r in rows:
        bucket = buckets.get(r.get("symbol"))
        c = _f(r.get("change_pct"))
        if bucket and c is not None:
            groups.setdefault(bucket, []).append(c)
    labels = {"large": "Large caps (top 100)", "mid": "Mid caps (101-250)", "small": "Small caps (251-500)",
              "micro": "Micro caps (beyond 500)"}
    out = []
    for key in ("large", "mid", "small", "micro"):
        values = groups.get(key) or []
        if len(values) >= 10:
            out.append({"segment": key, "label": labels[key], "count": len(values), "median_change_pct": _median(values),
                        "pct_advancing": round(100 * sum(v > 0 for v in values) / len(values), 1)})
    return out


def industry_stats(rows: list[dict], members: dict[str, dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        info = members.get(r.get("symbol"))
        if info and _f(r.get("change_pct")) is not None:
            groups.setdefault(info["industry"], []).append(r)
    out = []
    for industry, items in groups.items():
        if len(items) < 3:
            continue
        changes = [_f(i["change_pct"]) for i in items]
        leaders = sorted(items, key=lambda i: -_f(i["change_pct"]))
        out.append({
            "industry": industry, "count": len(items), "median_change_pct": _median(changes),
            "pct_advancing": round(100 * sum(c > 0 for c in changes) / len(changes), 1),
            "turnover_cr": round(sum(_f(i.get("turnover")) or 0 for i in items) / 1e7),
            "leaders": [{"symbol": i["symbol"], "name": members[i["symbol"]]["name"], "change_pct": round(_f(i["change_pct"]), 2)}
                        for i in leaders[:2]],
            "laggards": [{"symbol": i["symbol"], "name": members[i["symbol"]]["name"], "change_pct": round(_f(i["change_pct"]), 2)}
                         for i in leaders[-2:][::-1]],
        })
    for g in out:
        g["strength"] = round((g["median_change_pct"] or 0) + (g["pct_advancing"] - 50) / 25, 2)
    out.sort(key=lambda g: -g["strength"])
    return out


def _brief_row(r: dict, members: dict[str, dict]) -> dict:
    info = members.get(r["symbol"]) or {}
    return {"symbol": r["symbol"], "name": info.get("name") or r.get("name") or r["symbol"].removesuffix(".NS"),
            "industry": info.get("industry"), "ltp": _f(r.get("ltp")), "change_pct": round(_f(r.get("change_pct")) or 0, 2),
            "turnover_cr": round((_f(r.get("turnover")) or 0) / 1e7, 1),
            "relative_volume": _f(r.get("relative_volume"))}


def leaders(rows: list[dict], members: dict[str, dict]) -> dict:
    liquid = [r for r in rows if (_f(r.get("turnover")) or 0) >= LEADER_TURNOVER and (_f(r.get("ltp")) or 0) >= 20]
    by_change = sorted(liquid, key=lambda r: -(_f(r.get("change_pct")) or 0))
    shockers = sorted((r for r in liquid if (_f(r.get("relative_volume")) or 0) >= 2.5),
                      key=lambda r: -(_f(r.get("relative_volume")) or 0))
    breakouts = sorted((r for r in liquid if _f(r.get("fifty_two_week_high")) and _f(r["ltp"]) >= 0.995 * _f(r["fifty_two_week_high"])
                        and (_f(r.get("change_pct")) or 0) > 0), key=lambda r: -(_f(r.get("turnover")) or 0))
    breakdowns = sorted((r for r in liquid if _f(r.get("fifty_two_week_low")) and _f(r["ltp"]) <= 1.005 * _f(r["fifty_two_week_low"])
                         and (_f(r.get("change_pct")) or 0) < 0), key=lambda r: -(_f(r.get("turnover")) or 0))
    row = lambda items: [_brief_row(r, members) for r in items[:8]]
    return {"gainers": row(by_change), "losers": row(by_change[::-1]),
            "most_active": row(sorted(liquid, key=lambda r: -(_f(r.get("turnover")) or 0))),
            "volume_shockers": row(shockers), "breakouts_52w": row(breakouts), "breakdowns_52w": row(breakdowns)}


def _headline_map(board: dict | None) -> dict[str, dict]:
    return {r["label"]: r for r in ((board or {}).get("headline") or []) if r}


def score_components(state: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    idx = {i["label"]: i for i in state.get("indices") or []}
    b = state.get("breadth") or {}
    nifty = idx.get("Nifty 50")
    trend_parts = []
    if nifty and nifty.get("change_pct") is not None:
        trend_parts.append((0.4, _clip(nifty["change_pct"] / 1.0)))
    if b.get("pct_above_200dma") is not None:
        trend_parts.append((0.35, _clip((b["pct_above_200dma"] - 50) / 25)))
    if b.get("pct_above_50dma") is not None:
        trend_parts.append((0.25, _clip((b["pct_above_50dma"] - 50) / 25)))
    if trend_parts:
        score = sum(w * s for w, s in trend_parts) / sum(w for w, _ in trend_parts)
        bits = []
        if nifty and nifty.get("change_pct") is not None:
            bits.append(f"Nifty {nifty['change_pct']:+.2f}% today")
        if b.get("pct_above_200dma") is not None:
            bits.append(f"{b['pct_above_200dma']:.0f}% of stocks above their 200-day average")
        out["trend"] = {"score": score, "note": ", ".join(bits)}
    if b.get("advancers") is not None and b.get("decliners") is not None and b.get("total", 0) >= 50:
        ratio = (b["advancers"] + 1) / (b["decliners"] + 1)
        score = _clip(math.log(ratio) / math.log(2.5))
        hl = b.get("new_52w_highs", 0) - b.get("new_52w_lows", 0)
        out["breadth"] = {"score": score, "note": f"{b['advancers']:,} up vs {b['decliners']:,} down across {b['total']:,} NSE stocks"
                          + (f"; {b['new_52w_highs']} at 52-week highs, {b['new_52w_lows']} at lows" if hl or b.get("new_52w_highs") else "")}
    seg = {s["segment"]: s for s in state.get("segments") or []}
    if "large" in seg and ("small" in seg or "mid" in seg):
        small = seg.get("small") or seg["mid"]
        spread = (small["median_change_pct"] or 0) - (seg["large"]["median_change_pct"] or 0)
        highs, lows = b.get("new_52w_highs", 0), b.get("new_52w_lows", 0)
        hl = (highs - lows) / (highs + lows) if highs + lows >= 5 else 0
        score = _clip(0.7 * _clip(spread / 1.0) + 0.3 * hl)
        out["appetite"] = {"score": score, "note": f"small caps {small['median_change_pct']:+.2f}% vs large caps "
                                                   f"{seg['large']['median_change_pct']:+.2f}% (median)"}
    vix = idx.get("India VIX")
    if vix and vix.get("ltp"):
        level = _clip((15.5 - vix["ltp"]) / 5)
        jump = _clip(-(vix.get("change_pct") or 0) / 8)
        out["volatility"] = {"score": _clip(0.7 * level + 0.3 * jump),
                             "note": f"India VIX {vix['ltp']:.2f} ({vix.get('change_pct') or 0:+.1f}%)"}
    chain = ((state.get("derivatives") or {}).get("nifty") or {})
    if chain.get("pcr_oi") is not None:
        pcr = chain["pcr_oi"]
        score = _clip((pcr - 0.95) / 0.4)
        if pcr > 1.6:
            score = 0.3
        out["positioning"] = {"score": score, "note": f"Nifty put-call ratio {pcr:.2f}"
                              + (f", max pain {chain['max_pain']:,.0f}" if chain.get("max_pain") else "")}
    flows = state.get("flows") or {}
    fii = (flows.get("fii") or {}).get("net_cr")
    dii = (flows.get("dii") or {}).get("net_cr")
    if fii is not None or dii is not None:
        net = (fii or 0) + 0.5 * (dii or 0)
        out["flows"] = {"score": _clip(net / 3000), "note": " / ".join(
            p for p in ((f"FII {fii:+,.0f} cr" if fii is not None else None), (f"DII {dii:+,.0f} cr" if dii is not None else None)) if p)
            + (f" ({flows.get('date')})" if flows.get("date") else "")}
    g = {r["symbol"]: r for r in state.get("global") or []}
    gparts = []
    us = g.get("ES=F") or g.get("^GSPC")
    if us:
        gparts.append((0.45, _clip(us["change_pct"] / 1.0), f"US {us['change_pct']:+.2f}%"))
    asia = [g[s]["change_pct"] for s in ("^N225", "^HSI") if s in g]
    if asia:
        avg = sum(asia) / len(asia)
        gparts.append((0.3, _clip(avg / 1.5), f"Asia {avg:+.2f}%"))
    crude = g.get("BZ=F")
    if crude:
        gparts.append((0.15, _clip(-crude["change_pct"] / 3), f"Brent {crude['change_pct']:+.2f}%"))
    inr = g.get("USDINR=X")
    if inr:
        gparts.append((0.1, _clip(-inr["change_pct"] / 0.5), f"USD/INR {inr['change_pct']:+.2f}%"))
    if gparts:
        out["global"] = {"score": sum(w * s for w, s, _ in gparts) / sum(w for w, _, _ in gparts),
                         "note": ", ".join(n for _, _, n in gparts)}
    return out


REGIMES = [(45, "Risk-on", "risk_on"), (15, "Constructive", "constructive"), (-15, "Mixed", "mixed"),
           (-45, "Cautious", "cautious"), (-101, "Risk-off", "risk_off")]
STANCE = {
    "risk_on": {"size_multiplier": 1.0, "long_bias": 1.0, "max_positions_factor": 1.0},
    "constructive": {"size_multiplier": 1.0, "long_bias": 0.6, "max_positions_factor": 1.0},
    "mixed": {"size_multiplier": 0.75, "long_bias": 0.0, "max_positions_factor": 0.8},
    "cautious": {"size_multiplier": 0.5, "long_bias": -0.5, "max_positions_factor": 0.6},
    "risk_off": {"size_multiplier": 0.35, "long_bias": -1.0, "max_positions_factor": 0.4},
}


def regime(state: dict) -> dict:
    comps = score_components(state)
    if not comps:
        return {"score": None, "label": "Unclear", "key": "mixed", "components": [], "coverage": 0.0,
                "stance": STANCE["mixed"], "headline": "Not enough live data to read the market right now."}
    weight = sum(WEIGHTS[k] for k in comps)
    score = round(100 * sum(WEIGHTS[k] * c["score"] for k, c in comps.items()) / weight)
    label, key = next((lbl, k) for floor, lbl, k in REGIMES if score >= floor)
    components = [{"key": k, "label": COMPONENT_LABELS[k], "score": round(100 * c["score"]), "note": c["note"]}
                  for k, c in sorted(comps.items(), key=lambda kv: -WEIGHTS[kv[0]])]
    stance = dict(STANCE[key])
    industries = state.get("industries") or []
    lead, lag = split_industries(state, 3)
    stance["favour"] = [g["industry"] for g in lead if g["strength"] > 0]
    stance["avoid"] = [g["industry"] for g in lag if g["strength"] < 0]
    best = max(components, key=lambda c: c["score"])
    worst = min(components, key=lambda c: c["score"])
    headline = f"{label} ({score:+d}/100)."
    if best["score"] > 20:
        headline += f" Support: {best['note']}."
    if worst["score"] < -20:
        headline += f" Drag: {worst['note']}."
    return {"score": score, "label": label, "key": key, "components": components,
            "coverage": round(weight / sum(WEIGHTS.values()), 2), "stance": stance, "headline": headline}


def playbook(state: dict) -> dict:
    r = state.get("regime") or {}
    key = r.get("key", "mixed")
    favour = ", ".join((r.get("stance") or {}).get("favour") or []) or "the strongest sectors"
    avoid = ", ".join((r.get("stance") or {}).get("avoid") or [])
    session = state.get("session")
    vix = next((i for i in state.get("indices") or [] if i["label"] == "India VIX"), None)
    wide = vix and (vix.get("ltp") or 0) >= 18
    intraday = {
        "risk_on": f"Trade with the trend: buy breakouts and VWAP pullbacks in {favour}; normal size.",
        "constructive": f"Lean long on pullbacks in {favour}; take quick profits on gap-ups.",
        "mixed": "Stock-specific day: fewer trades, smaller size, only the cleanest setups on heavy volume.",
        "cautious": "Defensive: cut size, prefer short setups in weak sectors and long only clear leaders.",
        "risk_off": "Capital protection first: mostly short setups or sit out; no averaging down.",
    }[key]
    if wide:
        intraday += " Volatility is high - widen stops and halve the size."
    swing = {
        "risk_on": "Hold winners, add on pullbacks to the 20-day average; breakouts are working.",
        "constructive": "Selective buying of leaders near support; keep stops at the last swing low.",
        "mixed": "Hold only the strongest names; book partial profits into strength.",
        "cautious": "Raise cash, tighten stops, avoid fresh breakouts - many are failing.",
        "risk_off": "Mostly cash; wait for breadth to turn before new swing trades.",
    }[key]
    longterm = {
        "risk_on": "Keep SIPs running; don't chase - stagger lump sums over 3-6 months.",
        "constructive": "Steady accumulation of quality via SIPs; normal allocation.",
        "mixed": "Continue SIPs; deploy lump sums in instalments.",
        "cautious": "Continue SIPs; corrections are where long-term returns are built - buy quality in tranches.",
        "risk_off": "Don't stop SIPs; add to quality and index funds in small tranches on deep falls.",
    }[key]
    if avoid:
        swing += f" Avoid {avoid} for now."
    if session == "closed":
        intraday = "Market closed. " + intraday.replace("normal size", "plan for the next session")
    return {"intraday": intraday, "swing": swing, "positional": swing, "longterm": longterm}


def narrative(state: dict) -> str:
    idx = {i["label"]: i for i in state.get("indices") or []}
    parts = []
    n = idx.get("Nifty 50")
    if n and n.get("change_pct") is not None:
        parts.append(f"Nifty {n['ltp']:,.2f} ({n['change_pct']:+.2f}%)")
    bn = idx.get("Nifty Bank")
    if bn and bn.get("change_pct") is not None:
        parts.append(f"Bank Nifty {bn['change_pct']:+.2f}%")
    b = state.get("breadth") or {}
    if b.get("total"):
        parts.append(f"{b['advancers']:,} advancing vs {b['decliners']:,} declining")
    seg = {x["segment"]: x for x in state.get("segments") or []}
    if "large" in seg and "small" in seg:
        lead = "small caps ahead" if seg["small"]["median_change_pct"] > seg["large"]["median_change_pct"] else "large caps ahead"
        parts.append(lead)
    return "; ".join(parts) + "." if parts else "Live market data is loading."


async def _build() -> dict:
    from app.services.india_screener import market_rows
    from app.services.market_board import build_board

    started = time.time()
    session = session_now()
    rows_age = 90 if session in ("open", "pre-open") else 1800
    board_task = asyncio.create_task(_bounded(build_board(), 15))
    rows_task = asyncio.create_task(_bounded(market_rows("EQ", rows_age), 45))
    members_task = asyncio.create_task(_bounded(index_members(), 15, {}))
    chains_task = asyncio.create_task(_bounded(derivatives(), 20))
    flows_task = asyncio.create_task(_bounded(institutional_flows(), 12))
    global_task = asyncio.create_task(_bounded(global_cues(), 12, []))
    news_task = asyncio.create_task(_bounded(headlines(), 10, []))
    members = await members_task or {}
    snapshot = await rows_task or {}
    rows = [dict(r) for r in snapshot.get("rows") or []]
    live_count = 0
    if rows and members and session in ("open", "pre-open"):
        live = await _bounded(live_quotes.get(list(members)[:500]), 12, {}) or {}
        live_count = overlay_live(rows, live)
    board = await board_task
    if not rows and board:
        rows = [{"symbol": t["symbol"], "name": t.get("name"), "ltp": t.get("ltp"), "change_pct": t.get("change_pct"),
                 "turnover": t.get("turnover"), "volume": t.get("volume")}
                for g in board.get("heatmap") or [] for t in g.get("tiles") or []]
    liquid = [r for r in rows if (_f(r.get("ltp")) or 0) >= 5]
    buckets = size_buckets(liquid)
    hl = _headline_map(board)
    indices = [{"label": r["label"], "symbol": r["symbol"], "ltp": r.get("ltp"), "change_pct": r.get("change_pct"),
                "high": r.get("high"), "low": r.get("low")} for r in hl.values()]
    sectors = [{"label": s["label"], "symbol": s["symbol"], "ltp": s.get("ltp"), "change_pct": s.get("change_pct")}
               for s in (board or {}).get("sectors") or []]
    state = {
        "as_of": time.time(), "session": session,
        "market_status": (board or {}).get("market_status") or {"label": session.title(), "open": session == "open"},
        "indices": indices, "sector_indices": sectors,
        "breadth": breadth_stats(liquid) if liquid else {},
        "segments": segment_stats(liquid, buckets),
        "industries": industry_stats(liquid, members),
        "leaders": leaders(liquid, members),
        "derivatives": await chains_task, "flows": await flows_task,
        "global": await global_task, "news": await news_task,
        "coverage": {"stocks": len(liquid), "universe": snapshot.get("universe_total") or len(liquid),
                     "live_overlay": live_count, "industries_mapped": len(members),
                     "rows_scanned_at": snapshot.get("scanned_at")},
    }
    state["regime"] = regime(state)
    state["playbook"] = playbook(state)
    state["narrative"] = narrative(state)
    state["build_ms"] = int(1000 * (time.time() - started))
    return state


async def _refresh() -> dict:
    async with _lock:
        if _state["value"] and time.time() - _state["at"] < ttl_for(_state["value"].get("session", "closed")) / 2:
            return _state["value"]
        value = await _build()
        _state.update(at=time.time(), value=value)
        return value


def _kick() -> None:
    task = _state.get("task")
    if task and not task.done():
        return
    _state["task"] = asyncio.create_task(_refresh())


async def snapshot(force: bool = False) -> dict:
    value = _state["value"]
    age = time.time() - _state["at"]
    ttl = ttl_for(session_now())
    if value and not force and age < ttl:
        return value
    if value and not force and age < ttl * 6:
        _kick()
        return {**value, "refreshing": True}
    try:
        return await asyncio.wait_for(_refresh(), timeout=60)
    except Exception as exc:
        logger.warning("market state build failed: %s", type(exc).__name__)
        if value:
            return {**value, "stale": True}
        raise


def industry_of(symbol: str) -> str | None:
    members = _aux_stale("nifty500") or {}
    info = members.get(symbol)
    return info.get("industry") if info else None


def industry_strength(state: dict | None) -> dict[str, float]:
    return {g["industry"]: g["strength"] for g in (state or {}).get("industries") or []}


def split_industries(state: dict, n: int = 4) -> tuple[list[dict], list[dict]]:
    inds = state.get("industries") or []
    k = min(n, len(inds) // 2)
    return inds[:k], inds[len(inds) - k:][::-1] if k else []


def compact(state: dict) -> dict:
    keep_leaders = {k: [{x: r.get(x) for x in ("name", "symbol", "change_pct", "turnover_cr", "relative_volume")} for r in v[:5]]
                    for k, v in (state.get("leaders") or {}).items()}
    return {
        "as_of_ist": datetime.fromtimestamp(state.get("as_of") or time.time(), IST).strftime("%d %b %Y %H:%M:%S IST"),
        "session": state.get("session"), "market_status": (state.get("market_status") or {}).get("label"),
        "regime": {k: (state.get("regime") or {}).get(k) for k in ("label", "score", "headline", "components", "stance")},
        "narrative": state.get("narrative"), "playbook": state.get("playbook"),
        "indices": state.get("indices"), "sector_indices": state.get("sector_indices"),
        "breadth": state.get("breadth"), "segments": state.get("segments"),
        "industries": [{k: g.get(k) for k in ("industry", "median_change_pct", "pct_advancing", "count", "leaders")}
                       for g in (state.get("industries") or [])[:8]]
                      + [{k: g.get(k) for k in ("industry", "median_change_pct", "pct_advancing", "count", "laggards")}
                         for g in (state.get("industries") or [])[8:][-5:]],
        "leaders": keep_leaders, "derivatives": state.get("derivatives"), "flows": state.get("flows"),
        "global": state.get("global"), "news": [n.get("title") for n in state.get("news") or []],
        "coverage": state.get("coverage"),
    }


def context_text(state: dict) -> str:
    c = compact(state)
    r = c["regime"]
    lines = [f"As of {c['as_of_ist']} ({c.get('market_status') or c.get('session')}).",
             f"Regime: {r.get('headline')}", f"Tape: {c.get('narrative')}"]
    b = c.get("breadth") or {}
    if b.get("total"):
        lines.append(f"Breadth: {b.get('advancers')} up / {b.get('decliners')} down of {b.get('total')}; "
                     f"{b.get('pct_above_200dma')}% above 200-DMA; {b.get('new_52w_highs')} new highs vs {b.get('new_52w_lows')} lows.")
    if c.get("segments"):
        lines.append("Size: " + "; ".join(f"{s['label']} {s['median_change_pct']:+.2f}%" for s in c["segments"]))
    lead, lag = split_industries(state)
    if lead:
        lines.append("Leading industries: " + ", ".join(f"{g['industry']} {g['median_change_pct']:+.2f}%" for g in lead))
        lines.append("Lagging industries: " + ", ".join(f"{g['industry']} {g['median_change_pct']:+.2f}%" for g in lag))
    vix = next((i for i in c.get("indices") or [] if i["label"] == "India VIX"), None)
    if vix:
        lines.append(f"India VIX {vix.get('ltp')} ({vix.get('change_pct')}%).")
    d = (c.get("derivatives") or {}).get("nifty") or {}
    if d.get("pcr_oi") is not None:
        lines.append(f"Nifty options: PCR {d['pcr_oi']}, max pain {d.get('max_pain')}, 1-sd range to expiry {d.get('expected_range_1sd')}.")
    f = c.get("flows") or {}
    if f:
        lines.append(f"Institutional flows {f.get('date')}: FII net {(f.get('fii') or {}).get('net_cr')} cr, "
                     f"DII net {(f.get('dii') or {}).get('net_cr')} cr.")
    if c.get("global"):
        lines.append("Global: " + ", ".join(f"{g['label']} {g['change_pct']:+.2f}%" for g in c["global"][:10]))
    lines.append(f"Playbook - intraday: {c['playbook']['intraday']} Swing: {c['playbook']['swing']} Long term: {c['playbook']['longterm']}")
    return "\n".join(lines)


def public(state: dict) -> dict:
    return json.loads(json.dumps(state, default=str))
