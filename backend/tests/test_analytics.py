import math
from datetime import datetime, timedelta, timezone

import pytest

from app.services import analytics as an

IST = timezone(timedelta(hours=5, minutes=30))


def bars(closes, opens=None, start="2024-01-01"):
    day = datetime.fromisoformat(start).replace(hour=15, minute=30, tzinfo=IST)
    out = []
    for i, c in enumerate(closes):
        o = opens[i] if opens else c
        out.append({"ts": int((day + timedelta(days=i)).timestamp()), "open": o, "high": max(o, c) * 1.01,
                    "low": min(o, c) * 0.99, "close": c, "volume": 1000})
    return out


def test_rsi_matches_hand_computed_wilder_smoothing():
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28,
              46.00, 46.03]
    r = an.rsi(closes, 14)
    assert r[13] is None
    ag, al = 3.34 / 14, 1.40 / 14
    assert r[14] == pytest.approx(100 - 100 / (1 + ag / al), abs=1e-9)
    assert round(r[14], 2) == 70.46
    ag, al = ag * 13 / 14, (al * 13 + 0.28) / 14
    assert r[15] == pytest.approx(100 - 100 / (1 + ag / al), abs=1e-9)
    ag, al = (ag * 13 + 0.03) / 14, al * 13 / 14
    assert r[16] == pytest.approx(100 - 100 / (1 + ag / al), abs=1e-9)
    assert an.rsi([float(i) for i in range(1, 30)], 14)[-1] == 100.0


def test_sma_and_ema():
    assert an.sma([1, 2, 3, 4, 5], 3) == [None, None, 2, 3, 4]
    e = an.ema([1, 2, 3, 4, 5], 3)
    assert e[:2] == [None, None] and e[2] == 2 and e[3] == pytest.approx(3) and e[4] == pytest.approx(4)


def test_percentile_and_drawdown():
    assert an.percentile([1, 2, 3, 4, 5], 0.25) == 2
    assert an.percentile([10, 0], 0.05) == pytest.approx(0.5)
    dd = an.max_drawdown([100, 120, 90, 130, 104], ["a", "b", "c", "d", "e"])
    assert dd == {"pct": -25.0, "peak": "b", "trough": "c"}


def test_buy_and_hold_backtest_matches_hand_calculation():
    closes = [100 + i for i in range(80)]
    opens = [c - 0.5 for c in closes]
    out = an.backtest(bars(closes, opens), "buyhold", cost_pct=0.1, capital=100000)
    first_open = opens[1]
    expected = 100000 * (1 - 0.001) / first_open * closes[-1]
    assert out["stats"]["final_value"] == pytest.approx(expected, abs=0.006)
    assert out["stats"]["return_pct"] == round((expected / 100000 - 1) * 100, 2)
    assert out["buy_hold"]["final_value"] == pytest.approx(expected, abs=0.006)
    assert out["stats"]["exposure_pct"] == 100.0


def test_backtest_fills_next_open_never_same_close():
    closes = [100.0] * 40 + [100.0 + 5 * i for i in range(1, 41)] + [300.0 - 10 * i for i in range(1, 30)]
    opens = [c + 1 for c in closes]
    out = an.backtest(bars(closes, opens), "sma", {"fast": 5, "slow": 20}, cost_pct=0)
    first = out["trades"][0]
    entry_index = next(i for i, b in enumerate(bars(closes, opens)) if an.day_of(b["ts"]) == first["entry"])
    assert first["entry_px"] == round(opens[entry_index], 2)
    f, s = an.sma(closes, 5), an.sma(closes, 20)
    signal_day = entry_index - 1
    assert f[signal_day] > s[signal_day]
    assert not (f[signal_day - 1] > s[signal_day - 1])


def test_costs_reduce_returns():
    closes = [100 + 10 * math.sin(i / 5) + i * 0.2 for i in range(300)]
    free = an.backtest(bars(closes), "sma", {"fast": 5, "slow": 20}, cost_pct=0)
    paid = an.backtest(bars(closes), "sma", {"fast": 5, "slow": 20}, cost_pct=0.5)
    assert free["stats"]["trades"] == paid["stats"]["trades"] > 3
    assert paid["stats"]["final_value"] < free["stats"]["final_value"]


