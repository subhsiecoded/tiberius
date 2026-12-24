from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import time
from datetime import datetime

import httpx

from app.services import market_data
from app.services import live_quotes, market_tape, session_clock
from app.services.cache import get_cached_quote, publish_quote
from app.services.memory_store import store
from app.services.nse_universe import _HEADERS as NSE_HEADERS
from app.services.upstox import feed as upstox_feed
from app.services.watch_registry import registry

logger = logging.getLogger("tiberius.board")

HEADLINE = [("Nifty 50", "^NSEI"), ("Sensex", "^BSESN"), ("Nifty Bank", "^NSEBANK"), ("Fin Service", "^CNXFIN"),
            ("Midcap 50", "^NSEMDCP50"), ("Bankex", "^BSEBANKEX"), ("India VIX", "^INDIAVIX")]
SECTORS = [("IT", "^CNXIT"), ("Auto", "^CNXAUTO"), ("Pharma", "^CNXPHARMA"), ("FMCG", "^CNXFMCG"),
           ("Metal", "^CNXMETAL"), ("Realty", "^CNXREALTY"), ("Energy", "^CNXENERGY"), ("PSU Bank", "^CNXPSUBANK"),
           ("Media", "^CNXMEDIA")]
GLOBAL = [("USD/INR", "USDINR=X"), ("Brent", "BZ=F"), ("Gold", "GC=F")]

NIFTY50_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
NIFTY50_TTL = 24 * 3600
FALLBACK_NIFTY50 = [
    ("ADANIENT", "Metals & Mining"), ("ADANIPORTS", "Services"), ("APOLLOHOSP", "Healthcare"),
    ("ASIANPAINT", "Consumer Durables"), ("AXISBANK", "Financial Services"), ("BAJAJ-AUTO", "Automobile"),
    ("BAJFINANCE", "Financial Services"), ("BAJAJFINSV", "Financial Services"), ("BEL", "Capital Goods"),
    ("BHARTIARTL", "Telecommunication"), ("CIPLA", "Healthcare"), ("COALINDIA", "Oil Gas & Fuels"),
    ("DRREDDY", "Healthcare"), ("EICHERMOT", "Automobile"), ("ETERNAL", "Consumer Services"),
    ("GRASIM", "Construction Materials"), ("HCLTECH", "Information Technology"), ("HDFCBANK", "Financial Services"),
    ("HDFCLIFE", "Financial Services"), ("HINDALCO", "Metals & Mining"), ("HINDUNILVR", "FMCG"),
    ("ICICIBANK", "Financial Services"), ("INDIGO", "Services"), ("INFY", "Information Technology"), ("ITC", "FMCG"),
    ("JIOFIN", "Financial Services"), ("JSWSTEEL", "Metals & Mining"), ("KOTAKBANK", "Financial Services"),
    ("LT", "Construction"), ("M&M", "Automobile"), ("MARUTI", "Automobile"), ("MAXHEALTH", "Healthcare"), ("NESTLEIND", "FMCG"),
    ("NTPC", "Power"), ("ONGC", "Oil Gas & Fuels"), ("POWERGRID", "Power"), ("RELIANCE", "Oil Gas & Fuels"),
    ("SBILIFE", "Financial Services"), ("SBIN", "Financial Services"), ("SHRIRAMFIN", "Financial Services"),
    ("SUNPHARMA", "Healthcare"), ("TATACONSUM", "FMCG"), ("TMPV", "Automobile"), ("TATASTEEL", "Metals & Mining"),
    ("TCS", "Information Technology"), ("TECHM", "Information Technology"), ("TITAN", "Consumer Durables"),
    ("TRENT", "Consumer Services"), ("ULTRACEMCO", "Construction Materials"), ("WIPRO", "Information Technology"),
]

_constituents: dict = {"rows": None, "at": 0.0, "source": "fallback"}
_board_cache: dict = {"at": 0.0, "payload": None}


def _symbol_ok(base: str) -> bool:
    return base.replace("-", "").replace("&", "").isalnum()


