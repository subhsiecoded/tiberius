import asyncio
import math
import random
from types import SimpleNamespace

from app.services import ai_advisor, ai_runtime
from app.training import train_market


def _candles(seed, n=700):
    rnd = random.Random(seed)
    price, drift, out = 100.0, 0.0, []
    for i in range(n):
        drift = 0.97 * drift + rnd.gauss(0, 0.002)
        price *= math.exp(drift + rnd.gauss(0, 0.015))
        out.append({"ts": 1_500_000_000 + i * 86400, "close": price, "volume": 1e6})
    return out


def _settings(**kw):
    base = dict(app_secret_key="s" * 40, ai_model_key="", ai_model_path="", ai_base_model_path="")
    base.update(kw)
    return SimpleNamespace(**base)


def _no_caps(monkeypatch):
    async def caps(rows):
        for i, row in enumerate(rows.values()):
            row["market_cap"] = 1e11 / (i + 1)
            row["name"] = row["symbol"]
        return len(rows)
    monkeypatch.setattr(train_market, "_attach_market_caps", caps)


def test_market_training_runs_in_batches_resumes_and_ships_a_signed_model(tmp_path, monkeypatch):
    calls = []

    async def fake_candles(symbol, interval, history_range=None):
        calls.append(symbol)
        if symbol == "BROKEN.NS":
            raise ValueError("no data")
        return _candles(sum(map(ord, symbol)))

    symbols = [f"S{i}.NS" for i in range(12)] + ["BROKEN.NS"]
    sym_file = tmp_path / "symbols.txt"
    sym_file.write_text("\n".join(symbols))
    out = tmp_path / "model.json"
    monkeypatch.setattr(train_market, "get_settings", lambda: _settings())
    monkeypatch.setattr(train_market.yahoo_client, "get_candles", fake_candles)
    _no_caps(monkeypatch)
    snap = str(tmp_path / "snapshot.json")

    # First run stops after 5 symbols (simulating an interruption).
    assert train_market.main(["--symbols-file", str(sym_file), "--out", str(out), "--batch-size", "5",
                              "--pause", "0", "--limit", "5", "--keep-progress", "--snapshot-out", snap]) == 0
    first = ai_advisor.ModelStore(out, "s" * 40).load()
    assert len(first.learned_until[10]) == 5

    calls.clear()
    assert train_market.main(["--symbols-file", str(sym_file), "--out", str(out), "--batch-size", "5",
                              "--pause", "0", "--resume", "--snapshot-out", snap]) == 0
    assert len(calls) >= 8 and not any(s in calls for s in first.learned_until[10])  # nothing refetched
    final = ai_advisor.ModelStore(out, "s" * 40).load()
    assert len(final.learned_until[10]) == 12  # BROKEN skipped, everything else learned
    assert all(final.learner(h).samples > 0 for h in ai_advisor.ALLOWED_HORIZONS)
    assert not out.with_suffix(".progress.json").exists()
    # Wrong key: the shipped model is rejected, never silently trusted.
    assert ai_advisor.is_empty(ai_advisor.ModelStore(out, "x" * 40).load())


def test_runtime_starts_from_the_shipped_base_model(tmp_path, monkeypatch):
    base_state = ai_advisor.AgentState()
    series = [ai_advisor.prepare_series(f"B{i}", _candles(i)) for i in range(4)]
    ai_advisor.learn(base_state, series, 10)
    base = tmp_path / "base.json"
    ai_advisor.ModelStore(base, "k" * 40).save(base_state)

    monkeypatch.setattr(ai_runtime, "get_settings", lambda: _settings(ai_model_key="k" * 40, ai_model_path=str(tmp_path / "rt.json"),
                                                                    ai_base_model_path=str(base)))
    ai_runtime.reset_for_tests()
    state = asyncio.run(ai_runtime.get_state())
    assert state.learner(10).samples == base_state.learner(10).samples
    ai_runtime.reset_for_tests()


def test_training_is_recursive_and_writes_a_market_snapshot(tmp_path, monkeypatch):
    days = {"n": 600}

    async def fake_candles(symbol, interval, history_range=None):
        return _candles(sum(map(ord, symbol)), n=days["n"])

    sym_file = tmp_path / "symbols.txt"
    sym_file.write_text("\n".join(f"R{i}.NS" for i in range(8)))
    out, snap = tmp_path / "model.json", tmp_path / "snapshot.json"
    monkeypatch.setattr(train_market, "get_settings", lambda: _settings())
    monkeypatch.setattr(train_market.yahoo_client, "get_candles", fake_candles)
    _no_caps(monkeypatch)
    args = ["--symbols-file", str(sym_file), "--out", str(out), "--snapshot-out", str(snap), "--batch-size", "4", "--pause", "0"]

    assert train_market.main(args) == 0
    first = ai_advisor.ModelStore(out, "s" * 40).load()
    samples = {h: first.learner(h).samples for h in ai_advisor.ALLOWED_HORIZONS}

    # Same data again: the model is reused and learns nothing twice.
    assert train_market.main(args) == 0
    again = ai_advisor.ModelStore(out, "s" * 40).load()
    assert {h: again.learner(h).samples for h in ai_advisor.ALLOWED_HORIZONS} == samples

    # Twenty new trading days: only those are learned, on top of everything before.
    days["n"] = 620
    assert train_market.main(args) == 0
    grown = ai_advisor.ModelStore(out, "s" * 40).load()
    for h in ai_advisor.ALLOWED_HORIZONS:
        assert samples[h] < grown.learner(h).samples <= samples[h] + 8 * 20

    # --fresh starts over.
    assert train_market.main(args + ["--fresh"]) == 0

    data = __import__("json").loads(snap.read_text())
    assert len(data["rows"]) == 8 and data["rows"][0]["returns"]["1y"] is not None
    assert {"avg_turnover", "two_hundred_day_average", "market_cap", "trend"} <= set(data["rows"][0])
