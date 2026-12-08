"""Exchange quotes on demand (Upstox REST), with Yahoo as the fallback."""

import asyncio
import time
from datetime import datetime

import httpx
import pytest

from app.services import live_quotes as lq

ORIGINAL_SESSION = lq.session
ROW = {"ohlc": {"open": 1330.0, "high": 1345.5, "low": 1322.1, "close": 1339.0},
       "depth": {"buy": [{"quantity": 120, "price": 1339.9, "orders": 3}, {"quantity": 50, "price": 1339.8, "orders": 1}],
                 "sell": [{"quantity": 80, "price": 1340.1, "orders": 2}, {"quantity": 40, "price": 1340.2, "orders": 1}]},
       "timestamp": "2026-12-08T10:15:02.120+05:30", "instrument_token": "NSE_EQ|INE002A01018", "symbol": "RELIANCE",
       "last_price": 1340.0, "volume": 4_200_000, "average_price": 1336.42, "oi": 0, "net_change": 1.0,
       "total_buy_quantity": 900_000, "total_sell_quantity": 750_000, "lower_circuit_limit": 1205.1,
       "upper_circuit_limit": 1472.9, "last_trade_time": "1797919502000"}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    lq._cache.clear(); lq._wanted.clear(); lq._calls.clear()
    lq._state.update(backoff_until=0.0, last_error=None, last_ok=0.0, source=None, newest_trade=0.0)
    store = {}
    monkeypatch.setattr(lq, "publish_quote", lambda q, ttl_seconds=0: store.__setitem__(q["symbol"], q))
    monkeypatch.setattr(lq, "get_cached_quote", lambda s: store.get(s))
    monkeypatch.setattr(lq, "_ensure_resolver", lambda: None)
    monkeypatch.setattr(lq, "session", lambda now=None: "open")
    yield


def settings(token):
    class S:
        upstox_access_token = token
        live_refresh_seconds = 1.0
    return lambda: S()


def test_parse_full_quote():
    q = lq.parse_quote("RELIANCE.NS", ROW)
    assert q["ltp"] == 1340.0 and q["prev_close"] == 1339.0 and q["change"] == 1.0
    assert q["change_pct"] == pytest.approx(0.075, abs=0.001)
    assert (q["open"], q["high"], q["low"]) == (1330.0, 1345.5, 1322.1)
    assert q["bid"] == 1339.9 and q["ask"] == 1340.1 and len(q["depth"]) == 2
    assert q["upper_circuit"] == 1472.9 and q["avg_price"] == 1336.42 and q["feed"] == "upstox"
    assert q["ts"] == pytest.approx(1797919502.0)


def test_index_keys_and_isins():
    assert lq.key_for("^NSEI") == "NSE_INDEX|Nifty 50" and lq.key_for("^BSESN") == "BSE_INDEX|SENSEX"
    assert lq.key_for("^INDIAVIX") == "NSE_INDEX|India VIX"
    lq.remember_isin("RELIANCE.NS", "INE002A01018")
    assert lq.key_for("reliance.ns") == "NSE_EQ|INE002A01018"
    assert lq.key_for("USDINR=X") is None


def test_upstox_first_yahoo_for_the_rest_and_one_call_per_second(monkeypatch):
    monkeypatch.setattr(lq, "get_settings", settings("tok"))
    lq.remember_isin("RELIANCE.NS", "INE002A01018")
    calls = {"upstox": 0, "yahoo": []}

    async def upstox(keyed, token):
        calls["upstox"] += 1
        assert keyed == {"RELIANCE.NS": "NSE_EQ|INE002A01018", "^NSEI": "NSE_INDEX|Nifty 50"}
        return {"RELIANCE.NS": lq.parse_quote("RELIANCE.NS", ROW),
                "^NSEI": {"symbol": "^NSEI", "ltp": 25900.0, "feed": "upstox"}}

    async def yahoo(symbols):
        calls["yahoo"].append(sorted(symbols))
        return {s: {"symbol": s, "ltp": 92.7} for s in symbols}
    monkeypatch.setattr(lq, "_upstox", upstox)
    monkeypatch.setattr(lq.market_data, "get_quotes", yahoo)

    out = asyncio.run(lq.get(["RELIANCE.NS", "^NSEI", "USDINR=X"]))
    assert out["RELIANCE.NS"]["feed"] == "upstox" and out["USDINR=X"]["ltp"] == 92.7
    assert calls == {"upstox": 1, "yahoo": [["USDINR=X"]]}
    asyncio.run(lq.get(["RELIANCE.NS"]))                       # within a second: served from cache
    assert calls["upstox"] == 1
    assert lq.health()["provider"] == "upstox"


