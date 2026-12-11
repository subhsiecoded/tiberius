import asyncio
import math
import random
from datetime import datetime

import pytest

from app.services.advisor import horizons as hz, nlu, technicals
from app.services.advisor.horizons import Profile

IST = hz.IST


def quote(ltp, prev, high, low, open_=None, vol=2e6, vwap=None, buy=6e5, sell=4e5):
    return {"ltp": ltp, "prev_close": prev, "high": high, "low": low, "open": open_ or prev, "volume": vol,
            "avg_price": vwap, "total_buy_qty": buy, "total_sell_qty": sell, "change_pct": 100 * (ltp / prev - 1)}


def bars(n=40, start=100.0, drift=0.05, seed=1):
    rnd = random.Random(seed)
    out, p = [], start
    t0 = datetime(2026, 12, 9, 9, 15, tzinfo=IST).timestamp()
    for i in range(n):
        o = p
        p = max(1, p + drift + rnd.gauss(0, 0.08))
        out.append({"ts": t0 + 300 * i, "open": o, "high": max(o, p) + 0.05, "low": min(o, p) - 0.05, "close": p, "volume": 1e4})
    return out


@pytest.fixture(autouse=True)
def no_live_market(monkeypatch):
    async def none(force=False):
        return None
    monkeypatch.setattr(hz.market_state, "snapshot", none)


def test_profile_is_clamped_and_defaults():
    p = Profile.from_params("abc", "99", "reckless", 0)
    assert p.capital == 100_000 and p.risk_pct == 5.0 and p.appetite == "medium" and p.max_positions == 1
    assert Profile.from_params(None, "", None).risk_pct is None


def test_position_size_by_risk_and_cap():
    p = Profile(capital=200_000, risk_pct=1.0)
    s = hz.size_position(p, "swing", 500, 480)
    assert s["qty"] == 80 and s["risk_amount"] == 1600 and s["capital"] == 40_000     # cap 20% = 40k binds before 100 shares
    s = hz.size_position(p, "swing", 500, 400)
    assert s["qty"] == 20 and s["risk_amount"] == 2000                                 # 1% of 2 lakh at ₹100 risk
    assert hz.size_position(p, "longterm", 500, None)["risk_amount"] is None
    assert hz.size_position(p, "swing", 500, 500)["qty"] == 0


def test_quote_metrics_and_intraday_scoring():
    m = hz.quote_metrics(quote(104, 100, 104.5, 100.5, vwap=102.8), avg_volume=1e6, nifty_chg=0.3, minutes=120)
    assert m["chg"] == pytest.approx(4.0) and m["rs"] == pytest.approx(3.7) and m["range_pos"] > 0.85
    assert m["rvol"] > 2 and m["vs_vwap"] > 0
    assert hz.score_intraday(m, "long") > 0.4 and hz.score_intraday(m, "short") is None
    weak = hz.quote_metrics(quote(100.2, 100, 101, 99.5), 1e6, 0.5, 120)
    assert hz.score_intraday(weak, "long") is None
    circuit = hz.quote_metrics({**quote(120, 100, 120, 101), "upper_circuit": 120}, 1e6, 0.2, 120)
    assert hz.score_intraday(circuit, "long") is None


def test_intraday_read_and_idea_have_consistent_levels():
    b = bars(drift=0.06)
    r = hz.intraday_read(b)
    assert r["orh"] >= r["orl"] and r["vwap"] and r["atr"] > 0 and r["ema9"] > r["ema21"]
    ltp = b[-1]["close"]
    m = hz.quote_metrics(quote(ltp, 100, r["day_high"], r["day_low"], vwap=r["vwap"]), 1e6, 0.2, 200)
    idea = hz.build_intraday_idea("TCS.NS", "long", m, r, 0.2, 0.6)
    assert idea and idea["stop"] < idea["entry"] < idea["targets"][0] < idea["targets"][1]
    risk = idea["entry"] - idea["stop"]
    assert idea["targets"][1] - idea["entry"] == pytest.approx(2 * risk, abs=0.15)
    assert risk <= 0.025 * idea["entry"] + 0.05 and idea["time_exit"] == "15:15 IST"
    assert any("Exit by 15:15" in x for x in idea["risks"])


def test_short_idea_mirrors_long():
    b = bars(drift=-0.06, seed=3)
    r = hz.intraday_read(b)
    ltp = b[-1]["close"]
    m = hz.quote_metrics(quote(ltp, 100, r["day_high"], r["day_low"], vwap=r["vwap"], buy=3e5, sell=7e5), 1e6, -0.4, 200)
    idea = hz.build_intraday_idea("INFY.NS", "short", m, r, -0.4, 0.5)
    assert idea and idea["targets"][1] < idea["targets"][0] < idea["entry"] < idea["stop"]


def test_next_session_watchlist_wants_strong_closes():
    strong = hz.quote_metrics(quote(105, 100, 105.2, 100.2), 1e6, 0.2, 375)
    assert hz.build_next_session_idea("X.NS", strong, 2.0)["entry"] > 105
    assert hz.build_next_session_idea("X.NS", hz.quote_metrics(quote(101, 100, 103, 99), 1e6, 0, 375), 2.0) is None


