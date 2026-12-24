import asyncio
import json
import time

import pytest

from app.services import market_tape as mt
from app.services.nse_universe import universe
from app.services.upstox import feed as upstox_feed
from app.services.upstox import instruments

LISTED = [{"symbol": "RELIANCE", "ticker": "RELIANCE.NS", "name": "Reliance Industries", "series": "EQ", "isin": "INE002A01018"},
          {"symbol": "TCS", "ticker": "TCS.NS", "name": "Tata Consultancy", "series": "EQ", "isin": "INE467B01029"}]


@pytest.fixture
def tape(monkeypatch):
    class S:
        upstox_access_token = "tok"
    monkeypatch.setattr(mt, "get_settings", lambda: S())
    monkeypatch.setattr(universe, "_rows", LISTED)
    monkeypatch.setattr(universe, "_fetched_at", time.time())
    resolver = instruments.Resolver({
        "nse_eq": {"RELIANCE": {"key": "NSE_EQ|INE002A01018", "isin": "INE002A01018", "name": "RELIANCE", "type": "EQ"},
                   "SMALLCO": {"key": "NSE_EQ|INE111A01011", "isin": "INE111A01011", "name": "Small Co", "type": "SM"},
                   "GOLDBOND": {"key": "NSE_EQ|IN0020200013", "isin": "IN0020200013", "name": "Gold bond", "type": "GB"}},
        "bse_eq": {"RELIANCE": {"key": "BSE_EQ|INE002A01018", "isin": "INE002A01018", "name": "RELIANCE", "type": "A"},
                   "ONLYBSE": {"key": "BSE_EQ|INE222A01019", "isin": "INE222A01019", "name": "Only BSE", "type": "X"},
                   "DEBT1": {"key": "BSE_EQ|INE222A07019", "isin": "INE222A07019", "name": "Debenture", "type": "F"}},
        "bse_isin": {}, "indices": []})
    monkeypatch.setattr(instruments, "current", lambda: resolver)
    monkeypatch.setattr(mt.session_clock, "phase", lambda now=None: "open")
    monkeypatch.setattr(mt.session_clock, "ensure_holidays", lambda: None)
    monkeypatch.setattr(upstox_feed.state, "connected", False)
    return mt.Tape()


class Client:
    def __init__(self, prices, status=200):
        self.prices, self.status, self.calls = prices, status, []

    async def get(self, url, params=None, headers=None):
        keys = params["instrument_key"].split(",")
        self.calls.append(keys)
        client = self

        class R:
            status_code = client.status

            def raise_for_status(self):
                assert client.status < 400

            def json(self):
                return {"data": {k: {"instrument_token": k, "last_price": client.prices[k], "cp": 100.0, "volume": 1000, "ltq": 1}
                                 for k in keys if k in client.prices}}
        return R()


PRICES = {"NSE_EQ|INE002A01018": 110.0, "NSE_EQ|INE467B01029": 95.0, "NSE_EQ|INE111A01011": 100.0, "BSE_EQ|INE222A01019": 50.0}


def test_every_listed_share_is_covered_once(tape):
    client = Client(PRICES)
    asyncio.run(tape.ensure(client))
    assert set(tape.rows) == {"RELIANCE.NS", "TCS.NS", "SMALLCO.NS", "ONLYBSE.BO"}
    assert tape.rows["RELIANCE.NS"].pct == 10.0 and tape.source() == "exchange"
    assert tape.stats()["advancers"] == 1 and tape.stats()["decliners"] == 1 and tape.stats()["total"] == 3
    asyncio.run(tape.ensure(client))
    assert len(client.calls) == 2


def test_delta_only_sends_what_changed(tape):
    asyncio.run(tape.ensure(Client(PRICES)))
    first = tape.delta(0)
    assert first["full"] and len(first["rows"]) == 4 and first["names"]["ONLYBSE.BO"] == ["Only BSE", "BSE", "X"]
    for row in tape.rows.values():
        row.changed -= 60_000
    tape.apply("TCS.NS", 96.0, 100.0, 1200)
    later = tape.delta(first["seq"])
    assert not later["full"] and [r[:4] for r in later["rows"]] == [["TCS.NS", 96.0, -4.0, 1200]] and "names" not in later
    json.dumps(later)


def test_a_sweep_that_started_earlier_cannot_undo_a_tick(tape):
    tape.names["TCS.NS"] = ("Tata", "NSE", "EQ")
    began = time.time() - 1
    tape.on_light_tick("TCS.NS", {"ltpc": {"ltp": 97.0, "cp": 100.0, "ltt": int(time.time() * 1000)}})
    tape.apply("TCS.NS", 96.0, 100.0, 5000, observed_at=began)
    assert tape.rows["TCS.NS"].ltp == 97.0 and tape.rows["TCS.NS"].volume == 5000


