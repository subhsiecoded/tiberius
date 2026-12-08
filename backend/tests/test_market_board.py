"""The market board: assembled from live ticks when streaming, Yahoo otherwise."""

import asyncio
import time

from app.services import market_board
from app.services.upstox import feed as upstox_feed


def _quote(symbol, ltp, pct, feed=None):
    q = {"symbol": symbol, "ltp": ltp, "change": ltp * pct / 100, "change_pct": pct, "volume": 1000, "ts": time.time()}
    if feed:
        q["feed"] = feed
    return q


def _reset(monkeypatch, quotes):
    market_board._board_cache.update(at=0.0, payload=None)
    from app.services import live_quotes
    live_quotes._cache.clear()
    live_quotes._wanted.clear()
    async def no_refresh(client=None):
        return None
    monkeypatch.setattr(market_board, "refresh_constituents", no_refresh)
    cache = {}
    monkeypatch.setattr(market_board, "get_cached_quote", lambda s: cache.get(s))
    monkeypatch.setattr(market_board, "publish_quote", lambda q, ttl_seconds=0: cache.__setitem__(q["symbol"], q))
    calls = {"n": 0}

    async def get_quotes(symbols):
        calls["n"] += 1
        return {s: quotes[s] for s in symbols if s in quotes}
    monkeypatch.setattr(market_board.market_data, "get_quotes", get_quotes)
    monkeypatch.setattr(live_quotes.market_data, "get_quotes", get_quotes)
    monkeypatch.setattr(live_quotes, "publish_quote", lambda q, ttl_seconds=0: cache.__setitem__(q["symbol"], q))
    monkeypatch.setattr(live_quotes, "get_cached_quote", lambda s: cache.get(s))
    return calls


def test_board_falls_back_to_yahoo_and_groups_the_heatmap(monkeypatch):
    members = market_board.constituents()
    quotes = {"^NSEI": _quote("^NSEI", 25000, 0.6), "^BSESN": _quote("^BSESN", 82000, 0.5),
              "^CNXIT": _quote("^CNXIT", 38000, 1.8), "^CNXMETAL": _quote("^CNXMETAL", 9000, -1.2)}
    for i, m in enumerate(members):
        quotes[m["symbol"]] = _quote(m["symbol"], 100 + i, (i % 7) - 3)
    calls = _reset(monkeypatch, quotes)
    upstox_feed.state.connected = False
    upstox_feed.state.error = None
    upstox_feed.state.subscribed = {}
    board = asyncio.run(market_board.build_board())
    assert [r["label"] for r in board["headline"]][:2] == ["Nifty 50", "Sensex"]
    assert [r["label"] for r in board["sectors"]] == ["IT", "Metal"]                 # strongest first
    assert sum(len(g["tiles"]) for g in board["heatmap"]) == len(members)
    breadth = board["breadth"]["nifty50"]
    assert breadth["advancers"] + breadth["decliners"] + breadth["unchanged"] == len(members)
    assert board["movers"]["gainers"][0]["change_pct"] == 3 and board["movers"]["losers"][0]["change_pct"] == -3
    assert board["feed"]["provider"] == "yahoo" and "15 minutes" in board["feed"]["note"]
    assert calls["n"] == 1
    asyncio.run(market_board.build_board())                                          # served from cache
    assert calls["n"] == 1


def test_board_prefers_live_exchange_ticks(monkeypatch):
    _reset(monkeypatch, {})
    upstox_feed.latest.clear()
    upstox_feed.latest["^NSEI"] = _quote("^NSEI", 25123.45, 0.9, feed="upstox")
    upstox_feed.state.connected = True
    upstox_feed.state.subscribed = {"^NSEI": "NSE_INDEX|Nifty 50"}
    upstox_feed.state.segment_status = {"NSE_EQ": "NORMAL_OPEN"}
    try:
        board = asyncio.run(market_board.build_board())
    finally:
        upstox_feed.state.connected = False
        upstox_feed.state.subscribed = {}
        upstox_feed.state.segment_status = {}
    nifty = board["headline"][0]
    assert nifty["ltp"] == 25123.45 and nifty["live"] is True
    assert board["market_status"] == {"label": "Open", "open": True, "source": "exchange"}
    assert board["feed"]["provider"] == "upstox" and board["feed"]["connected"]


def test_market_status_from_the_clock():
    from datetime import datetime
    ist = market_board.IST
    assert market_board.market_status(datetime(2026, 12, 7, 10, 0, tzinfo=ist))["label"] == "Open"
    assert market_board.market_status(datetime(2026, 12, 7, 9, 5, tzinfo=ist))["label"] == "Pre-open"
    assert market_board.market_status(datetime(2026, 12, 5, 11, 0, tzinfo=ist))["label"] == "Closed (weekend)"
    assert market_board.market_status(datetime(2026, 12, 7, 16, 0, tzinfo=ist))["label"] == "Closed"


def test_board_symbols_feed_the_live_subscription():
    symbols = market_board.board_symbols()
    assert {"^NSEI", "^BSESN", "^CNXIT", "RELIANCE.NS", "TMPV.NS"} <= symbols


def test_reads_nse_official_constituent_list(monkeypatch):
    csv_text = "Company Name,Industry,Symbol,Series,ISIN Code\n" + "\n".join(
        f"Company {i} Ltd.,Industry {i % 4},SYM{i},EQ,INE00{i}" for i in range(48)) + \
        "\nMahindra & Mahindra Ltd.,Automobile,M&M,EQ,INE101A01026\nBajaj Auto Ltd.,Automobile,BAJAJ-AUTO,EQ,INE917I01010\n"

    class Client:
        async def get(self, url):
            class R:
                text = csv_text
                def raise_for_status(self):
                    pass
            return R()

        async def aclose(self):
            pass
    market_board._constituents.update(rows=None, at=0.0, source="fallback")
    asyncio.run(market_board.refresh_constituents(Client()))
    rows = market_board.constituents()
    assert market_board._constituents["source"] == "NSE" and len(rows) == 49          # M&M can't be a ticker here
    assert rows[0] == {"symbol": "SYM0.NS", "name": "Company 0 Ltd.", "industry": "Industry 0"}
    assert rows[-1]["symbol"] == "BAJAJ-AUTO.NS"
    market_board._constituents.update(rows=None, at=0.0, source="fallback")
