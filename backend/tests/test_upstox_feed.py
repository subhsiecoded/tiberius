"""Upstox live feed: protobuf decoding, instrument resolution, streaming with a fake socket."""

import asyncio
import gzip
import io
import json
import struct

import pytest

from app.services.upstox import feed as upstox_feed
from app.services.upstox import instruments
from app.services.upstox.protobuf import decode_feed_response


# ── a tiny protobuf encoder for building real wire-format frames ─────────

def _varint(n: int) -> bytes:
    n &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def v(field: int, n: int) -> bytes:
    return _varint(field << 3) + _varint(n)


def d(field: int, x: float) -> bytes:
    return _varint(field << 3 | 1) + struct.pack("<d", x)


def m(field: int, payload: bytes) -> bytes:
    return _varint(field << 3 | 2) + _varint(len(payload)) + payload


def s(field: int, text: str) -> bytes:
    return m(field, text.encode())


def ltpc(ltp, ltt, ltq, cp):
    return d(1, ltp) + v(2, ltt) + v(3, ltq) + d(4, cp)


def equity_feed(ltp, cp, ts):
    quotes = b"".join(m(1, v(1, 100 * (i + 1)) + d(2, ltp - 0.05 * (i + 1)) + v(3, 90 * (i + 1)) + d(4, ltp + 0.05 * (i + 1)))
                      for i in range(5))
    day = m(1, s(1, "1d") + d(2, cp + 3) + d(3, ltp + 10) + d(4, cp - 5) + d(5, ltp) + v(6, 123456) + v(7, ts))
    minute = m(1, s(1, "I1") + d(2, ltp) + d(3, ltp + 1) + d(4, ltp - 1) + d(5, ltp) + v(6, 10) + v(7, ts))
    market_ff = m(1, ltpc(ltp, ts, 25, cp)) + m(2, quotes) + m(4, day + minute) + d(5, ltp - 1.5) + v(6, 987654) \
        + d(9, 120000) + d(10, 80000)
    return m(2, m(1, market_ff)) + v(4, 1)


def index_feed(ltp, cp, ts):
    return m(2, m(2, m(1, ltpc(ltp, ts, 0, cp)) + m(2, m(1, s(1, "1d") + d(2, cp) + d(3, ltp + 50) + d(4, cp - 40) + d(5, ltp)))))


def response(kind, feeds=None, current_ts=None, segments=None):
    body = v(1, kind)
    for key, feed in (feeds or {}).items():
        body += m(2, s(1, key) + m(2, feed))
    if current_ts:
        body += v(3, current_ts)
    if segments:
        info = b"".join(m(1, s(1, seg) + (v(2, status) if status else b"")) for seg, status in segments.items())
        body += m(4, info)
    return body


# ── decoding ──────────────────────────────────────────────────────────────

def test_decodes_market_info_live_equity_and_index_feeds():
    info = decode_feed_response(response(2, current_ts=1765100000000, segments={"NSE_EQ": 2, "BSE_EQ": 0}))
    assert info["type"] == "market_info"
    assert info["segment_status"] == {"NSE_EQ": "NORMAL_OPEN", "BSE_EQ": "PRE_OPEN_START"}   # 0 omitted on the wire

    msg = decode_feed_response(response(1, {"NSE_EQ|INE002A01018": equity_feed(1512.5, 1500.0, 1765100000123),
                                            "NSE_INDEX|Nifty 50": index_feed(25010.0, 24900.0, 1765100000456)},
                                        current_ts=1765100000500))
    assert msg["type"] == "live_feed" and msg["current_ts"] == 1765100000500
    tick = upstox_feed.to_tick("RELIANCE.NS", "NSE_EQ|INE002A01018", msg["feeds"]["NSE_EQ|INE002A01018"])
    assert tick["ltp"] == 1512.5 and tick["prev_close"] == 1500.0
    assert tick["change"] == 12.5 and tick["change_pct"] == pytest.approx(0.833, abs=1e-3)
    assert tick["open"] == 1503.0 and tick["high"] == 1522.5 and tick["low"] == 1495.0   # the "1d" bar, not "I1"
    assert tick["volume"] == 987654 and tick["avg_price"] == 1511.0
    assert len(tick["depth"]) == 5 and tick["depth"][0] == {"bid_qty": 100, "bid": 1512.45, "ask": 1512.55, "ask_qty": 90}
    assert tick["bid"] == 1512.45 and tick["ask_size"] == 90 and tick["exchange"] == "NSE"
    assert tick["total_buy_qty"] == 120000 and tick["ts"] == pytest.approx(1765100000.123)

    index = upstox_feed.to_tick("^NSEI", "NSE_INDEX|Nifty 50", msg["feeds"]["NSE_INDEX|Nifty 50"])
    assert index["ltp"] == 25010.0 and index["high"] == 25060.0 and "depth" not in index


