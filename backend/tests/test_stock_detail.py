from datetime import datetime, timedelta, timezone

from app.services import stock_detail as sd

IST = timezone(timedelta(hours=5, minutes=30))


def _candles(days: int, start: datetime) -> list[dict]:
    return [{"ts": (start + timedelta(days=i)).isoformat(), "open": 100 + i, "high": 102 + i, "low": 98 + i, "close": 101 + i,
             "volume": 1000} for i in range(days)]


def test_pivots_use_the_last_completed_session():
    today = datetime(2026, 12, 16, 10, 0, tzinfo=IST)
    rows = _candles(5, today - timedelta(days=4))
    piv = sd.pivots(rows, now=today)
    assert piv["basis"] == "2026-12-15"
    h, l, c = 105, 101, 104
    p = (h + l + c) / 3
    assert piv["pivot"] == round(p, 2)
    assert piv["r1"] == round(2 * p - l, 2) and piv["s1"] == round(2 * p - h, 2)
    assert piv["s3"] < piv["s2"] < piv["s1"] < piv["pivot"] < piv["r1"] < piv["r2"] < piv["r3"]
    assert sd.pivots(rows[:1], now=today) is None


def test_extra_indicators_cover_long_averages_macd_atr_and_bands():
    rows = _candles(260, datetime(2025, 1, 1, tzinfo=IST))
    out = sd.extra_indicators(rows)
    assert out["sma50"] == round(sum(r["close"] for r in rows[-50:]) / 50, 2)
    assert out["sma200"] < out["sma50"]
    assert out["macd"] > 0 and "macd_signal" in out
    assert out["atr14"] == 4.0
    assert out["bb_lower"] < rows[-1]["close"] <= out["bb_upper"] + 1


def test_technical_read_labels_and_distance_from_averages():
    stats = {"last_close": 110.0, "return_pct": {"3m": 5.0}, "pct_below_52w_high": -2.0,
             "technicals": {"sma20": 100.0, "rsi14": 72.0, "ema12": 105.0, "ema26": 102.0}}
    tech = sd.technical_read(stats, 110.0, _candles(260, datetime(2025, 1, 1, tzinfo=IST)))
    assert tech["rsi_label"] == "overbought"
    assert tech["vs_sma20_pct"] == 10.0
    assert tech["trend"] == "uptrend"
    assert "latest_close" not in tech


def test_peers_come_from_the_same_industry_sorted_by_size():
    members = {"A.NS": {"industry": "IT", "name": "Alpha"}, "B.NS": {"industry": "IT", "name": "Beta"},
               "C.NS": {"industry": "IT", "name": "Gamma"}, "D.NS": {"industry": "Banks", "name": "Delta"}}
    rows = [{"symbol": "A.NS", "ltp": 1, "market_cap": 5}, {"symbol": "B.NS", "ltp": 2, "market_cap": 9, "trailing_pe": 20.123},
            {"symbol": "C.NS", "ltp": 3, "market_cap": 7}, {"symbol": "D.NS", "ltp": 4, "market_cap": 99}]
    peers = sd.peers_from(rows, "A.NS", "IT", members)
    assert [p["symbol"] for p in peers] == ["B.NS", "C.NS"]
    assert peers[0]["name"] == "Beta" and peers[0]["pe"] == 20.12
    assert sd.peers_from(rows, "A.NS", None, members) == []
