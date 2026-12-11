import asyncio

import pytest

from app.services.advisor import horizons as hz
from app.services.advisor import market_state as ms


def row(sym, chg, mcap, turnover=5e8, ltp=100.0, dma50=95.0, dma200=90.0, hi=100.2, lo=60.0, rvol=1.0):
    return {"symbol": sym, "ltp": ltp, "change_pct": chg, "market_cap": mcap, "turnover": turnover, "average_volume": 1e6,
            "relative_volume": rvol, "fifty_day_average": dma50, "two_hundred_day_average": dma200,
            "fifty_two_week_high": hi, "fifty_two_week_low": lo}


def universe(up_bias=0.7, n=600):
    rows = []
    for i in range(n):
        chg = (1.2 if i % 10 < up_bias * 10 else -0.8) + (0.6 if i >= 250 else 0)
        rows.append(row(f"S{i}.NS", chg, 1e13 - i * 1e10, rvol=3.0 if i % 50 == 0 else 1.0))
    return rows


def test_parse_index_csv_maps_symbols_to_industries():
    text = "Company Name,Industry,Symbol,Series,ISIN Code\nBharat Electronics Ltd.,Capital Goods,BEL,EQ,INE263A01024\nM&M,Automobile,M&M,EQ,X\n,,,,\n"
    members = ms.parse_index_csv(text)
    assert members["BEL.NS"] == {"name": "Bharat Electronics Ltd.", "industry": "Capital Goods"}
    assert "M&M.NS" in members and len(members) == 2


def test_parse_flows_reads_fii_and_dii():
    payload = [{"category": "DII **", "date": "10-Dec-2026", "buyValue": "12,000.5", "sellValue": "10,000", "netValue": "2,000.5"},
               {"category": "FII/FPI *", "date": "10-Dec-2026", "buyValue": "9000", "sellValue": "11500", "netValue": "-2500"}]
    flows = ms.parse_flows(payload)
    assert flows["fii"]["net_cr"] == -2500 and flows["dii"]["net_cr"] == 2000.5 and flows["date"] == "10-Dec-2026"
    assert ms.parse_flows([{"category": "other"}]) is None


def test_breadth_segments_and_buckets():
    rows = universe()
    b = ms.breadth_stats(rows)
    assert b["total"] == 600 and b["advancers"] > b["decliners"]
    assert b["pct_above_200dma"] == 100.0 and b["new_52w_highs"] == 600
    buckets = ms.size_buckets(rows)
    assert buckets["S0.NS"] == "large" and buckets["S120.NS"] == "mid" and buckets["S300.NS"] == "small" and buckets["S550.NS"] == "micro"
    segs = {s["segment"]: s for s in ms.segment_stats(rows, buckets)}
    assert segs["small"]["median_change_pct"] > segs["large"]["median_change_pct"]


def test_industry_strength_orders_leaders_first():
    rows = [row("A1.NS", 2.0, 1e12), row("A2.NS", 1.5, 1e12), row("A3.NS", 1.0, 1e12),
            row("B1.NS", -2.0, 1e12), row("B2.NS", -1.0, 1e12), row("B3.NS", 0.5, 1e12)]
    members = {f"A{i}.NS": {"name": f"A{i}", "industry": "Capital Goods"} for i in (1, 2, 3)}
    members |= {f"B{i}.NS": {"name": f"B{i}", "industry": "Realty"} for i in (1, 2, 3)}
    inds = ms.industry_stats(rows, members)
    assert [g["industry"] for g in inds] == ["Capital Goods", "Realty"]
    assert inds[0]["leaders"][0]["symbol"] == "A1.NS" and inds[1]["laggards"][0]["symbol"] == "B1.NS"


def state_with(nifty=0.9, vix=12.5, pcr=1.15, fii=1500.0, us=0.6, up_bias=0.8):
    rows = universe(up_bias)
    buckets = ms.size_buckets(rows)
    state = {"session": "open", "indices": [{"label": "Nifty 50", "ltp": 25000, "change_pct": nifty},
                                            {"label": "India VIX", "ltp": vix, "change_pct": -3.0}],
             "breadth": ms.breadth_stats(rows), "segments": ms.segment_stats(rows, buckets),
             "industries": [{"industry": "Capital Goods", "strength": 1.5, "median_change_pct": 1.4, "pct_advancing": 80},
                            {"industry": "Realty", "strength": -1.2, "median_change_pct": -1.1, "pct_advancing": 25}],
             "derivatives": {"nifty": {"pcr_oi": pcr, "max_pain": 25000}},
             "flows": {"fii": {"net_cr": fii}, "dii": {"net_cr": 800.0}, "date": "10-Dec-2026"},
             "global": [{"label": "S&P 500 futures", "symbol": "ES=F", "change_pct": us},
                        {"label": "Brent crude", "symbol": "BZ=F", "change_pct": -0.5}]}
    state["regime"] = ms.regime(state)
    state["playbook"] = ms.playbook(state)
    return state


