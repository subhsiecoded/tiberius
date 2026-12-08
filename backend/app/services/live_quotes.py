"""Live quotes on demand - exchange prices without a long-running process.

The streaming Upstox feed (upstox/feed.py) needs one always-on server. On
serverless hosts such as Vercel there is no such process, so this module asks
Upstox's *Full Market Quotes* REST API for exchange prices whenever a page
polls: last traded price, change from the exchange's previous close, day
OHLC, volume, VWAP, circuit limits and five levels of depth - the same numbers
a broker terminal shows, one REST round trip for up to 500 instruments.

- Quotes are cached per symbol for about a second while the market is open
  (longer when it's shut), and concurrent requests share one upstream call.
- Instrument keys: indices are built from their exchange names; NSE equities
  come from Upstox's instrument master (NSE only - a small download, cached
  to /tmp) loaded in the background on first use.
- Anything without a key (BSE-only listings, global markets, currencies,
  commodities, crypto) and any Upstox failure falls back to Yahoo.
- Upstox allows roughly 2,000 quote requests per 30 minutes per token; a
  rolling counter stretches the refresh interval before that is reached,
  and a 429 backs off to Yahoo for a minute.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import httpx

from app.config import get_settings
from app.services import market_data
from app.services.cache import get_cached_quote, publish_quote
from app.services.upstox import instruments

logger = logging.getLogger("tiberius.live")

QUOTES_URL = "https://api.upstox.com/v2/market-quote/quotes"
IST = timezone(timedelta(hours=5, minutes=30))
MAX_KEYS = 500
BUDGET_30MIN = 1700          # stay under Upstox's ~2,000 per 30 minutes
_cache: dict[str, tuple[float, dict]] = {}
_wanted: dict[str, float] = {}       # symbol -> last time anyone asked (merges board + watchlist calls)
_calls: deque[float] = deque()
_lock = asyncio.Lock()
_state = {"newest_trade": 0.0, "backoff_until": 0.0, "resolver_task": None, "last_error": None, "last_ok": 0.0, "last_latency_ms": None,
          "source": None, "keys_known": 0}


# ── timing ──────────────────────────────────────────────────────────────────
def session(now: datetime | None = None) -> str:
    now = (now or datetime.now(IST)).astimezone(IST)
    if now.weekday() >= 5:
        return "closed"
    minutes = now.hour * 60 + now.minute
    if 9 * 60 <= minutes < 9 * 60 + 15:
        return "pre-open"
    if 9 * 60 + 15 <= minutes < 15 * 60 + 40:   # includes the closing session's first minutes
        return "open"
    return "closed"


def quiet_session() -> bool:
    """Open by the clock but nothing has traded for 20 minutes: an exchange holiday (or a halt)."""
    newest = _state["newest_trade"]
    return bool(newest) and session() == "open" and time.time() - newest > 1200


def refresh_seconds(now: datetime | None = None) -> float:
    """How old a cached quote may be before we ask again."""
    s = "closed" if now is None and quiet_session() else session(now)
    live = max(0.5, float(getattr(get_settings(), "live_refresh_seconds", 1.0) or 1.0))
    base = live if s == "open" else max(live, 2.0) if s == "pre-open" else 30.0
    cutoff = time.time() - 1800
    while _calls and _calls[0] < cutoff:
        _calls.popleft()
    if len(_calls) > BUDGET_30MIN * 0.8:      # running hot: slow down rather than hit the limit
        base = max(base, 3.0)
    return base


# ── instrument keys ─────────────────────────────────────────────────────────
INDEX_KEYS = {symbol: f"{segment}|{names[0]}" for symbol, (segment, names) in instruments.INDEX_SYMBOLS.items()}
_isin_keys: dict[str, str] = {}


def remember_isin(symbol: str, isin: str | None) -> None:
    """NSE publishes ISINs with its index lists; an ISIN is all a key needs."""
    if isin and symbol.endswith(".NS") and len(isin) == 12:
        _isin_keys[symbol.upper()] = f"NSE_EQ|{isin.upper()}"


def key_for(symbol: str) -> str | None:
    symbol = symbol.upper()
    if symbol in INDEX_KEYS:
        return INDEX_KEYS[symbol]
    if symbol in _isin_keys:
        return _isin_keys[symbol]
    resolver = instruments.current()
    if resolver and symbol.endswith(".NS"):
        return resolver.key_for(symbol)
    return None


def _ensure_resolver() -> None:
    if instruments.current() is not None:
        return
    task = _state["resolver_task"]
    if task is None or task.done():
        async def load():
            try:
                await instruments.load_nse()
            except Exception as exc:  # noqa: BLE001 - keys for indices and ISINs still work
                logger.info("NSE instrument master unavailable: %s", type(exc).__name__)
        try:
            _state["resolver_task"] = asyncio.get_running_loop().create_task(load())
        except RuntimeError:
            pass


# ── parsing ────────────────────────────────────────────────────────────────
def _f(value) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def parse_quote(symbol: str, row: dict) -> dict | None:
    """One Upstox full-quote row -> a Tiberius quote."""
    ltp = _f(row.get("last_price"))
    if not ltp:
        return None
    key = row.get("instrument_token") or ""
    net = _f(row.get("net_change"))
    prev = round(ltp - net, 4) if net is not None else None
    ohlc = row.get("ohlc") or {}
    quote: dict = {"symbol": symbol, "ltp": round(ltp, 4), "source": "poll", "feed": "upstox", "currency": "INR",
                   "exchange": key.split("_", 1)[0] if key else None, "instrument_key": key}
    if prev:
        quote["prev_close"] = prev
        quote["change"] = round(net, 4)
        quote["change_pct"] = round((ltp / prev - 1) * 100, 3)
    for field in ("open", "high", "low"):
        v = _f(ohlc.get(field))
        if v:
            quote[field] = round(v, 4)
    ltt = _f(row.get("last_trade_time"))
    if ltt:
        quote["ts"] = ltt / 1000 if ltt > 1e11 else ltt
    else:
        try:
            quote["ts"] = datetime.fromisoformat(str(row.get("timestamp"))).timestamp()
        except ValueError:
            quote["ts"] = time.time()
    if row.get("volume"):
        quote["volume"] = int(row["volume"])
    if _f(row.get("average_price")):
        quote["avg_price"] = round(_f(row["average_price"]), 4)
    if row.get("total_buy_quantity") is not None or row.get("total_sell_quantity") is not None:
        quote["total_buy_qty"] = int(row.get("total_buy_quantity") or 0)
        quote["total_sell_qty"] = int(row.get("total_sell_quantity") or 0)
    for src, dst in (("upper_circuit_limit", "upper_circuit"), ("lower_circuit_limit", "lower_circuit")):
        if _f(row.get(src)):
            quote[dst] = _f(row[src])
    book = row.get("depth") or {}
    bids, asks = book.get("buy") or [], book.get("sell") or []
    depth = [{"bid_qty": int((b or {}).get("quantity") or 0), "bid": _f((b or {}).get("price")) or 0.0,
              "ask": _f((a or {}).get("price")) or 0.0, "ask_qty": int((a or {}).get("quantity") or 0)}
             for b, a in zip(bids[:5], asks[:5])]
    if any(d["bid"] or d["ask"] for d in depth):
        quote["depth"] = depth
        if depth[0]["bid"]:
            quote["bid"], quote["bid_size"] = depth[0]["bid"], depth[0]["bid_qty"]
        if depth[0]["ask"]:
            quote["ask"], quote["ask_size"] = depth[0]["ask"], depth[0]["ask_qty"]
    return quote


async def _upstox(symbol_keys: dict[str, str], token: str) -> dict[str, dict]:
    by_key = {k: s for s, k in symbol_keys.items()}
    out: dict[str, dict] = {}
    keys = list(by_key)
    async with httpx.AsyncClient(timeout=6.0, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}) as client:
        for start in range(0, len(keys), MAX_KEYS):
            chunk = keys[start:start + MAX_KEYS]
            began = time.monotonic()
            response = await client.get(QUOTES_URL, params={"instrument_key": ",".join(chunk)})
            _calls.append(time.time())
            _state["last_latency_ms"] = int((time.monotonic() - began) * 1000)
            if response.status_code == 429:
                _state["backoff_until"] = time.time() + 60
                raise httpx.HTTPStatusError("rate limited", request=response.request, response=response)
            response.raise_for_status()
            for row in (response.json().get("data") or {}).values():
                symbol = by_key.get(row.get("instrument_token") or "")
                if symbol and (q := parse_quote(symbol, row)):
                    out[symbol] = q
                    if q.get("ts"):
                        _state["newest_trade"] = max(_state["newest_trade"], float(q["ts"]))
    return out


# ── public API ─────────────────────────────────────────────────────────────
def max_age_for(symbol: str, base: float) -> float:
    """Exchange-keyed symbols refresh at the base rate; Yahoo-only ones (global markets,
    currencies, BSE listings) a little slower so we don't hammer a free endpoint."""
    if get_settings().upstox_access_token and key_for(symbol):
        return base
    return max(base, 3.0)