# ── instrument resolution ─────────────────────────────────────────────────

MASTER = [
    {"segment": "NSE_EQ", "instrument_key": "NSE_EQ|INE002A01018", "trading_symbol": "RELIANCE", "isin": "INE002A01018", "name": "RELIANCE INDUSTRIES LTD"},
    {"segment": "NSE_EQ", "instrument_key": "NSE_EQ|INE467B01029", "trading_symbol": "TCS", "isin": "INE467B01029"},
    {"segment": "NSE_FO", "instrument_key": "NSE_FO|36702", "trading_symbol": "NIFTY 25 DEC FUT"},
    {"segment": "BSE_EQ", "instrument_key": "BSE_EQ|INE467B01029", "trading_symbol": "TCS", "isin": "INE467B01029"},
    {"segment": "BSE_EQ", "instrument_key": "BSE_EQ|500325", "trading_symbol": "RELIANCEIND", "isin": "INE002A01018"},
    {"segment": "NSE_INDEX", "instrument_key": "NSE_INDEX|Nifty 50", "name": "Nifty 50", "trading_symbol": "NIFTY"},
    {"segment": "NSE_INDEX", "instrument_key": "NSE_INDEX|Nifty Bank", "name": "Nifty Bank", "trading_symbol": "BANKNIFTY"},
    {"segment": "BSE_INDEX", "instrument_key": "BSE_INDEX|SENSEX", "name": "SENSEX", "trading_symbol": "SENSEX"},
]


def test_streams_the_master_in_small_chunks_and_keeps_only_equities_and_indices():
    raw = io.BytesIO(json.dumps(MASTER, indent=1).encode())
    rows = list(instruments.iter_json_array(raw, chunk_size=17))      # objects split across many chunks
    assert len(rows) == len(MASTER)
    data = instruments.compact(rows)
    assert set(data["nse_eq"]) == {"RELIANCE", "TCS"} and "NSE_FO|36702" not in json.dumps(data)


def test_resolves_nse_bse_by_symbol_or_isin_and_indices_by_name():
    resolver = instruments.Resolver(instruments.compact(MASTER))
    assert resolver.key_for("RELIANCE.NS") == "NSE_EQ|INE002A01018"
    assert resolver.key_for("TCS.BO") == "BSE_EQ|INE467B01029"
    assert resolver.key_for("RELIANCE.BO") == "BSE_EQ|500325"            # different BSE symbol, matched by ISIN
    assert resolver.key_for("^NSEI") == "NSE_INDEX|Nifty 50"
    assert resolver.key_for("^BSESN") == "BSE_INDEX|SENSEX"
    assert resolver.key_for("^CNXIT") is None and resolver.key_for("AAPL") is None
    assert resolver.symbol_for("BSE_EQ|500325") == "RELIANCE.BO"


def test_load_uses_the_daily_disk_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(instruments, "CACHE_FILE", tmp_path / "upstox.json")
    calls = {"n": 0}

    async def fake_download(client):
        calls["n"] += 1
        return instruments.compact(MASTER)
    monkeypatch.setattr(instruments, "_download", fake_download)
    instruments.set_resolver(None)
    first = asyncio.run(instruments.load(client=object()))
    instruments.set_resolver(None)
    second = asyncio.run(instruments.load(client=object()))
    assert calls["n"] == 1 and first.key_for("TCS.NS") == second.key_for("TCS.NS")
    instruments.set_resolver(None)


def test_gzip_round_trip(tmp_path):
    path = tmp_path / "NSE.json.gz"
    with gzip.open(path, "wt") as handle:
        json.dump(MASTER, handle)
    with gzip.open(path, "rb") as raw:
        assert len(list(instruments.iter_json_array(raw))) == len(MASTER)


# ── the stream, against a fake Upstox socket ──────────────────────────────

class FakeSocket:
    def __init__(self, frames):
        self.frames = frames
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send(self, data):
        self.sent.append(data)

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        await asyncio.sleep(0.05)                  # let the first subscription go out
        for frame in self.frames:
            yield frame
        await asyncio.sleep(0.2)


