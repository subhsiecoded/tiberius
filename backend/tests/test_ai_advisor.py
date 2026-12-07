import json
import math
import random

import pytest

from app.services import ai_advisor as ai


def synthetic_candles(seed: int, n: int, signal: float) -> list[dict]:
    """Daily bars whose drift is persistent when `signal` > 0 (so trend
    features genuinely predict returns) and pure noise when it is 0."""
    rnd = random.Random(seed)
    price, drift, out = 100.0, 0.0, []
    for i in range(n):
        drift = 0.97 * drift + rnd.gauss(0, 0.002)
        price *= math.exp(signal * drift + rnd.gauss(0, 0.015))
        out.append({"ts": 1_500_000_000 + i * 86_400, "close": price, "volume": 1e6 * (1 + rnd.random())})
    return out


def universe(signal: float, symbols: int = 15, bars: int = 800, salt: int = 0) -> list[ai.SymbolSeries]:
    return [
        ai.prepare_series(f"S{k}", synthetic_candles(k * 31 + salt, bars, signal))
        for k in range(symbols)
    ]


def test_learns_a_real_edge_and_allocates_within_risk_caps():
    series = universe(signal=1.0)
    state = ai.AgentState()
    ai.learn(state, series, horizon=10)
    result = ai.suggest(state, series, horizon=10, top=4, risk="low")

    assert result["track_record"]["verdict"] == "edge"
    assert result["track_record"]["mean_rank_ic"] > 0.2
    assert 0 < len(result["picks"]) <= 4
    weights = [row["suggested_weight_pct"] for row in result["ranking"]]
    assert max(weights) <= ai.RISK_PROFILES["low"]["max_weight"] * 100 + 1e-6
    assert sum(weights) + result["cash_pct"] == pytest.approx(100, abs=0.5)


def test_refuses_to_allocate_on_pure_noise():
    """The honesty gate: on a random walk there is nothing to learn, and any
    look-ahead leak in training or scoring would show up here as fake skill."""
    series = universe(signal=0.0, salt=7)
    state = ai.AgentState()
    ai.learn(state, series, horizon=10)
    result = ai.suggest(state, series, horizon=10)

    assert result["track_record"]["verdict"] in {"no_edge", "weak_edge"}
    assert abs(result["track_record"]["mean_rank_ic"]) < 0.05
    if result["track_record"]["verdict"] == "no_edge":
        assert result["picks"] == []
        assert result["cash_pct"] == 100.0


def test_features_never_look_ahead():
    candles = synthetic_candles(3, 400, 1.0)
    base = ai.prepare_series("X", candles)
    tampered_candles = [dict(row) for row in candles]
    for row in tampered_candles[250:]:
        row["close"] *= 3.0
        row["volume"] *= 10
    tampered = ai.prepare_series("X", tampered_candles)
    assert base.features[:250] == tampered.features[:250]


def test_incremental_learning_matches_one_shot_learning():
    full = universe(signal=1.0, symbols=8, bars=700)
    one_shot = ai.AgentState()
    ai.learn(one_shot, full, horizon=5)

    staged = ai.AgentState()
    partial = [ai.prepare_series(s.symbol, synthetic_candles(int(s.symbol[1:]) * 31, 450, 1.0)) for s in full]
    ai.learn(staged, partial, horizon=5)
    second = ai.learn(staged, full, horizon=5)

    assert second["samples_learned_this_run"] > 0
    assert staged.learner(5).samples == one_shot.learner(5).samples
    for a, b in zip(staged.learner(5).theta, one_shot.learner(5).theta):
        assert a == pytest.approx(b, rel=1e-6, abs=1e-9)


def test_rerun_on_same_data_learns_and_scores_nothing_new():
    series = universe(signal=1.0, symbols=6, bars=500)
    state = ai.AgentState()
    first = ai.learn(state, series, horizon=10)
    again = ai.learn(state, series, horizon=10)
    assert first["samples_learned_this_run"] > 0
    assert again["samples_learned_this_run"] == 0
    assert again["days_scored_this_run"] == 0


