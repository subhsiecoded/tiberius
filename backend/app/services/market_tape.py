from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque

import httpx

from app.config import get_settings
from app.services import cache, session_clock
from app.services.nse_universe import universe
from app.services.upstox import feed as upstox_feed
from app.services.upstox import instruments

logger = logging.getLogger("tiberius.tape")

LTP_URL = "https://api.upstox.com/v3/market-quote/ltp"
MAX_KEYS = 500
BUDGET_30MIN = 1700
HARD_LIMIT_30MIN = 1900
MAX_STREAM_KEYS = 2000
DIRECTORY_SECONDS = 6 * 3600
STREAM_ORDER_SECONDS = 900
OVERLAP_MS = 2000
NSE_SERIES = {"EQ", "BE", "BZ", "SM", "ST", "SZ"}


def is_equity_isin(isin: str | None) -> bool:
    return bool(isin) and len(isin) == 12 and isin.startswith(("INE", "IN9")) and isin[7:9] == "01"


def _number(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


class Row:
    __slots__ = ("ltp", "prev", "pct", "volume", "ts", "seen", "volume_seen", "changed", "exchange_price")

    def __init__(self) -> None:
        self.ltp = 0.0
        self.prev: float | None = None
        self.pct: float | None = None
        self.volume = 0
        self.ts: float | None = None
        self.seen = 0.0
        self.volume_seen = 0.0
        self.changed = 0
        self.exchange_price = False


class Tape:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.rows: dict[str, Row] = {}
        self.names: dict[str, tuple[str, str, str]] = {}
        self.nse_keys: dict[str, str] = {}
        self.bse_keys: dict[str, str] = {}
        self.directory_at = 0.0
        self.directory_full = False
        self.swept: dict[str, float] = {}
        self.last_exchange_ok = 0.0
        self.last_backup = 0.0
        self.backoff_until = 0.0
        self.calls: deque[float] = deque()
        self._stream: dict[str, str] = {}
        self._stream_at = 0.0
        self._stats: tuple[float, dict] | None = None
        self._lock: asyncio.Lock | None = None

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def apply(self, symbol: str, ltp, prev=None, volume=None, ts=None, *, observed_at: float | None = None,
              exchange: bool = True) -> bool:
        price = _number(ltp)
        if not price or price <= 0:
            return False
        now = time.time()
        observed = observed_at if observed_at is not None else now
        row = self.rows.get(symbol)
        if row is None:
            row = self.rows[symbol] = Row()
        if row.exchange_price and not exchange and now - row.seen < 180:
            return False
        before = (row.ltp, row.pct, row.volume)
        if observed >= row.seen:
            row.ltp = round(price, 4)
            row.seen = observed
            row.exchange_price = exchange
            if prev_close := _number(prev):
                row.prev = prev_close
            traded = _number(ts)
            if traded:
                row.ts = traded / 1000 if traded > 1e11 else traded
            row.pct = round((row.ltp / row.prev - 1) * 100, 2) if row.prev else None
        size = _number(volume)
        if size is not None and size >= 0 and observed >= row.volume_seen:
            row.volume = int(size)
            row.volume_seen = observed
        if (row.ltp, row.pct, row.volume) != before:
            row.changed = int(now * 1000)
            return True
        return False

    def on_light_tick(self, symbol: str, feed: dict) -> None:
        ltpc = feed.get("ltpc") or {}
        if ltpc.get("ltp"):
            self.apply(symbol, ltpc["ltp"], ltpc.get("cp"), None, ltpc.get("ltt"))

    def on_quote(self, quote: dict) -> None:
        symbol = quote.get("symbol")
        if symbol in self.names and quote.get("feed") == "exchange":
            self.apply(symbol, quote.get("ltp"), quote.get("prev_close"), quote.get("volume"), quote.get("ts"))

    async def build_directory(self) -> None:
        now = time.time()
        resolver = instruments.current()
        full = bool(resolver and resolver.data.get("bse_eq"))
        if self.names and now - self.directory_at < DIRECTORY_SECONDS and full == self.directory_full:
            return
        names: dict[str, tuple[str, str, str]] = {}
        nse: dict[str, str] = {}
        bse: dict[str, str] = {}
        seen_isins: set[str] = set()
        try:
            await universe.ensure_loaded()
        except (httpx.HTTPError, ValueError) as exc:
            logger.info("NSE equity list unavailable: %s", type(exc).__name__)
        for entry in universe.all(series=None):
            isin = entry.get("isin") or ""
            if len(isin) != 12:
                continue
            names[entry["ticker"]] = (entry["name"], "NSE", entry.get("series") or "")
            nse[f"NSE_EQ|{isin.upper()}"] = entry["ticker"]
            seen_isins.add(isin.upper())
        if get_settings().upstox_access_token and resolver is None:
            try:
                resolver = await asyncio.wait_for(instruments.load_nse(), timeout=20)
            except Exception as exc:
                logger.info("instrument list unavailable: %s", type(exc).__name__)
        if resolver:
            for base, item in resolver.data.get("nse_eq", {}).items():
                isin, series = (item.get("isin") or "").upper(), item.get("type")
                if isin in seen_isins or not is_equity_isin(isin) or (series and series not in NSE_SERIES):
                    continue
                names[f"{base}.NS"] = (item.get("name") or base, "NSE", series or "")
                nse[item["key"]] = f"{base}.NS"
                seen_isins.add(isin)
            for base, item in resolver.data.get("bse_eq", {}).items():
                isin = (item.get("isin") or "").upper()
                if isin in seen_isins or not is_equity_isin(isin):
                    continue
                names[f"{base}.BO"] = (item.get("name") or base, "BSE", item.get("type") or "")
                bse[item["key"]] = f"{base}.BO"
                seen_isins.add(isin)
        if not names:
            return
        self.names, self.nse_keys, self.bse_keys = names, nse, bse
        self.directory_at = now if nse else 0.0
        self.directory_full = bool(resolver and resolver.data.get("bse_eq"))
        self._stream_at = 0.0
        for symbol in [s for s in self.rows if s not in names]:
            del self.rows[symbol]

    def stream_keys(self) -> dict[str, str]:
        now = time.time()
        if self._stream and now - self._stream_at < STREAM_ORDER_SECONDS:
            return self._stream

        def traded_value(item: tuple[str, str]) -> float:
            row = self.rows.get(item[1])
            return -(row.ltp * row.volume) if row else 0.0
        ranked = sorted(self.nse_keys.items(), key=traded_value)[:MAX_STREAM_KEYS]
        self._stream = dict(ranked)
        self._stream_at = now if any(r.volume for r in self.rows.values()) else now - STREAM_ORDER_SECONDS + 30
        return self._stream

    def _trim_calls(self) -> int:
        cutoff = time.time() - 1800
        while self.calls and self.calls[0] < cutoff:
            self.calls.popleft()
        return len(self.calls)

    def interval(self, exchange: str = "NSE") -> float:
        phase = session_clock.phase()
        if phase == "closed":
            return 300.0
        if exchange == "BSE":
            return 60.0 if phase == "open" else 120.0
        if phase == "post-close":
            return 60.0
        if phase == "pre-open":
            return 10.0
        if upstox_feed.state.connected:
            return 15.0
        bse_calls = math.ceil(len(self.bse_keys) / MAX_KEYS) * 1800 / 60
        nse_calls = max(1, math.ceil(len(self.nse_keys) / MAX_KEYS))
        return max(4.0, nse_calls * 1800 / max(100.0, BUDGET_30MIN - bse_calls))

    def exchange_ready(self) -> bool:
        return bool(get_settings().upstox_access_token) and time.time() >= self.backoff_until

    async def _sweep(self, keys: dict[str, str], client: httpx.AsyncClient) -> int:
        items = list(keys)
        token = get_settings().upstox_access_token
        gate = asyncio.Semaphore(4)

        async def one(chunk: list[str]) -> int:
            async with gate:
                began = time.time()
                if began < self.backoff_until or self._trim_calls() >= HARD_LIMIT_30MIN:
                    return 0
                self.calls.append(began)
                response = await client.get(LTP_URL, params={"instrument_key": ",".join(chunk)},
                                            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
                if response.status_code == 429:
                    self.backoff_until = time.time() + 60
                    return 0
                response.raise_for_status()
                hits = 0
                for item in (response.json().get("data") or {}).values():
                    symbol = keys.get(item.get("instrument_token") or "")
                    if symbol and item.get("last_price"):
                        self.apply(symbol, item["last_price"], item.get("cp"), item.get("volume"), observed_at=began)
                        hits += 1
                return hits
        results = await asyncio.gather(*(one(items[i:i + MAX_KEYS]) for i in range(0, len(items), MAX_KEYS)),
                                       return_exceptions=True)
        failures = [r for r in results if isinstance(r, BaseException)]
        for exc in failures[:1]:
            logger.info("whole-market sweep failed: %s", type(exc).__name__)
        return sum(r for r in results if isinstance(r, int))

    def _due(self, exchange: str) -> bool:
        return time.time() - self.swept.get(exchange, 0.0) >= self.interval(exchange)

    async def ensure(self, client: httpx.AsyncClient | None = None) -> None:
        session_clock.ensure_holidays()
        if self.names and not self._due("NSE") and not (self.bse_keys and self._due("BSE")):
            return
        if self.lock.locked() and self.rows:
            return
        async with self.lock:
            await self.build_directory()
            owns = client is None
            if self.exchange_ready() and self.names:
                client = client or httpx.AsyncClient(timeout=8.0)
                try:
                    for exchange, keys in (("NSE", self.nse_keys), ("BSE", self.bse_keys)):
                        if keys and self._due(exchange):
                            self.swept[exchange] = time.time()
                            if await self._sweep(keys, client):
                                self.last_exchange_ok = time.time()
                finally:
                    if owns:
                        await client.aclose()
            stale_after = max(90.0, self.interval() * 3)
            if time.time() - self.last_exchange_ok > stale_after and time.time() - self.last_backup > 60:
                self.last_backup = time.time()
                self.swept["NSE"] = time.time()
                await self._backup()

    async def _backup(self) -> None:
        from app.services import india_screener

        try:
            snapshot = await asyncio.wait_for(india_screener.market_rows("EQ", max_age=60), timeout=60)
        except Exception as exc:
            logger.info("whole-market backup failed: %s", type(exc).__name__)
            return
        for item in snapshot.get("rows") or []:
            symbol = item["symbol"]
            self.names.setdefault(symbol, (item.get("name") or symbol, "NSE", item.get("series") or ""))
            self.apply(symbol, item.get("ltp"), item.get("previous_close"), item.get("volume"), item.get("quote_ts"),
                       observed_at=snapshot.get("scanned_at"), exchange=False)

    def source(self) -> str:
        return "exchange" if time.time() - self.last_exchange_ok < max(180.0, self.interval() * 3) else "market"

    def stats(self) -> dict:
        now = time.time()
        if self._stats and now - self._stats[0] < 0.8:
            return self._stats[1]
        up = down = flat = 0
        turnover = 0.0
        newest = 0.0
        for symbol, row in self.rows.items():
            if not symbol.endswith(".NS") or row.pct is None:
                continue
            if row.pct > 0:
                up += 1
            elif row.pct < 0:
                down += 1
            else:
                flat += 1
            turnover += row.ltp * row.volume
            newest = max(newest, row.seen)
        out = {"advancers": up, "decliners": down, "unchanged": flat, "total": up + down + flat,
               "turnover_cr": round(turnover / 1e7), "as_of": newest or None}
        self._stats = (now, out)
        return out

    def breadth(self) -> dict | None:
        stats = self.stats()
        if stats["total"] < 100 or not stats["as_of"] or time.time() - stats["as_of"] > max(180.0, self.interval() * 3):
            return None
        return {k: stats[k] for k in ("advancers", "decliners", "unchanged", "total")}

    def delta(self, since_ms: int = 0) -> dict:
        now_ms = int(time.time() * 1000)
        full = since_ms <= 0 or now_ms - since_ms > 15 * 60 * 1000
        floor = 0 if full else since_ms - OVERLAP_MS
        rows = [[s, r.ltp, r.pct, r.volume, r.ts] for s, r in self.rows.items() if full or r.changed > floor]
        out = {"seq": now_ms, "full": full, "rows": rows, "stats": self.stats(), "source": self.source(),
               "streaming": bool(upstox_feed.state.connected), "market_status": session_clock.describe(),
               "refresh_ms": int(1000 * (0.5 if upstox_feed.state.connected else min(self.interval(), 30.0)))}
        if full:
            out["names"] = {s: list(self.names[s]) for s, *_ in rows if s in self.names}
        return out


tape = Tape()
cache.quote_listeners.append(tape.on_quote)


async def run() -> None:
    while True:
        try:
            await tape.ensure()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.info("market tape refresh failed: %s", type(exc).__name__)
        await asyncio.sleep(1.0)