def daily(n=320, drift=0.0012, seed=5, spike=False):
    rnd = random.Random(seed)
    p, out = 100.0, []
    for i in range(n):
        o = p
        p *= math.exp(drift + rnd.gauss(0, 0.012))
        out.append({"ts": 1_700_000_000 + 86400 * i, "open": o, "high": max(o, p) * 1.004, "low": min(o, p) * 0.996,
                    "close": p, "volume": 1e6 * (2.5 if spike and i == n - 1 else 1)})
    return out


def test_swing_setups_produce_valid_levels():
    found = 0
    for seed in range(40):
        t = technicals.read(daily(seed=seed, spike=True))
        s = hz.swing_setup({"_tech": t})
        if s:
            found += 1
            assert s["stop"] < s["entry"] < s["targets"][0] <= s["targets"][1]
            assert s["entry"] - s["stop"] <= 0.1 * s["entry"] + 0.1
    assert found >= 3
    assert hz.swing_setup({"_tech": technicals.read(daily(drift=-0.004, seed=2))}) is None


def test_scan_intraday_live_end_to_end(monkeypatch):
    rows = [{"symbol": f"S{i}.NS", "ltp": 100, "avg_turnover": 5e9, "volatility_pct": 30} for i in range(40)]

    async def universe():
        return rows, "test universe"

    async def get(symbols):
        out = {"^NSEI": {"ltp": 25000, "change_pct": 0.4}}
        for i, s in enumerate(symbols):
            if s.startswith("S"):
                up = i % 3 == 0
                out[s] = quote(104 if up else 99.6, 100, 104.3 if up else 100.4, 100.1 if up else 99.4, vol=3e7 if up else 1e7,
                               vwap=102.5 if up else 99.9)
        return out

    async def five(symbol, today):
        return bars(drift=0.06, seed=len(symbol))
    monkeypatch.setattr(hz, "_universe_rows", universe)
    monkeypatch.setattr(hz.live_quotes, "get", get)
    monkeypatch.setattr(hz.live_quotes, "session", lambda now=None: "open")
    monkeypatch.setattr(hz, "_bars_5m", five)
    res = asyncio.run(hz.scan_intraday(datetime(2026, 12, 9, 12, 0, tzinfo=IST)))
    assert res["mode"] == "live" and res["ideas"] and all(i["side"] == "long" for i in res["ideas"])
    assert res["market"]["advancers"] > 0 and "scanned 40 liquid stocks" in res["method"][0]


def test_advise_sizes_ideas_and_falls_back_on_failure(monkeypatch):
    hz._cache.clear()

    async def scanner(appetite):
        return {"mode": "live", "method": ["m"], "ideas": [{"symbol": "A.NS", "name": "A", "side": "long", "setup": "Breakout",
                                                            "entry": 200.0, "entry_note": "Buy above 200", "stop": 190.0, "targets": [215.0, 225.0],
                                                            "confidence": 60, "score": 1, "reasons": ["r"], "risks": ["x"]}]}

    async def regime_rows():
        return [], "t"
    monkeypatch.setitem(hz.SCANNERS, "swing", scanner)
    monkeypatch.setattr(hz, "_universe_rows", regime_rows)
    out = asyncio.run(hz.advise("swing", Profile(capital=100_000, risk_pct=1)))
    idea = out["ideas"][0]
    assert idea["qty"] == 100 and idea["risk_amount"] == 1000 and idea["rr"] == 2.5
    assert out["exposure"]["positions"] == 1 and "SEBI" in out["disclaimer"]
    assert "| **A** |" in hz.markdown(out)

    hz._cache.clear()

    async def broken(appetite):
        raise RuntimeError("provider down")
    monkeypatch.setitem(hz.SCANNERS, "positional", broken)
    out = asyncio.run(hz.advise("positional", Profile()))
    assert out["ideas"] == [] and "couldn't complete" in out["summary"]
    with pytest.raises(ValueError):
        asyncio.run(hz.advise("weekly", Profile()))


def test_longterm_builds_an_index_core_plan(monkeypatch):
    hz._cache.clear()

    async def scanner(appetite):
        return {"mode": "live", "method": [], "ideas": [{"symbol": f"L{i}.NS", "name": f"L{i}", "side": "long", "setup": "Quality compounder",
                                                         "entry": 1000.0, "entry_note": "Accumulate", "stop": None, "targets": [],
                                                         "confidence": 70 - i, "score": 1, "reasons": [], "risks": []} for i in range(8)]}

    async def rows():
        return [], "t"
    monkeypatch.setitem(hz.SCANNERS, "longterm", scanner)
    monkeypatch.setattr(hz, "_universe_rows", rows)
    out = asyncio.run(hz.advise("longterm", Profile(capital=500_000, appetite="medium", max_positions=4)))
    assert out["plan"]["core_index_pct"] == 55 and len(out["ideas"]) == 8
    assert sum(i["capital"] for i in out["ideas"]) <= 0.45 * 500_000 + 1


@pytest.mark.parametrize("text,kind", [
    ("intraday stocks for today", "intraday"), ("give me intraday trades", "intraday"), ("day trading ideas", "intraday"),
    ("swing trade ideas", "swing"), ("btst picks", "swing"), ("stocks to buy for the next few days", "swing"),
    ("positional picks", "positional"), ("best stocks for 3 months", "positional"),
])
def test_horizon_questions_route_to_the_scans(text, kind):
    q = nlu.parse(text)
    assert q.intent == "horizon" and q.term == kind


def test_explaining_intraday_stays_a_lesson():
    assert nlu.parse("what is intraday trading").intent != "horizon"