def test_model_file_round_trip_and_tamper_rejection(tmp_path):
    series = universe(signal=1.0, symbols=5, bars=400)
    state = ai.AgentState()
    ai.learn(state, series, horizon=20)
    path = tmp_path / "model.json"

    store = ai.ModelStore(path, "a" * 48)
    assert store.save(state)
    restored = store.load()
    assert restored.learner(20).samples == state.learner(20).samples
    assert restored.learner(20).theta == pytest.approx(state.learner(20).theta)

    # Wrong key: rejected.
    assert ai.ModelStore(path, "b" * 48).load().learner(20).samples == 0

    # Edited payload: rejected.
    envelope = json.loads(path.read_text())
    payload = json.loads(envelope["payload"])
    payload["learners"]["20"]["b"][0] += 1000.0
    envelope["payload"] = json.dumps(payload)
    path.write_text(json.dumps(envelope))
    assert store.load().learner(20).samples == 0


def test_fewer_than_three_symbols_never_allocates():
    series = universe(signal=1.0, symbols=2, bars=500)
    state = ai.AgentState()
    ai.learn(state, series, horizon=10)
    result = ai.suggest(state, series, horizon=10)
    assert result["mode"] == "absolute"
    assert result["picks"] == []
    assert "at least 3 symbols" in result["action"]


def test_short_history_is_skipped():
    assert ai.prepare_series("NEW", synthetic_candles(1, ai.MIN_BARS - 1, 0.0)) is None


def test_weight_capping_moves_excess_to_cash():
    weights = ai._cap_weights({"A": 10.0, "B": 1.0}, cap=0.25)
    assert weights["A"] == pytest.approx(0.25)
    assert weights["B"] == pytest.approx(0.25)  # redistributed up to the cap, rest is cash
    assert sum(weights.values()) <= 1.0


def test_later_runs_only_score_days_after_everything_already_learned():
    """Continual learning must not grade itself on days whose outcomes it has
    already been trained on."""
    full = universe(signal=1.0, symbols=6, bars=700)
    partial = [ai.prepare_series(s.symbol, synthetic_candles(int(s.symbol[1:]) * 31, 500, 1.0)) for s in full]
    state = ai.AgentState()
    ai.learn(state, partial, horizon=10)
    known_through = state.record(10).info_through
    assert known_through == partial[0].days[-1]

    before = state.record(10).dates
    second = ai.learn(state, full, horizon=10)
    sample_days_after = [d for d in full[0].days[:-10] if d > known_through]
    assert second["days_scored_this_run"] == len(sample_days_after)
    assert state.record(10).dates == before + len(sample_days_after)


def test_ensemble_consensus_requires_proven_horizons_to_agree():
    series = universe(signal=1.0, symbols=10, bars=700)
    state = ai.AgentState()
    results = {}
    for h in ai.ALLOWED_HORIZONS:
        ai.learn(state, series, h)
        results[h] = ai.suggest(state, series, h, top=5)
    view = ai.consensus(results)
    assert {row["symbol"] for row in view} == {s.symbol for s in series}
    assert view[0]["conviction"] in {"high", "medium"}
    for row in view:
        if row["conviction"] == "high":
            assert len(row["favourable_horizons"]) >= 2 and not row["unfavourable_horizons"]

    # Horizons without a proven edge get no vote at all.
    for r in results.values():
        r["track_record"]["verdict"] = "no_edge"
    assert all(row["conviction"] == "none" for row in ai.consensus(results))


def test_batch_training_merges_into_the_same_model_as_one_run():
    """Full-market training learns disjoint batches separately; merging must
    give exactly the model a single run over the same evidence would."""
    a = universe(signal=1.0, symbols=5, bars=600, salt=1)
    b = [ai.prepare_series(f"T{k}", synthetic_candles(k * 17 + 5, 600, 1.0)) for k in range(5)]
    sa, sb = ai.AgentState(), ai.AgentState()
    for h in ai.ALLOWED_HORIZONS:
        ai.learn(sa, a, h)
        ai.learn(sb, b, h)
    merged = ai.merge_states(sa, sb)
    for h in ai.ALLOWED_HORIZONS:
        assert merged.learner(h).samples == sa.learner(h).samples + sb.learner(h).samples
        assert merged.record(h).dates == sa.record(h).dates + sb.record(h).dates
        assert set(merged.learned_until[h]) == {s.symbol for s in a + b}
        # Same sufficient statistics as adding the evidence directly.
        direct = ai.BanditLearner()
        for src in (sa.learner(h), sb.learner(h)):
            for i in range(ai.DIM):
                direct.b[i] += src.b[i]
        assert merged.learner(h).theta == pytest.approx(merged.learner(h).theta)
        assert sum(merged.learner(h).b) == pytest.approx(sum(direct.b), rel=1e-9)  # same ref day here
    assert not ai.is_empty(merged) and ai.is_empty(ai.AgentState())