def test_backtest_rejects_bad_params():
    with pytest.raises(ValueError):
        an.backtest(bars([100.0] * 100), "sma", {"fast": 50, "slow": 20})
    with pytest.raises(ValueError):
        an.backtest(bars([100.0] * 100), "nope")
    assert "error" in an.backtest(bars([100.0] * 30), "buyhold")


def test_compare_rebases_to_100_and_correlates():
    a = {f"2024-01-{i:02d}": 100 + i for i in range(1, 29)}
    b = {f"2024-01-{i:02d}": 2 * (100 + i) for i in range(1, 29)}
    out = an.compare({"A": a, "B": b})
    assert out["series"]["A"][0][1] == 100 and out["series"]["B"][-1][1] == pytest.approx(128 / 101 * 100, abs=1e-3)
    assert out["correlation"]["matrix"][0][1] == 1.0
    assert out["rows"][0]["return_pct"] == round((128 / 101 - 1) * 100, 2)


def test_portfolio_matches_independent_math():
    days = [f"2024-{m:02d}-{d:02d}" for m in range(1, 5) for d in range(1, 29)]
    bench = {d: 100 * (1 + 0.01 * math.sin(i)) * (1.001 ** i) for i, d in enumerate(days)}
    a = {d: 2 * v for d, v in bench.items()}
    b = {d: 50 + 5 * math.cos(i / 3) for i, d in enumerate(days)}
    holdings = [{"symbol": "A", "qty": 10, "avg": 150}, {"symbol": "B", "qty": 40, "avg": 60}]
    out = an.portfolio(holdings, {"A": a, "B": b}, bench, sectors={"A": "Banks", "B": "IT"})
    last = days[-1]
    value = 10 * a[last] + 40 * b[last]
    assert out["summary"]["value"] == round(value, 2)
    assert out["summary"]["pnl"] == round(value - (1500 + 2400), 2)
    assert sum(h["weight_pct"] for h in out["holdings"]) == pytest.approx(100, abs=0.02)
    series = [10 * a[d] + 40 * b[d] for d in days]
    rp = [series[i] / series[i - 1] - 1 for i in range(1, len(series))]
    rb = [bench[days[i]] / bench[days[i - 1]] - 1 for i in range(1, len(days))]
    mp, mb = sum(rp) / len(rp), sum(rb) / len(rb)
    beta = sum((x - mp) * (y - mb) for x, y in zip(rp, rb)) / sum((y - mb) ** 2 for y in rb)
    risk = out["risk"]
    assert risk["beta"] == round(beta, 2)
    s = sorted(rp)
    pos = (len(s) - 1) * 0.05
    q = s[math.floor(pos)] + (s[math.ceil(pos)] - s[math.floor(pos)]) * (pos - math.floor(pos))
    assert risk["var_95"]["amount"] == round(-q * value, 2)
    assert sum(r["risk_pct"] for r in risk["risk_contribution"]) == pytest.approx(100, abs=0.2)
    assert risk["stress"][1]["pct"] == round(beta * -10, 2)


def test_portfolio_beta_of_benchmark_is_one():
    days = [f"2024-{m:02d}-{d:02d}" for m in range(1, 5) for d in range(1, 29)]
    bench = {d: 100 + 3 * math.sin(i) + i * 0.1 for i, d in enumerate(days)}
    out = an.portfolio([{"symbol": "X", "qty": 5}], {"X": dict(bench)}, bench)
    assert out["risk"]["beta"] == 1.0 and out["risk"]["tracking_error_pct"] == 0.0
    assert out["summary"]["pnl"] is None


def test_parse_holdings():
    assert an.parse_holdings("reliance.ns:10:2450, TCS.NS:5") == [
        {"symbol": "RELIANCE.NS", "qty": 10.0, "avg": 2450.0}, {"symbol": "TCS.NS", "qty": 5.0, "avg": None}]
    for bad in ("", "RELIANCE", "X:abc", "X:-1", "X:1,X:2"):
        with pytest.raises(ValueError):
            an.parse_holdings(bad)
