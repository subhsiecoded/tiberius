import asyncio
import json
import time

import pytest

from app.services import cache, exchange_candles, live_quotes, poller, pubsub


@pytest.fixture(autouse=True)
def clean():
    cache._held.clear()
    cache.store._store.clear()
    yield
    cache._held.clear()
    cache.store._store.clear()


def q(ltp, feed="exchange", source="poll", ts=None, symbol="RELIANCE.NS"):
    return {"symbol": symbol, "ltp": ltp, "feed": feed, "source": source, "ts": ts or time.time()}


def test_a_backup_price_never_replaces_a_current_exchange_price():
    assert cache.publish_quote(q(1340.0), 5)
    assert not cache.publish_quote(q(1332.5, feed="market"), 5)
    assert cache.get_cached_quote("RELIANCE.NS")["ltp"] == 1340.0


def test_the_backup_takes_over_once_the_exchange_price_is_old(monkeypatch):
    now = time.time()
    monkeypatch.setattr(cache.time, "time", lambda: now)
    cache.publish_quote(q(1340.0, ts=now), 5)
    monkeypatch.setattr(cache.time, "time", lambda: now + 16)
    assert cache.publish_quote(q(1332.5, feed="market", ts=now + 16), 5)


def test_an_older_trade_cannot_overwrite_a_newer_one():
    now = time.time()
    cache.publish_quote(q(1340.0, source="stream", ts=now - 1), 120)
    assert not cache.publish_quote(q(1339.0, source="stream", ts=now - 9), 120)
    assert not cache.publish_quote(q(1339.0, ts=now - 1), 5)
    assert cache.publish_quote(q(1341.0, ts=now), 5)


def test_a_slow_reader_keeps_the_newest_ticks():
    broker = pubsub.PubSub()
    queue = asyncio.Queue(maxsize=3)
    broker.subscribe("ticks:X", queue)
    for n in range(10):
        broker.publish("ticks:X", str(n))
    assert [queue.get_nowait() for _ in range(3)] == ["7", "8", "9"]


def test_poller_asks_the_exchange_first(monkeypatch):
    asked = []

    async def get(symbols):
        asked.append(sorted(symbols))
        raise asyncio.CancelledError
    monkeypatch.setattr(live_quotes, "get", get)
    monkeypatch.setattr(poller.registry, "active_symbols", lambda: {"TCS.NS", "INFY.NS"})
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(poller.run(3, 5))
    assert asked == [["INFY.NS", "TCS.NS"]]


def candle(stamp, close=100.0):
    return [stamp, close, close + 1, close - 1, close, 500, 0]


class Reply:
    def __init__(self, rows, status=200):
        self.status_code, self._rows = status, rows

    def json(self):
        return {"status": "success", "data": {"candles": self._rows}}


class Client:
    def __init__(self, history, today):
        self.history, self.today, self.urls = history, today, []

    async def get(self, url, headers=None):
        self.urls.append(url)
        return self.today if "/intraday/" in url else self.history


@pytest.fixture
def token(monkeypatch):
    class S:
        upstox_access_token = "tok"
    monkeypatch.setattr(exchange_candles, "get_settings", lambda: S())
    monkeypatch.setattr(live_quotes, "key_for", lambda s: "NSE_EQ|INE002A01018" if s == "RELIANCE.NS" else None)
    monkeypatch.setitem(exchange_candles._state, "backoff_until", 0.0)


def test_intraday_candles_come_from_the_exchange_with_today_last(token):
    history = [candle(f"2026-12-23T15:{m:02d}:00+05:30") for m in (25, 20, 15)]
    today = [candle(f"2026-12-24T09:{m:02d}:00+05:30", 101.0) for m in (25, 20, 15)]
    client = Client(Reply(history), Reply(today))
    rows = asyncio.run(exchange_candles.get("RELIANCE.NS", "5m", client))
    assert [r["ts"] for r in rows] == sorted(r["ts"] for r in rows) and len(rows) == 6
    assert rows[-1]["close"] == 101.0 and "NSE_EQ%7CINE002A01018/minutes/5" in client.urls[0]


def test_bad_or_split_candles_fall_back(token):
    rows = [candle(f"2026-12-23T15:{m:02d}:00+05:30") for m in range(10, 16)]
    split = [candle("2026-12-24T09:15:00+05:30", 50.0)]
    assert asyncio.run(exchange_candles.get("RELIANCE.NS", "5m", Client(Reply(rows), Reply(split)))) is None
    assert asyncio.run(exchange_candles.get("RELIANCE.NS", "5m", Client(Reply([], 500), Reply([])))) is None
    assert asyncio.run(exchange_candles.get("RELIANCE.NS", "1d", Client(Reply(rows), Reply([])))) is None
    assert asyncio.run(exchange_candles.get("AAPL", "5m", Client(Reply(rows), Reply([])))) is None
    broken = {"data": {"candles": [["2026-12-24T09:15:00+05:30", 10, 5, 9, 8, 1, 0], "junk", ["x", 1, 2, 3, 4, 5]]}}
    assert exchange_candles.parse(json.loads(json.dumps(broken))) == []


def test_symbols_with_an_ampersand_are_real_stocks():
    from app.services import market_board
    from app.services.symbols import normalize_symbol
    assert normalize_symbol("m&m.ns") == "M&M.NS" and normalize_symbol("J&KBANK.NS") == "J&KBANK.NS"
    assert market_board._symbol_ok("M&M") and len(market_board.FALLBACK_NIFTY50) == 50
    assert normalize_symbol("<script>") is None
