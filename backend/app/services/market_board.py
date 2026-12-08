"""The market board: a Bloomberg-style, one-screen view of the Indian market.

Indices (NSE and BSE), sector indices, a Nifty 50 heatmap grouped by
industry, breadth, movers and the health of the live feed - assembled from
the freshest prices Tiberius has. With the Upstox live feed connected every
value is an exchange tick; without it, Yahoo Finance (real-time for NSE,
15 minutes delayed for BSE) fills in.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.services import market_data
from app.services import live_quotes
from app.services.cache import get_cached_quote, publish_quote
from app.services.memory_store import store
from app.services.nse_universe import _HEADERS as NSE_HEADERS
from app.services.upstox import feed as upstox_feed
from app.services.watch_registry import registry

logger = logging.getLogger("tiberius.board")
IST = timezone(timedelta(hours=5, minutes=30))

HEADLINE = [("Nifty 50", "^NSEI"), ("Sensex", "^BSESN"), ("Nifty Bank", "^NSEBANK"), ("Fin Service", "^CNXFIN"),
            ("Midcap 50", "^NSEMDCP50"), ("Bankex", "^BSEBANKEX"), ("India VIX", "^INDIAVIX")]
SECTORS = [("IT", "^CNXIT"), ("Auto", "^CNXAUTO"), ("Pharma", "^CNXPHARMA"), ("FMCG", "^CNXFMCG"),
           ("Metal", "^CNXMETAL"), ("Realty", "^CNXREALTY"), ("Energy", "^CNXENERGY"), ("PSU Bank", "^CNXPSUBANK"),
           ("Media", "^CNXMEDIA")]
GLOBAL = [("USD/INR", "USDINR=X"), ("Brent", "BZ=F"), ("Gold", "GC=F")]

NIFTY50_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
NIFTY50_TTL = 24 * 3600
# Used only if NSE's official constituent list can't be fetched. Index membership
# changes twice a year, so the live list always wins.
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
    ("LT", "Construction"), ("MARUTI", "Automobile"), ("MAXHEALTH", "Healthcare"), ("NESTLEIND", "FMCG"),
    ("NTPC", "Power"), ("ONGC", "Oil Gas & Fuels"), ("POWERGRID", "Power"), ("RELIANCE", "Oil Gas & Fuels"),
    ("SBILIFE", "Financial Services"), ("SBIN", "Financial Services"), ("SHRIRAMFIN", "Financial Services"),
    ("SUNPHARMA", "Healthcare"), ("TATACONSUM", "FMCG"), ("TMPV", "Automobile"), ("TATASTEEL", "Metals & Mining"),
    ("TCS", "Information Technology"), ("TECHM", "Information Technology"), ("TITAN", "Consumer Durables"),
    ("TRENT", "Consumer Services"), ("ULTRACEMCO", "Construction Materials"), ("WIPRO", "Information Technology"),
]

_constituents: dict = {"rows": None, "at": 0.0, "source": "fallback"}
_board_cache: dict = {"at": 0.0, "payload": None}


def _symbol_ok(base: str) -> bool:
    return base.replace("-", "").isalnum()   # e.g. M&M can't be used as a Yahoo-style ticker here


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
        _constituents["at"] = time.time() - NIFTY50_TTL + 1800   # retry in 30 minutes
    finally:
        if owns:
            await client.aclose()


def constituents() -> list[dict]:
    if _constituents["rows"]:
        return _constituents["rows"]
    return [{"symbol": f"{s}.NS", "name": s, "industry": ind} for s, ind in FALLBACK_NIFTY50]


def board_symbols() -> set[str]:
    """Everything the board shows - also what the live feed keeps subscribed."""
    return {s for _, s in HEADLINE + SECTORS} | {r["symbol"] for r in constituents()}


def _quote(symbol: str, live: dict | None = None) -> dict | None:
    if upstox_feed.covers(symbol) and symbol in upstox_feed.latest:
        return upstox_feed.latest[symbol]            # streaming exchange ticks (always-on server)
    if live and symbol in live:
        return live[symbol]                          # exchange REST quotes / Yahoo, refreshed on demand
    return get_cached_quote(symbol)


def market_status(now: datetime | None = None) -> dict:
    segments = upstox_feed.state.segment_status if upstox_feed.state.connected else {}
    status = segments.get("NSE_EQ")
    if status:
        label = {"PRE_OPEN_START": "Pre-open", "PRE_OPEN_END": "Pre-open ended", "NORMAL_OPEN": "Open",
                 "NORMAL_CLOSE": "Closed", "CLOSING_START": "Closing session", "CLOSING_END": "Closed"}.get(status, status)
        return {"label": label, "open": status == "NORMAL_OPEN", "source": "exchange"}
    now = (now or datetime.now(IST)).astimezone(IST)
    minutes = now.hour * 60 + now.minute
    if now.weekday() >= 5:
        label, is_open = "Closed (weekend)", False
    elif 9 * 60 <= minutes < 9 * 60 + 15:
        label, is_open = "Pre-open", False
    elif 9 * 60 + 15 <= minutes < 15 * 60 + 30:
        label, is_open = "Open", True
    else:
        label, is_open = "Closed", False
    return {"label": label, "open": is_open, "source": "clock (exchange holidays not included)"}


def _status_with_trades() -> dict:
    status = market_status()
    if status.get("open") and status.get("source") != "exchange" and live_quotes.quiet_session():
        return {"label": "Closed (no trades today - exchange holiday?)", "open": False, "source": "exchange quotes"}
    return status


def _row(label: str, symbol: str, q: dict | None) -> dict | None:
    if not q or q.get("ltp") in (None, 0):
        return None
    return {"label": label, "symbol": symbol, "ltp": q.get("ltp"), "change": q.get("change"),
            "change_pct": q.get("change_pct"), "high": q.get("high"), "low": q.get("low"),
            "prev_close": q.get("prev_close"), "live": q.get("feed") == "upstox", "ts": q.get("ts")}


def _whole_market_breadth() -> dict | None:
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
        health["label"] = "Upstox live exchange feed"
        health["mode"] = "stream"
        return health
    health = live_quotes.health()
    if upstox_feed.state.error or upstox_feed.state.subscribed:
        health["stream_error"] = upstox_feed.state.error
    return health


async def build_board() -> dict:
    if _board_cache["payload"] and time.time() - _board_cache["at"] < 0.75:
        return _board_cache["payload"]
    await refresh_constituents()
    members = constituents()
    symbols = [s for _, s in HEADLINE + SECTORS + GLOBAL] + [m["symbol"] for m in members]
    for symbol in symbols:
        registry.touch_rest_interest(symbol)          # keeps an always-on poller refreshing these too
    need = [s for s in symbols if not (upstox_feed.covers(s) and s in upstox_feed.latest)]
    live: dict = {}
    if need:
        try:
            live = await asyncio.wait_for(live_quotes.get(need), timeout=10)
        except Exception as exc:  # noqa: BLE001 - render what the cache has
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
                      "turnover": round((q.get("ltp") or 0) * volume), "live": q.get("feed") == "upstox"})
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