def test_concurrent_requests_share_one_upstream_call(monkeypatch):
    monkeypatch.setattr(lq, "get_settings", settings("tok"))
    n = {"calls": 0}

    async def upstox(keyed, token):
        n["calls"] += 1
        await asyncio.sleep(0.05)
        return {s: {"symbol": s, "ltp": 1.0} for s in keyed}
    monkeypatch.setattr(lq, "_upstox", upstox)

    async def many():
        return await asyncio.gather(*(lq.get(["^NSEI", "^NSEBANK"]) for _ in range(10)))
    results = asyncio.run(many())
    assert n["calls"] == 1 and all(r["^NSEI"]["ltp"] == 1.0 for r in results)


def test_rate_limit_backs_off_to_yahoo(monkeypatch):
    monkeypatch.setattr(lq, "get_settings", settings("tok"))

    async def limited(keyed, token):
        lq._state["backoff_until"] = time.time() + 60
        raise httpx.HTTPError("rate limited")

    async def yahoo(symbols):
        return {s: {"symbol": s, "ltp": 2.0} for s in symbols}
    monkeypatch.setattr(lq, "_upstox", limited)
    monkeypatch.setattr(lq.market_data, "get_quotes", yahoo)
    assert asyncio.run(lq.get(["^NSEI"]))["^NSEI"]["ltp"] == 2.0
    assert not lq.upstox_ready() and lq.health()["provider"] == "yahoo"


def test_no_token_means_yahoo_with_an_honest_note(monkeypatch):
    monkeypatch.setattr(lq, "get_settings", settings(None))

    async def yahoo(symbols):
        return {s: {"symbol": s, "ltp": 3.0} for s in symbols}
    monkeypatch.setattr(lq.market_data, "get_quotes", yahoo)
    assert asyncio.run(lq.get(["TCS.NS"]))["TCS.NS"]["ltp"] == 3.0
    h = lq.health()
    assert h["provider"] == "yahoo" and "15 minutes" in h["note"]


def test_refresh_interval_follows_the_session(monkeypatch):
    monkeypatch.setattr(lq, "session", lambda now=None: "open")
    assert lq.refresh_seconds() == 1.0
    monkeypatch.setattr(lq, "session", lambda now=None: "closed")
    assert lq.refresh_seconds() == 30.0
    monkeypatch.setattr(lq, "session", lambda now=None: "open")
    lq._calls.extend([time.time()] * int(lq.BUDGET_30MIN * 0.9))
    assert lq.refresh_seconds() == 3.0                         # running hot: slow down before the limit


def test_session_clock():
    ist = lq.IST
    assert ORIGINAL_SESSION(datetime(2026, 12, 8, 9, 5, tzinfo=ist)) == "pre-open"
    assert ORIGINAL_SESSION(datetime(2026, 12, 8, 11, 0, tzinfo=ist)) == "open"
    assert ORIGINAL_SESSION(datetime(2026, 12, 8, 16, 0, tzinfo=ist)) == "closed"
    assert ORIGINAL_SESSION(datetime(2026, 12, 12, 11, 0, tzinfo=ist)) == "closed"      # Saturday


def test_board_is_pushed_to_socket_subscribers(monkeypatch):
    from app.services import market_board
    from app.services.pubsub import broker
    from app.ws import gateway

    builds = {"n": 0}

    async def build():
        builds["n"] += 1
        return {"headline": [{"symbol": "^NSEI", "ltp": 25000 + builds["n"]}], "refresh_ms": 500}
    monkeypatch.setattr(market_board, "build_board", build)

    async def scenario():
        queue = asyncio.Queue()
        broker.subscribe(gateway.BOARD_CHANNEL, queue)
        gateway._ensure_board_loop()
        first = await asyncio.wait_for(queue.get(), 2)
        second = await asyncio.wait_for(queue.get(), 2)
        broker.unsubscribe(gateway.BOARD_CHANNEL, queue)
        await asyncio.sleep(0.6)
        return first, second, gateway._board_task.done()
    import json
    first, second, stopped = asyncio.run(scenario())
    assert json.loads(first)["type"] == "board" and json.loads(second)["board"]["headline"][0]["ltp"] == 25002
    assert stopped                     # nobody watching: the loop ends by itself


def test_a_quiet_open_session_reads_as_a_holiday(monkeypatch):
    monkeypatch.setattr(lq, "get_settings", settings("tok"))
    lq._state["newest_trade"] = time.time() - 3600
    assert lq.quiet_session() and lq.refresh_seconds() == 30.0
    lq._state["newest_trade"] = time.time() - 5
    assert not lq.quiet_session() and lq.refresh_seconds() == 1.0
    lq._state["newest_trade"] = 0.0