class FakeClient:
    async def get(self, url, headers=None, timeout=None):
        assert headers["Authorization"] == "Bearer analytics-token"
        class R:
            status_code = 200
            def raise_for_status(self):
                pass
            def json(self):
                return {"status": "success", "data": {"authorized_redirect_uri": "wss://feed.example/v3?code=x"}}
        return R()

    async def aclose(self):
        pass


def test_stream_subscribes_decodes_merges_and_reports_health(monkeypatch):
    asyncio.run(_stream_scenario(monkeypatch))


async def _stream_scenario(monkeypatch):
    now_ms = 1765100000000
    frames = [
        response(2, current_ts=now_ms, segments={"NSE_EQ": 2, "NSE_INDEX": 2, "BSE_EQ": 2}),
        response(1, {"NSE_EQ|INE002A01018": equity_feed(1512.5, 1500.0, now_ms)}, current_ts=now_ms),
        response(1, {"NSE_EQ|INE002A01018": m(1, ltpc(1513.0, now_ms + 900, 5, 1500.0)),          # ltpc-only update
                     "NSE_INDEX|Nifty 50": index_feed(25010.0, 24900.0, now_ms)}, current_ts=now_ms + 1000),
    ]
    sock = FakeSocket(frames)
    resolver = instruments.Resolver(instruments.compact(MASTER))

    async def load_resolver(client):
        return resolver

    monkeypatch.setattr(upstox_feed.time, "time", lambda: (now_ms + 1012) / 1000)
    ticks = []

    async def on_tick(tick):
        ticks.append(tick)

    upstox_feed.latest.clear()
    task = asyncio.create_task(upstox_feed.stream(
        "analytics-token", lambda: {"RELIANCE.NS", "^NSEI", "BTC-USD"}, on_tick,
        client=FakeClient(), connect=lambda uri, **kw: sock, load_resolver=load_resolver))
    for _ in range(50):
        await asyncio.sleep(0.01)
        if len(ticks) >= 3:
            break
    assert upstox_feed.covers("RELIANCE.NS") and not upstox_feed.covers("BTC-USD")
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    request = json.loads(sock.sent[0].decode())            # binary frame, as Upstox requires
    assert isinstance(sock.sent[0], bytes) and request["method"] == "sub" and request["data"]["mode"] == "full"
    assert set(request["data"]["instrumentKeys"]) == {"NSE_EQ|INE002A01018", "NSE_INDEX|Nifty 50"}

    reliance = [t for t in ticks if t["symbol"] == "RELIANCE.NS"]
    assert reliance[-1]["ltp"] == 1513.0 and reliance[-1]["depth"][0]["bid"] == 1512.45   # depth kept from the full update
    assert reliance[-1]["feed"] == "upstox" and reliance[-1]["source"] == "stream"
    health = upstox_feed.state.snapshot()
    assert health["segments"]["NSE_EQ"] == "NORMAL_OPEN" and health["subscribed"] == 2
    assert health["latency_ms"]["p50"] is not None and not upstox_feed.state.connected


def test_instrument_cache_falls_back_to_temp_on_read_only_hosts(tmp_path, monkeypatch):
    read_only = tmp_path / "var" / "task" / "data"
    read_only.mkdir(parents=True)
    monkeypatch.setattr(instruments, "CACHE_FILE", read_only / "upstox_instruments.json")
    monkeypatch.setattr(instruments.os, "access", lambda path, mode: "var" not in str(path))   # Vercel: code dir is read-only
    monkeypatch.setattr(instruments.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    path = instruments.cache_file()
    assert path == tmp_path / "tmp" / "tiberius" / "upstox_instruments.json"


def test_feed_sends_the_token_and_explains_a_403_refusal(monkeypatch):
    asyncio.run(_refused_scenario(monkeypatch))


async def _refused_scenario(monkeypatch):
    seen = {}

    class Refused(Exception):
        status_code = 403

    def connect(uri, **kw):
        seen.update(kw)
        raise Refused("server rejected WebSocket connection: HTTP 403")

    async def load_resolver(client):
        return instruments.Resolver(instruments.compact(MASTER))

    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        raise asyncio.CancelledError

    monkeypatch.setattr(upstox_feed.asyncio, "sleep", fake_sleep)
    with pytest.raises(asyncio.CancelledError):
        await upstox_feed.stream("analytics-token", lambda: {"RELIANCE.NS"}, lambda t: None,
                                 client=FakeClient(), connect=connect, load_resolver=load_resolver)
    assert seen["extra_headers"]["Authorization"] == "Bearer analytics-token"
    assert "2 feed connections" in upstox_feed.state.error and sleeps == [upstox_feed.REFUSED_BACKOFF]