async def refresh_constituents(client: httpx.AsyncClient | None = None) -> None:
    if _constituents["rows"] and time.time() - _constituents["at"] < NIFTY50_TTL:
        return
    owns = client is None
    client = client or httpx.AsyncClient(headers=NSE_HEADERS, timeout=10.0)
    try:
        response = await client.get(NIFTY50_URL)
        response.raise_for_status()
        reader = csv.DictReader(io.StringIO(response.text))
        rows = []
        for raw in reader:
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            symbol = row.get("Symbol", "").upper()
            if symbol and _symbol_ok(symbol):
                rows.append({"symbol": f"{symbol}.NS", "name": row.get("Company Name") or symbol,
                             "industry": row.get("Industry") or "Other"})
                live_quotes.remember_isin(f"{symbol}.NS", row.get("ISIN Code"))
        if len(rows) >= 40:
            _constituents.update(rows=rows, at=time.time(), source="NSE")
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.info("Nifty 50 list unavailable (%s) - using the built-in list", type(exc).__name__)
        _constituents["at"] = time.time() - NIFTY50_TTL + 1800
    finally:
        if owns:
            await client.aclose()


def constituents() -> list[dict]:
    if _constituents["rows"]:
        return _constituents["rows"]
    return [{"symbol": f"{s}.NS", "name": s, "industry": ind} for s, ind in FALLBACK_NIFTY50]


def board_symbols() -> set[str]:
    return {s for _, s in HEADLINE + SECTORS} | {r["symbol"] for r in constituents()}


def _quote(symbol: str, live: dict | None = None) -> dict | None:
    if upstox_feed.covers(symbol) and symbol in upstox_feed.latest:
        return upstox_feed.latest[symbol]
    if live and symbol in live:
        return live[symbol]
    return get_cached_quote(symbol)


def market_status(now: datetime | None = None) -> dict:
    status = session_clock.describe(now)
    segments = upstox_feed.state.segment_status if upstox_feed.state.connected else {}
    reported = segments.get("NSE_EQ")
    if not reported:
        return status
    label, is_open, phase = {
        "PRE_OPEN_START": ("Pre-open", False, "pre-open"), "PRE_OPEN_END": ("Pre-open ended", False, "pre-open"),
        "NORMAL_OPEN": ("Open", True, "open"), "NORMAL_CLOSE": ("Closed", False, "closed"),
        "CLOSING_START": ("Post-close session", False, "post-close"), "CLOSING_END": ("Closed", False, "closed"),
    }.get(reported, (reported, False, status["phase"]))
    if phase in ("open", "closed") and session_clock.phase(now) == "closing-auction":
        label, is_open, phase = "Closing auction", True, "closing-auction"
    status.update(label=label, open=is_open, phase=phase, source="exchange")
    if is_open:
        status.pop("next_open", None)
        status.pop("day_closed", None)
    return status


def _status_with_trades() -> dict:
    status = market_status()
    if status.get("open") and status.get("source") != "exchange" and live_quotes.quiet_session():
        return {**status, "label": "Closed (no trades today - exchange holiday?)", "open": False, "phase": "closed",
                "day_closed": "no trades today", "source": "exchange quotes"}
    return status


def _row(label: str, symbol: str, q: dict | None) -> dict | None:
    if not q or q.get("ltp") in (None, 0):
        return None
    return {"label": label, "symbol": symbol, "ltp": q.get("ltp"), "change": q.get("change"),
            "change_pct": q.get("change_pct"), "high": q.get("high"), "low": q.get("low"),
            "prev_close": q.get("prev_close"), "live": q.get("feed") == "exchange", "ts": q.get("ts")}


def _whole_market_breadth() -> dict | None:
    if (live := market_tape.tape.breadth()) is not None:
        return live
    raw = store.get("india-screener:advisor:EQ")
    if not raw:
        return None
    try:
        rows = json.loads(raw).get("rows") or []
    except ValueError:
        return None
    changes = [r.get("change_pct") for r in rows if isinstance(r.get("change_pct"), (int, float))]
    if len(changes) < 100:
        return None
    return {"advancers": sum(c > 0 for c in changes), "decliners": sum(c < 0 for c in changes),
            "unchanged": sum(c == 0 for c in changes), "total": len(changes)}


