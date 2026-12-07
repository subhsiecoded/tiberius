"""Live NSE and BSE ticks from Upstox's Market Data Feed V3.

With UPSTOX_ACCESS_TOKEN set (the free, read-only, 1-year Analytics Token
works), Tiberius streams exchange ticks over Upstox's WebSocket instead of
polling: last trade, day OHLC, volume, average price and 5 levels of market
depth for every watched symbol and every instrument on the market board.

Each instrument's update is merged into its latest full quote and published
through the same `publish_quote` path as every other source, so the website,
TUI and AI see one consistent stream. The Yahoo poller keeps covering
anything Upstox doesn't (crypto, US stocks) and takes over if the feed drops.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections import deque

import httpx

from app.services.upstox import instruments
from app.services.upstox.protobuf import DecodeError, decode_feed_response

logger = logging.getLogger("tiberius.upstox.feed")

AUTHORIZE_URL = "https://api.upstox.com/v3/feed/market-data-feed/authorize"
RESYNC_SECONDS = 2.0
MAX_KEYS = 1500          # Upstox's combined limit for "full" mode on a normal account
TOKEN_REJECTED_BACKOFF = 300.0
REFUSED_BACKOFF = 120.0
TOO_MANY_CONNECTIONS = ("Upstox refused the feed connection (HTTP 403). This usually means more than 2 feed "
                        "connections are open with this token - e.g. Tiberius running on Vercel (which starts several "
                        "copies) and on your PC at the same time. Run the live feed from one always-on backend only.")


class FeedState:
    """What the market board's feed-health panel shows."""

    def __init__(self) -> None:
        self.connected = False
        self.connected_since: float | None = None
        self.last_message_at: float | None = None
        self.subscribed: dict[str, str] = {}      # symbol -> instrument key
        self.unresolved: set[str] = set()
        self.segment_status: dict[str, str] = {}
        self.error: str | None = None
        self._ticks: deque[float] = deque(maxlen=5000)
        self._latency: deque[float] = deque(maxlen=400)

    def record_tick(self, now: float) -> None:
        self._ticks.append(now)

    def record_latency(self, ms: float) -> None:
        if -5_000 < ms < 60_000:      # ignore samples from badly skewed clocks
            self._latency.append(ms)

    def snapshot(self) -> dict:
        now = time.time()
        recent = sum(1 for t in self._ticks if now - t <= 10)
        lat = sorted(self._latency)
        def pct(p: float) -> float | None:
            return round(lat[min(len(lat) - 1, int(p * len(lat)))], 1) if lat else None
        return {
            "provider": "upstox", "connected": self.connected,
            "connected_for_s": round(now - self.connected_since) if self.connected and self.connected_since else None,
            "subscribed": len(self.subscribed), "unresolved": sorted(self.unresolved)[:20],
            "ticks_per_second": round(recent / 10, 1),
            "last_message_age_s": round(now - self.last_message_at, 1) if self.last_message_at else None,
            "latency_ms": {"p50": pct(0.5), "p95": pct(0.95), "samples": len(lat)},
            "segments": dict(self.segment_status), "error": self.error,
        }


state = FeedState()
latest: dict[str, dict] = {}


def covers(symbol: str) -> bool:
    """True when the live feed is up and streaming this symbol (the poller then skips it)."""
    return state.connected and symbol.upper() in state.subscribed


def _ohlc(rows: list[dict] | None, interval: str) -> dict | None:
    for row in rows or []:
        if str(row.get("interval", "")).lower() == interval:
            return row
    return None


def to_tick(symbol: str, key: str, feed: dict) -> dict | None:
    """One decoded Feed -> a Tiberius quote fragment."""
    full = feed.get("fullFeed") or {}
    market = full.get("marketFF") or {}
    index = full.get("indexFF") or {}
    first = feed.get("firstLevelWithGreeks") or {}
    ltpc = feed.get("ltpc") or market.get("ltpc") or index.get("ltpc") or first.get("ltpc") or {}
    ltp = ltpc.get("ltp")
    if not ltp:
        return None
    tick: dict = {"symbol": symbol, "ltp": round(float(ltp), 4), "source": "stream", "feed": "upstox",
                  "currency": "INR", "exchange": key.split("_", 1)[0], "instrument_key": key}
    cp = ltpc.get("cp")
    if cp:
        tick["prev_close"] = round(float(cp), 4)
        tick["change"] = round(float(ltp) - float(cp), 4)
        tick["change_pct"] = round((float(ltp) / float(cp) - 1) * 100, 3)
    ltt = ltpc.get("ltt")
    tick["ts"] = ltt / 1000 if ltt else time.time()
    if ltpc.get("ltq"):
        tick["last_qty"] = int(ltpc["ltq"])
    day = _ohlc((market.get("marketOHLC") or index.get("marketOHLC") or {}).get("ohlc"), "1d")
    if day:
        for field in ("open", "high", "low"):
            if day.get(field):
                tick[field] = round(float(day[field]), 4)
    if market.get("vtt"):
        tick["volume"] = int(market["vtt"])
    if market.get("atp"):
        tick["avg_price"] = round(float(market["atp"]), 4)
    if market.get("tbq") is not None or market.get("tsq") is not None:
        tick["total_buy_qty"] = int(market.get("tbq") or 0)
        tick["total_sell_qty"] = int(market.get("tsq") or 0)
    levels = (market.get("marketLevel") or {}).get("bidAskQuote") or []
    depth = [{"bid_qty": int(q.get("bidQ") or 0), "bid": round(float(q.get("bidP") or 0), 4),
              "ask": round(float(q.get("askP") or 0), 4), "ask_qty": int(q.get("askQ") or 0)} for q in levels[:5]]
    if depth:
        tick["depth"] = depth
        if depth[0]["bid"]:
            tick["bid"], tick["bid_size"] = depth[0]["bid"], depth[0]["bid_qty"]
        if depth[0]["ask"]:
            tick["ask"], tick["ask_size"] = depth[0]["ask"], depth[0]["ask_qty"]
    return tick