def test_regime_reads_a_strong_tape_as_risk_on_and_a_weak_one_as_risk_off():
    good = state_with()
    assert good["regime"]["key"] in ("risk_on", "constructive") and good["regime"]["score"] > 15
    assert good["regime"]["stance"]["favour"] == ["Capital Goods"] and good["regime"]["stance"]["avoid"] == ["Realty"]
    bad = state_with(nifty=-1.8, vix=24, pcr=0.6, fii=-4000, us=-1.5, up_bias=0.1)
    assert bad["regime"]["key"] in ("risk_off", "cautious") and bad["regime"]["score"] < -15
    assert bad["regime"]["stance"]["size_multiplier"] < 1
    assert "Capital protection" in bad["playbook"]["intraday"] or "Defensive" in bad["playbook"]["intraday"]
    assert ms.regime({})["score"] is None


def test_context_text_is_readable():
    state = state_with()
    state.update(as_of=1765350000, narrative="Nifty up.", leaders={}, news=[{"title": "Markets rally"}], coverage={})
    text = ms.context_text(state)
    assert "Regime:" in text and "Playbook" in text and "Capital Goods" in text


def idea(sym, side="long", conf=60, industry=None):
    return {"symbol": sym, "name": sym, "side": side, "setup": "Breakout", "entry": 100.0, "stop": 97.0,
            "targets": [103.0, 106.0], "entry_note": "Buy above 100", "confidence": conf, "reasons": ["base"], "risks": [],
            "industry": industry}


def test_apply_market_tilts_toward_strong_sectors_and_the_tape():
    good = state_with()
    out = hz.apply_market([idea("R.NS", conf=70, industry="Realty"), idea("C.NS", conf=60, industry="Capital Goods")], "swing", good)
    assert out[0]["symbol"] == "C.NS" and any("tailwind" in r for r in out[0]["reasons"])
    assert any("headwind" in r for r in out[1]["risks"])
    bad = state_with(nifty=-1.8, vix=24, pcr=0.6, fii=-4000, us=-1.5, up_bias=0.1)
    mixed = hz.apply_market([idea("L.NS", conf=70), idea("S.NS", side="short", conf=60)], "intraday", bad)
    assert mixed[0]["side"] == "short" and any("Against the market" in r for r in mixed[1]["risks"])
    assert hz.apply_market([idea("X.NS")], "swing", None)[0]["confidence"] == 60


def test_advise_cuts_size_and_slots_in_a_weak_market(monkeypatch):
    hz._cache.clear()
    bad = state_with(nifty=-1.8, vix=24, pcr=0.6, fii=-4000, us=-1.5, up_bias=0.1)

    async def scanner(appetite):
        return {"mode": "live", "method": [], "ideas": [idea(f"I{i}.NS", conf=60 - i) for i in range(6)]}

    async def snap(force=False):
        return bad
    monkeypatch.setitem(hz.SCANNERS, "swing", scanner)
    monkeypatch.setattr(hz.market_state, "snapshot", snap)
    weak = asyncio.run(hz.advise("swing", hz.Profile(capital=1_000_000, risk_pct=1.0, max_positions=5)))
    assert weak["exposure"]["slots"] < 5 and weak["exposure"]["slots_note"]
    assert weak["ideas"][0]["risk_pct"] < 1.0 and weak["ideas"][0]["size_note"]
    assert weak["market_state"]["label"] in ("Risk-off", "Cautious") and weak["market_state"]["playbook"]
    assert "Playbook for this market" in hz.markdown(weak)


def test_snapshot_serves_cache_and_recovers(monkeypatch):
    calls = []

    async def build():
        calls.append(1)
        return {"session": "open", "as_of": 1.0}
    monkeypatch.setattr(ms, "_build", build)
    monkeypatch.setattr(ms, "session_now", lambda now=None: "open")
    ms._state.update(at=0.0, value=None, task=None)
    first = asyncio.run(ms.snapshot())
    second = asyncio.run(ms.snapshot())
    assert first["session"] == "open" and second is first and len(calls) == 1

    async def boom():
        raise RuntimeError("down")
    monkeypatch.setattr(ms, "_build", boom)
    ms._state["at"] = 0.0
    assert asyncio.run(ms.snapshot(force=True))["stale"] is True
    ms._state.update(at=0.0, value=None, task=None)
    with pytest.raises(RuntimeError):
        asyncio.run(ms.snapshot())