def upstox_ready() -> bool:
    return bool(get_settings().upstox_access_token) and time.time() >= _state["backoff_until"]


async def get(symbols: list[str]) -> dict[str, dict]:
    """Fresh quotes for these symbols: exchange (Upstox) where possible, Yahoo otherwise."""
    now = time.time()
    symbols = list(dict.fromkeys(s.upper() for s in symbols if s))
    for s in symbols:
        _wanted[s] = now
    base = refresh_seconds()

    def due(s: str, at: float) -> bool:
        return at - _cache.get(s, (0, None))[0] > max_age_for(s, base)
    if any(due(s, now) for s in symbols):
        async with _lock:   # one upstream call at a time; later callers reuse its results
            now = time.time()
            stale = [s for s in symbols if due(s, now)]
            if stale:
                await _refresh(stale, now, base)
    out = {}
    for s in symbols:
        hit = _cache.get(s)
        if hit:
            out[s] = hit[1]
        elif cached := get_cached_quote(s):
            out[s] = cached
    return out


async def _refresh(stale: list[str], now: float, max_age: float) -> None:
    # Fold in anything else that's been asked for recently and is also due, so the board and
    # the watchlist share one upstream request instead of two.
    extra = [s for s, at in _wanted.items() if now - at < 15 and s not in stale
             and now - _cache.get(s, (0, None))[0] > max_age_for(s, max_age)]
    wanted = (stale + extra)[:MAX_KEYS * 2]
    fresh: dict[str, dict] = {}
    token = get_settings().upstox_access_token
    if token and upstox_ready():
        _ensure_resolver()
        keyed = {s: k for s in wanted if (k := key_for(s))}
        _state["keys_known"] = len(keyed)
        if keyed:
            try:
                fresh.update(await _upstox(keyed, token))
                _state.update(last_ok=time.time(), last_error=None, source="upstox")
            except (httpx.HTTPError, ValueError) as exc:
                _state["last_error"] = f"{type(exc).__name__}: {str(exc)[:80]}"
                logger.info("Upstox quotes failed (%s); using Yahoo for this refresh", _state["last_error"])
    rest = [s for s in wanted if s not in fresh]
    if rest:
        try:
            got = await asyncio.wait_for(market_data.get_quotes(rest), timeout=8)
            fresh.update({s: q for s, q in got.items() if q and q.get("ltp")})
            if not token:
                _state["source"] = "yahoo"
        except Exception as exc:  # noqa: BLE001 - keep serving the last good prices
            logger.info("Yahoo quotes failed: %s", type(exc).__name__)
    stamp = time.time()
    for s, q in fresh.items():
        q.setdefault("ts", stamp)
        _cache[s] = (stamp, q)
        publish_quote(q, ttl_seconds=max(15, int(max_age * 4)))   # also feeds the AI, watchlist and charts
    for s in wanted:   # failed symbols: don't retry them on every request
        if s not in fresh and s in _cache:
            _cache[s] = (stamp - max_age / 2, _cache[s][1])
    if len(_wanted) > 2000:
        for s, at in list(_wanted.items()):
            if now - at > 600:
                _wanted.pop(s, None)


def health() -> dict:
    token = bool(get_settings().upstox_access_token)
    age = time.time() - _state["last_ok"] if _state["last_ok"] else None
    if token and _state["source"] == "upstox" and age is not None and age < 120:
        label, provider = "Exchange prices · Upstox", "upstox"
    elif token:
        label, provider = "Connecting to Upstox - Yahoo meanwhile", "yahoo"
    else:
        label, provider = "Yahoo Finance", "yahoo"
    return {
        "provider": provider, "label": label, "connected": provider == "upstox", "mode": "rest",
        "refresh_seconds": refresh_seconds(), "session": session(),
        "latency_ms": _state["last_latency_ms"], "instruments": _state["keys_known"],
        "error": _state["last_error"] if provider != "upstox" else None,
        "requests_30min": len(_calls),
        "note": (None if provider == "upstox" else
                 "NSE prices real-time, BSE about 15 minutes delayed. Set UPSTOX_ACCESS_TOKEN on the server for exchange prices and depth."
                 if not token else None),
    }