async def authorize(token: str, client: httpx.AsyncClient) -> str:
    response = await client.get(AUTHORIZE_URL, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                                timeout=15.0)
    if response.status_code in (401, 403):
        raise PermissionError("Upstox rejected the access token - generate a new Analytics Token")
    response.raise_for_status()
    data = response.json().get("data") or {}
    uri = data.get("authorized_redirect_uri") or data.get("authorizedRedirectUri")
    if not uri or not str(uri).startswith("wss://"):
        raise ValueError("Upstox did not return a WebSocket address")
    return uri


def _open(connect, uri: str, token: str):
    """Connect, also sending the token (harmless where the URL already authorises; required by some gateways)."""
    headers = {"Authorization": f"Bearer {token}"}
    try:
        return connect(uri, max_size=None, ping_interval=20, ping_timeout=20, extra_headers=headers)
    except TypeError:   # websockets >= 14 renamed the argument
        return connect(uri, max_size=None, ping_interval=20, ping_timeout=20, additional_headers=headers)


def _http_status(exc: Exception) -> int | None:
    for attr in ("status_code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None) or getattr(response, "status", None)
    return value if isinstance(value, int) else None


def _request(method: str, keys: list[str]) -> bytes:
    """Upstox requires subscription requests as binary frames."""
    body = {"guid": uuid.uuid4().hex[:20], "method": method, "data": {"instrumentKeys": keys}}
    if method == "sub":
        body["data"]["mode"] = "full"
    return json.dumps(body).encode("utf-8")


async def stream(token: str, get_symbols, on_tick, *, client: httpx.AsyncClient | None = None, connect=None,
                 load_resolver=instruments.load) -> None:
    """Run forever: resolve, authorize, connect, keep subscriptions in sync, publish ticks."""
    if connect is None:
        import websockets
        connect = websockets.connect
    owns = client is None
    client = client or httpx.AsyncClient()
    backoff = 2.0
    try:
        while True:
            try:
                resolver = await load_resolver(client)
                uri = await authorize(token, client)
                async with _open(connect, uri, token) as ws:
                    state.connected, state.connected_since, state.error = True, time.time(), None
                    logger.info("Upstox live feed connected (%d instruments resolvable)", resolver.size)
                    backoff = 2.0
                    by_key: dict[str, str] = {}

                    async def resync() -> None:
                        while True:
                            wanted: dict[str, str] = {}
                            unresolved = set()
                            for symbol in sorted(get_symbols()):
                                key = resolver.key_for(symbol)
                                if key:
                                    if len(wanted) < MAX_KEYS:
                                        wanted[key] = symbol.upper()
                                elif symbol.endswith((".NS", ".BO")) or symbol.startswith("^"):
                                    unresolved.add(symbol)
                            add = [k for k in wanted if k not in by_key]
                            drop = [k for k in by_key if k not in wanted]
                            for start in range(0, len(add), 100):
                                await ws.send(_request("sub", add[start:start + 100]))
                            if drop:
                                await ws.send(_request("unsub", drop))
                            by_key.clear()
                            by_key.update(wanted)
                            state.subscribed = {sym: key for key, sym in wanted.items()}
                            state.unresolved = unresolved
                            await asyncio.sleep(RESYNC_SECONDS)

                    syncer = asyncio.create_task(resync())
                    try:
                        async for raw in ws:
                            if not isinstance(raw, (bytes, bytearray)):
                                continue
                            received_ms = time.time() * 1000
                            try:
                                message = decode_feed_response(bytes(raw))
                            except DecodeError:
                                continue
                            state.last_message_at = received_ms / 1000
                            if message["segment_status"]:
                                state.segment_status = message["segment_status"]
                            if message["current_ts"]:
                                state.record_latency(received_ms - message["current_ts"])
                            for key, feed in message["feeds"].items():
                                symbol = by_key.get(key) or resolver.symbol_for(key)
                                if not symbol or not feed:
                                    continue
                                tick = to_tick(symbol, key, feed)
                                if tick is None:
                                    continue
                                merged = {**latest.get(symbol, {}), **tick}
                                latest[symbol] = merged
                                state.record_tick(received_ms / 1000)
                                await on_tick(merged)
                    finally:
                        syncer.cancel()
                state.connected = False
                state.error = "connection closed by Upstox"
            except asyncio.CancelledError:
                raise
            except PermissionError as exc:
                state.connected, state.error = False, str(exc)
                logger.warning("%s - retrying in %.0fs; Yahoo polling continues", exc, TOKEN_REJECTED_BACKOFF)
                await asyncio.sleep(TOKEN_REJECTED_BACKOFF)
                continue
            except Exception as exc:  # noqa: BLE001 - any failure means "poll Yahoo until we're back"
                if _http_status(exc) == 403 or "HTTP 403" in str(exc):
                    state.connected, state.error = False, TOO_MANY_CONNECTIONS
                    logger.warning("%s Retrying in %.0fs; Yahoo polling continues", TOO_MANY_CONNECTIONS, REFUSED_BACKOFF)
                    await asyncio.sleep(REFUSED_BACKOFF)
                    continue
                state.connected, state.error = False, f"{type(exc).__name__}: {str(exc)[:120]}"
                logger.warning("Upstox live feed dropped (%s) - retrying in %.0fs; Yahoo polling continues", state.error, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)
    finally:
        state.connected = False
        if owns:
            await client.aclose()