def feed_health() -> dict:
    if upstox_feed.state.connected:
        health = upstox_feed.state.snapshot()
        health["label"] = "Live exchange stream"
        health["mode"] = "stream"
        return health
    health = live_quotes.health()
    if upstox_feed.state.error or upstox_feed.state.subscribed:
        health["stream_error"] = upstox_feed.state.error
    return health


async def build_board() -> dict:
    if _board_cache["payload"] and time.time() - _board_cache["at"] < 0.75:
        return _board_cache["payload"]
    session_clock.ensure_holidays()
    await refresh_constituents()
    members = constituents()
    symbols = [s for _, s in HEADLINE + SECTORS + GLOBAL] + [m["symbol"] for m in members]
    for symbol in symbols:
        registry.touch_rest_interest(symbol)
    need = [s for s in symbols if not (upstox_feed.covers(s) and s in upstox_feed.latest)]
    live: dict = {}
    if need:
        try:
            live = await asyncio.wait_for(live_quotes.get(need), timeout=10)
        except Exception as exc:
            logger.info("live quotes failed: %s", type(exc).__name__)

    headline = [r for label, s in HEADLINE if (r := _row(label, s, _quote(s, live)))]
    sectors = sorted((r for label, s in SECTORS if (r := _row(label, s, _quote(s, live)))),
                     key=lambda r: r.get("change_pct") or 0, reverse=True)
    global_rows = [r for label, s in GLOBAL if (r := _row(label, s, _quote(s, live)))]
    tiles = []
    for member in members:
        q = _quote(member["symbol"], live)
        if not q or not q.get("ltp"):
            continue
        volume = q.get("volume") or 0
        tiles.append({"symbol": member["symbol"], "name": member["name"], "industry": member["industry"],
                      "ltp": q.get("ltp"), "change_pct": q.get("change_pct") or 0.0, "volume": volume,
                      "turnover": round((q.get("ltp") or 0) * volume), "live": q.get("feed") == "exchange"})
    groups: dict[str, list] = {}
    for tile in tiles:
        groups.setdefault(tile["industry"], []).append(tile)
    heatmap = sorted(({"industry": name, "avg_change_pct": round(sum(t["change_pct"] for t in rows) / len(rows), 2),
                       "tiles": sorted(rows, key=lambda t: t["change_pct"], reverse=True)} for name, rows in groups.items()),
                     key=lambda g: (-len(g["tiles"]), g["industry"]))
    adv = sum(t["change_pct"] > 0 for t in tiles)
    dec = sum(t["change_pct"] < 0 for t in tiles)
    by_change = sorted(tiles, key=lambda t: t["change_pct"], reverse=True)
    stamps = [r.get("ts") for r in headline + tiles if isinstance(r.get("ts"), (int, float))]
    payload = {
        "headline": headline, "sectors": sectors, "global": global_rows, "heatmap": heatmap,
        "breadth": {"nifty50": {"advancers": adv, "decliners": dec, "unchanged": len(tiles) - adv - dec, "total": len(tiles)},
                    "market": _whole_market_breadth()},
        "movers": {"gainers": by_change[:5], "losers": list(reversed(by_change[-5:])) if len(by_change) > 5 else [],
                   "active": sorted(tiles, key=lambda t: t["turnover"], reverse=True)[:5]},
        "feed": feed_health(), "market_status": _status_with_trades(),
        "refresh_ms": int(1000 * (0.5 if upstox_feed.state.connected else live_quotes.refresh_seconds())),
        "constituents_source": _constituents["source"], "as_of": max(stamps) if stamps else None,
        "served_at": time.time(),
    }
    _board_cache.update(at=time.time(), payload=payload)
    return payload