def test_volume_resets_on_a_new_day(tape):
    tape.apply("TCS.NS", 96.0, 100.0, 900_000, observed_at=time.time() - 50_000)
    tape.apply("TCS.NS", 96.5, 96.0, 1_200)
    assert tape.rows["TCS.NS"].volume == 1_200


def test_backup_prices_do_not_replace_current_exchange_prices(tape):
    tape.apply("TCS.NS", 96.0, 100.0, 10)
    assert not tape.apply("TCS.NS", 91.0, 100.0, 10, exchange=False)
    assert tape.rows["TCS.NS"].ltp == 96.0


def test_rate_limit_backs_off_and_uses_the_backup(tape, monkeypatch):
    async def rows(series, max_age):
        return {"rows": [{"symbol": "TCS.NS", "name": "Tata", "series": "EQ", "ltp": 95.5, "previous_close": 100.0, "volume": 7,
                          "quote_ts": time.time()}], "scanned_at": time.time()}
    from app.services import india_screener
    monkeypatch.setattr(india_screener, "market_rows", rows)
    client = Client(PRICES, status=429)
    asyncio.run(tape.ensure(client))
    assert not tape.exchange_ready() and tape.source() == "market" and tape.rows["TCS.NS"].ltp == 95.5


def test_refresh_interval_stays_inside_the_rate_budget(tape):
    tape.nse_keys = {f"k{i}": f"S{i}.NS" for i in range(2900)}
    tape.bse_keys = {f"b{i}": f"B{i}.BO" for i in range(2800)}
    calls = 6 * 1800 / tape.interval("NSE") + 6 * 1800 / tape.interval("BSE")
    assert calls <= mt.BUDGET_30MIN + 1 and tape.interval("NSE") < 8


def test_stream_uses_light_mode_for_the_rest_of_the_market():
    sent = []
    light_ticks = []

    class Socket:
        async def send(self, raw):
            sent.append(json.loads(raw))

        def __aiter__(self):
            return self

        async def __anext__(self):
            await asyncio.sleep(0.05)
            raise StopAsyncIteration

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    class FakeResolver:
        size = 3

        def key_for(self, symbol):
            return {"TCS.NS": "K|TCS"}.get(symbol)

        def symbol_for(self, key):
            return None

    async def load(client):
        return FakeResolver()

    async def run():
        async def authorize(token, client):
            return "wss://x"
        original = upstox_feed.authorize
        upstox_feed.authorize = authorize
        try:
            task = asyncio.create_task(upstox_feed.stream(
                "tok", lambda: {"TCS.NS"}, None, connect=lambda *a, **k: Socket(), load_resolver=load,
                get_light=lambda: {"K|TCS": "TCS.NS", "K|INFY": "INFY.NS"}, on_light=lambda s, f: light_ticks.append(s)))
            await asyncio.sleep(0.15)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        finally:
            upstox_feed.authorize = original
            upstox_feed.state.subscribed = {}
            upstox_feed.state.light = 0
    asyncio.run(run())
    assert [(m["method"], m["data"]["mode"], m["data"]["instrumentKeys"]) for m in sent[:2]] == [
        ("sub", "full", ["K|TCS"]), ("sub", "ltpc", ["K|INFY"])]


def ticket(secret, **extra):
    from jose import jwt
    now = int(time.time())
    return jwt.encode({"scope": "market_ticks", "aud": "tiberius-ws", "iss": "tiberius-web", "jti": f"{now}-{len(extra)}-{time.time_ns()}",
                       "iat": now, "exp": now + 60, **extra}, secret, algorithm="HS256")


@pytest.mark.parametrize("claim,expected", [({"market": True}, True), ({}, False)])
def test_only_an_owner_ticket_opens_the_market_channel(monkeypatch, claim, expected):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.ws import gateway

    class S:
        terminal_ws_secret = "s" * 40
        frontend_origin = "https://tiberius.vercel.app"
        environment = "production"
    live = mt.Tape()

    async def ensure():
        return None
    live.ensure = ensure
    live.names["TCS.NS"] = ("Tata Consultancy", "NSE", "EQ")
    live.apply("TCS.NS", 96.0, 100.0, 10)
    monkeypatch.setattr(gateway, "get_settings", lambda: S())
    monkeypatch.setattr(gateway, "tape", live)
    monkeypatch.setattr(gateway, "HEARTBEAT_INTERVAL_SECONDS", 1.2)
    app = FastAPI()
    app.include_router(gateway.router)
    with TestClient(app).websocket_connect(f"/ws/ticks?ticket={ticket('s' * 40, **claim)}",
                                           headers={"origin": "https://tiberius.vercel.app"}) as ws:
        ws.send_text(json.dumps({"market": True}))
        first = json.loads(ws.receive_text())
        assert (first["type"] == "market") is expected
        if expected:
            assert first["rows"][0][:4] == ["TCS.NS", 96.0, -4.0, 10] and first["names"]["TCS.NS"][0] == "Tata Consultancy"
