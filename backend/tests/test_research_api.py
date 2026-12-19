import math
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from app.routers import research
from app.services import analytics

IST = timezone(timedelta(hours=5, minutes=30))


def make_candles(seed: float, n: int = 400, drift: float = 0.0004):
    start = datetime(2025, 1, 1, 15, 30, tzinfo=IST)
    price, out = 100.0 * seed, []
    for i in range(n):
        price *= 1 + drift + 0.012 * math.sin(i * 0.7 + seed)
        out.append({"ts": int((start + timedelta(days=i)).timestamp()), "open": price * 0.998, "high": price * 1.01,
                    "low": price * 0.99, "close": price, "volume": 1000})
    return out


@pytest.fixture
def client(monkeypatch):
    series = {"RELIANCE.NS": make_candles(1.0), "TCS.NS": make_candles(2.0), "^NSEI": make_candles(3.0, drift=0.0003)}

    async def fake_daily(symbol, history):
        return series.get(symbol, [])

    async def fake_live(symbols):
        return {s: {"ltp": series[s][-1]["close"], "prev_close": series[s][-2]["close"]} for s in symbols if s in series}

    async def fake_members():
        return {"RELIANCE.NS": {"name": "Reliance Industries Ltd.", "industry": "Oil Gas"},
                "TCS.NS": {"name": "Tata Consultancy Services Ltd.", "industry": "Information Technology"}}

    from app.routers import market
    from app.services.advisor import market_state
    monkeypatch.setattr(research, "_daily", fake_daily)
    monkeypatch.setattr(market, "_live", fake_live)
    monkeypatch.setattr(market_state, "index_members", fake_members)
    from app.main import settings
    monkeypatch.setattr(settings, "terminal_backend_token", None)
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test"), series


@pytest.mark.asyncio
async def test_compare_endpoint(client):
    c, series = client
    r = await c.get("/api/research/compare", params={"symbols": "RELIANCE.NS,TCS.NS", "range": "1y"})
    assert r.status_code == 200
    body = r.json()
    assert [row["symbol"] for row in body["rows"]] == ["RELIANCE.NS", "TCS.NS"]
    assert body["series"]["TCS.NS"][0][1] == 100
    r = await c.get("/api/research/compare", params={"symbols": "RELIANCE.NS"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_backtest_endpoint_matches_engine(client):
    c, series = client
    r = await c.get("/api/research/backtest/RELIANCE.NS", params={"strategy": "rsi", "period": 14, "low": 35, "high": 65, "cost": 0.2})
    assert r.status_code == 200
    body = r.json()
    direct = analytics.backtest(series["RELIANCE.NS"], "rsi", {"period": 14, "low": 35, "high": 65}, cost_pct=0.2)
    assert body["stats"] == direct["stats"] and body["buy_hold"] == direct["buy_hold"]
    bad = await c.get("/api/research/backtest/RELIANCE.NS", params={"strategy": "sma", "fast": 60, "slow": 50})
    assert bad.status_code == 422
    missing = await c.get("/api/research/backtest/NOPE.NS")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_portfolio_endpoint(client):
    c, series = client
    r = await c.get("/api/research/portfolio", params={"holdings": "RELIANCE.NS:10:90,TCS.NS:4:180"})
    assert r.status_code == 200, r.text
    body = r.json()
    value = 10 * series["RELIANCE.NS"][-1]["close"] + 4 * series["TCS.NS"][-1]["close"]
    assert body["summary"]["value"] == round(value, 2)
    assert body["risk"]["available"] and body["risk"]["benchmark"] == "Nifty 50"
    assert {h["name"] for h in body["holdings"]} == {"Reliance Industries Ltd.", "Tata Consultancy Services Ltd."}
    assert (await c.get("/api/research/portfolio", params={"holdings": "RELIANCE.NS"})).status_code == 422


def test_watch_points_are_factual():
    state = {"indices": [{"label": "Nifty 50", "ltp": 25012.5, "change_pct": -0.42}, {"label": "India VIX", "ltp": 12.1, "change_pct": 1.5}],
             "flows": {"fii": {"net_cr": -1234.5}, "dii": {"net_cr": 2100}, "date": "18-Dec-2026"},
             "derivatives": {"nifty": {"expiry": "2026-12-22", "days_to_expiry": 2, "pcr_oi": 0.92, "resistance_call_oi": 25500, "support_put_oi": 24800}},
             "global": [{"label": "Nasdaq", "change_pct": -1.8}, {"label": "Gold", "change_pct": 0.3}]}
    pts = research.watch_points(state, {"date": "2026-12-25", "name": "Christmas"}, [{"name": "Acme", "status": "open"}],
                                datetime(2026, 12, 19).date())
    assert pts[0] == "Nifty 50 down 0.42% at 25,012.50"
    assert "India VIX 12.10 (calm; +1.50%)" in pts
    assert "FIIs net sold ₹1,234 cr in cash on 18-Dec-2026" in pts
    assert "DIIs net bought ₹2,100 cr in cash on 18-Dec-2026" in pts
    assert any(p.startswith("Next Nifty expiry 2026-12-22 (2 days)") for p in pts)
    assert "IPOs open: Acme" in pts and "Market holiday on 2026-12-25: Christmas" in pts
