"""Tiberius AI advisor - the engine behind the `ai-suggest` command.

What it is, plainly
-------------------
A reinforcement-learning agent in the *contextual bandit* setting (the
one-step form of RL): at each trading day the agent sees a context vector
for every instrument (momentum, trend, RSI, volatility, volume, drawdown),
"acts" by ranking them, and later receives a delayed reward - the
instrument's realised, risk-adjusted forward return over the chosen
horizon, measured relative to the rest of the universe.

How it learns ("recursively")
-----------------------------
* Delayed rewards are honoured strictly. A sample taken on day t only
  becomes learnable once its reward has actually been realised on day
  t + horizon. There is no look-ahead anywhere in training or evaluation.
* Walk-forward replay. On first use the agent replays years of daily
  history day by day: predict -> wait for the reward to mature -> update.
  Every prediction scored in the track record was made *before* the agent
  saw its outcome.
* Continual learning. The model is persisted between calls. Each later
  `ai-suggest` run learns only the days that have matured since the last
  run, so the agent keeps improving as markets move - its own past
  suggestions become its next training data.
* Recency-weighted memory. Old evidence decays with a configurable
  half-life, so the agent adapts when market regimes change instead of
  being anchored to a decade-old pattern.
* Full-information updates. Unlike a casino bandit, markets reveal the
  reward of every instrument, not just the ones picked - so the agent
  learns from all of them each day and never needs to "gamble to explore"
  with a user's money.

The value model is Bayesian ridge regression maintained in closed form,
which gives both an expected reward and an uncertainty for every
prediction. Suggestions are ranked *pessimistically* (expected reward
minus a risk-profile multiple of its uncertainty): when money is at stake,
an unproven signal should be penalised, not rewarded.

Honesty gate
------------
The agent keeps an out-of-sample track record (rank information
coefficient, top-pick hit rate, top-vs-bottom spread). When that record
does not show a statistically meaningful edge, the output says so and
proposes no allocation, instead of dressing noise up as a signal.

Nothing here is financial advice. Markets are noisy, non-stationary and
partly adversarial; a backtested edge can and often does disappear.

This module is deliberately pure Python (stdlib only) with no knowledge of
HTTP or the data providers, so it is fully unit-testable offline.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("tiberius.ai")

MODEL_FORMAT_VERSION = 1
ALLOWED_HORIZONS = (5, 10, 20)
MIN_BARS = 140          # 120-bar lookback + room for at least a few samples
LOOKBACK = 120
SECONDS_PER_DAY = 86400

FEATURE_NAMES = [
    "mom_5d",
    "mom_20d",
    "mom_60d",
    "mom_120_skip_20",
    "rsi14",
    "trend_vs_sma50",
    "sma20_vs_sma50",
    "vol_level",
    "volume_surge",
    "drawdown_60d",
    "bias",
]
DIM = len(FEATURE_NAMES)

# Human phrasing for the explanation of each suggestion: (when feature is
# positive, when feature is negative).
FEATURE_PHRASES = {
    "mom_5d": ("strong last week", "weak last week"),
    "mom_20d": ("1-month uptrend", "1-month downtrend"),
    "mom_60d": ("3-month uptrend", "3-month downtrend"),
    "mom_120_skip_20": ("6-month momentum", "6-month weakness"),
    "rsi14": ("overbought RSI", "oversold RSI"),
    "trend_vs_sma50": ("above 50-day average", "below 50-day average"),
    "sma20_vs_sma50": ("short-term trend above long-term", "short-term trend below long-term"),
    "vol_level": ("high volatility", "low volatility"),
    "volume_surge": ("volume surge", "fading volume"),
    "drawdown_60d": ("near recent highs", "deep below recent highs"),
    "bias": ("market-wide drift", "market-wide drift"),
}

RISK_PROFILES = {
    # pessimism multiple on uncertainty, max weight per position
    "low": {"kappa": 1.5, "max_weight": 0.15},
    "medium": {"kappa": 1.0, "max_weight": 0.25},
    "high": {"kappa": 0.5, "max_weight": 0.40},
}


def _clip(value: float, bound: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return max(-bound, min(bound, value))


# ──────────────────────────────────────────────────────────────────────────
# Feature engineering - one O(n) pass per symbol, strictly causal
# ──────────────────────────────────────────────────────────────────────────

@dataclass
class SymbolSeries:
    symbol: str
    days: list[int]                 # UTC day ordinals, ascending, unique
    closes: list[float]
    volumes: list[float]
    features: list[list[float] | None] = field(default_factory=list)
    norm_vol: list[float] = field(default_factory=list)   # daily vol used for scaling
    ann_vol: list[float] = field(default_factory=list)    # 20-day annualised vol

    def __len__(self) -> int:
        return len(self.closes)


def prepare_series(symbol: str, candles: list[dict]) -> SymbolSeries | None:
    """Clean raw OHLCV rows into a de-duplicated daily series and compute
    every feature vector. Feature i uses only bars 0..i (no look-ahead).
    """
    by_day: dict[int, tuple[float, float]] = {}
    for row in candles or []:
        try:
            ts = int(row["ts"])
            close = float(row["close"])
            volume = float(row.get("volume") or 0)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not (math.isfinite(close) and close > 0):
            continue
        by_day[ts // SECONDS_PER_DAY] = (close, max(0.0, volume if math.isfinite(volume) else 0.0))
    if len(by_day) < MIN_BARS:
        return None

    days = sorted(by_day)
    closes = [by_day[d][0] for d in days]
    volumes = [by_day[d][1] for d in days]
    series = SymbolSeries(symbol=symbol, days=days, closes=closes, volumes=volumes)
    _compute_features(series)
    return series


def _compute_features(s: SymbolSeries) -> None:
    n = len(s.closes)
    c = s.closes
    logc = [math.log(x) for x in c]
    rets = [0.0] + [logc[i] - logc[i - 1] for i in range(1, n)]

    # Prefix sums for O(1) rolling means / variances.
    p_r = [0.0] * (n + 1)
    p_r2 = [0.0] * (n + 1)
    p_c = [0.0] * (n + 1)
    p_v = [0.0] * (n + 1)
    for i in range(n):
        p_r[i + 1] = p_r[i] + rets[i]
        p_r2[i + 1] = p_r2[i] + rets[i] * rets[i]
        p_c[i + 1] = p_c[i] + c[i]
        p_v[i + 1] = p_v[i] + s.volumes[i]

    def rolling_std(i: int, window: int) -> float:
        lo = i - window + 1
        m = (p_r[i + 1] - p_r[lo]) / window
        var = (p_r2[i + 1] - p_r2[lo]) / window - m * m
        return math.sqrt(max(var, 0.0))

    def rolling_mean(prefix: list[float], i: int, window: int) -> float:
        return (prefix[i + 1] - prefix[i - window + 1]) / window

    # Wilder RSI(14) as a full series.
    rsi = [50.0] * n
    period = 14
    if n > period:
        gains = [max(rets_c, 0.0) for rets_c in (c[i] - c[i - 1] for i in range(1, n))]
        losses = [max(-(c[i] - c[i - 1]), 0.0) for i in range(1, n)]
        avg_g = sum(gains[:period]) / period
        avg_l = sum(losses[:period]) / period
        for i in range(period, n):
            if i > period:
                avg_g = (avg_g * (period - 1) + gains[i - 1]) / period
                avg_l = (avg_l * (period - 1) + losses[i - 1]) / period
            if avg_l == 0:
                rsi[i] = 100.0 if avg_g > 0 else 50.0
            else:
                rsi[i] = 100.0 - 100.0 / (1.0 + avg_g / avg_l)

    # Rolling 60-bar max of closes via a monotonic deque.
    window_max = [0.0] * n
    dq: deque[int] = deque()
    for i in range(n):
        while dq and c[dq[-1]] <= c[i]:
            dq.pop()
        dq.append(i)
        if dq[0] <= i - 60:
            dq.popleft()
        window_max[i] = c[dq[0]]

    features: list[list[float] | None] = [None] * n
    norm_vol = [0.0] * n
    ann_vol = [0.0] * n
    for i in range(n):
        if i < LOOKBACK:
            continue
        vol60 = max(rolling_std(i, 60), 0.003)  # floor stops near-flat series exploding
        vol20 = max(rolling_std(i, 20), 0.001)
        norm_vol[i] = vol60
        ann_vol[i] = vol20 * math.sqrt(252)

        def mom(k: int, skip: int = 0) -> float:
            return (logc[i - skip] - logc[i - k]) / (vol60 * math.sqrt(k - skip))

        sma20 = rolling_mean(p_c, i, 20)
        sma50 = rolling_mean(p_c, i, 50)
        vol_recent = rolling_mean(p_v, i, 5)
        vol_base = rolling_mean(p_v, i, 60)
        volume_surge = math.log((vol_recent + 1.0) / (vol_base + 1.0)) if vol_base > 0 else 0.0

        features[i] = [
            _clip(mom(5), 4),
            _clip(mom(20), 4),
            _clip(mom(60), 4),
            _clip(mom(LOOKBACK, skip=20), 4),
            _clip((rsi[i] - 50.0) / 25.0, 2),
            _clip(math.log(c[i] / sma50) / (vol60 * 5.0), 4),
            _clip(math.log(sma20 / sma50) / (vol60 * math.sqrt(20)), 4),
            _clip(math.log(ann_vol[i] / 0.30), 3),
            _clip(volume_surge, 3),
            _clip(math.log(c[i] / window_max[i]) / (vol60 * math.sqrt(60)), 4),
            1.0,
        ]
    s.features = features
    s.norm_vol = norm_vol
    s.ann_vol = ann_vol


def forward_reward(s: SymbolSeries, i: int, horizon: int) -> float | None:
    """Risk-adjusted forward log return from bar i to bar i+horizon."""
    j = i + horizon
    if j >= len(s.closes) or s.norm_vol[i] <= 0:
        return None
    raw = math.log(s.closes[j] / s.closes[i]) / (s.norm_vol[i] * math.sqrt(horizon))
    return _clip(raw, 4)


# ──────────────────────────────────────────────────────────────────────────
# Small dense linear algebra (d = 11) - no numpy needed
# ──────────────────────────────────────────────────────────────────────────

def _cholesky_inverse(matrix: list[list[float]]) -> list[list[float]]:
    """Inverse of a symmetric positive-definite matrix via Cholesky."""
    n = len(matrix)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            total = matrix[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                if total <= 0:
                    raise ValueError("matrix is not positive definite")
                L[i][j] = math.sqrt(total)
            else:
                L[i][j] = total / L[j][j]
    # Invert L (lower triangular), then A^-1 = L^-T L^-1.
    Linv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Linv[i][i] = 1.0 / L[i][i]
        for j in range(i):
            Linv[i][j] = -sum(L[i][k] * Linv[k][j] for k in range(j, i)) / L[i][i]
    inv = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            value = sum(Linv[k][i] * Linv[k][j] for k in range(max(i, j), n))
            inv[i][j] = inv[j][i] = value
    return inv


# ──────────────────────────────────────────────────────────────────────────
# The learner: recency-weighted Bayesian ridge value model
# ──────────────────────────────────────────────────────────────────────────

class BanditLearner:
    """Linear value model r ≈ θᵀx with closed-form, order-invariant updates.

    Evidence from day t is weighted γ^(ref_day - t), with γ set from the
    half-life - so the learned model depends only on *which* samples were
    seen, never on the order they arrived in. That is what makes it safe to
    keep learning incrementally across calls and across universes.
    """

    def __init__(self, dim: int = DIM, ridge: float = 25.0, half_life_days: float = 365.0):
        self.dim = dim
        self.ridge = ridge
        self.half_life_days = half_life_days
        self.gamma = 0.5 ** (1.0 / half_life_days)
        self.A = [[0.0] * dim for _ in range(dim)]   # Σ w x xᵀ (excludes ridge)
        self.b = [0.0] * dim                          # Σ w r x
        self.weight = 0.0                             # Σ w  (effective sample size)
        self.sq_err = 0.0                             # Σ w e² from out-of-sample errors
        self.err_weight = 0.0
        self.ref_day = 0
        self.samples = 0
        self._theta: list[float] | None = None
        self._ainv: list[list[float]] | None = None

    # -- persistence ------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "dim": self.dim, "ridge": self.ridge, "half_life_days": self.half_life_days,
            "A": self.A, "b": self.b, "weight": self.weight, "sq_err": self.sq_err,
            "err_weight": self.err_weight, "ref_day": self.ref_day, "samples": self.samples,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BanditLearner":
        obj = cls(int(data["dim"]), float(data["ridge"]), float(data["half_life_days"]))
        if obj.dim != DIM:
            raise ValueError("feature dimension changed")
        obj.A = [[float(v) for v in row] for row in data["A"]]
        obj.b = [float(v) for v in data["b"]]
        if len(obj.A) != obj.dim or any(len(row) != obj.dim for row in obj.A) or len(obj.b) != obj.dim:
            raise ValueError("malformed model matrices")
        obj.weight = float(data["weight"])
        obj.sq_err = float(data["sq_err"])
        obj.err_weight = float(data["err_weight"])
        obj.ref_day = int(data["ref_day"])
        obj.samples = int(data["samples"])
        return obj

    # -- learning ---------------------------------------------------------
    def _advance(self, day: int) -> None:
        if day <= self.ref_day:
            return
        if self.ref_day:
            decay = self.gamma ** (day - self.ref_day)
            for row in self.A:
                for j in range(self.dim):
                    row[j] *= decay
            self.b = [v * decay for v in self.b]
            self.weight *= decay
            self.sq_err *= decay
            self.err_weight *= decay
            self._theta = None  # ridge term is not decayed, so θ shifts
            self._ainv = None
        self.ref_day = day

    def update(self, x: list[float], reward: float, day: int) -> None:
        self._advance(day)
        w = self.gamma ** (self.ref_day - day)
        for i in range(self.dim):
            xi = w * x[i]
            row = self.A[i]
            for j in range(self.dim):
                row[j] += xi * x[j]
            self.b[i] += xi * reward
        self.weight += w
        self.samples += 1
        self._theta = None
        self._ainv = None

    def record_error(self, error: float, day: int) -> None:
        """Out-of-sample prediction error, used to calibrate uncertainty."""
        self._advance(day)
        w = self.gamma ** (self.ref_day - day)
        self.sq_err += w * error * error
        self.err_weight += w

    # -- inference --------------------------------------------------------
    def _solve(self) -> None:
        regularised = [
            [self.A[i][j] + (self.ridge if i == j else 0.0) for j in range(self.dim)]
            for i in range(self.dim)
        ]
        self._ainv = _cholesky_inverse(regularised)
        self._theta = [sum(self._ainv[i][j] * self.b[j] for j in range(self.dim)) for i in range(self.dim)]

    @property
    def theta(self) -> list[float]:
        if self._theta is None:
            self._solve()
        return self._theta  # type: ignore[return-value]

    @property
    def noise_std(self) -> float:
        if self.err_weight < 20:
            return 1.0  # rewards are vol-normalised, so ~1 is the honest prior
        return max(0.25, math.sqrt(self.sq_err / self.err_weight))

    def predict(self, x: list[float]) -> tuple[float, float]:
        theta = self.theta
        ainv = self._ainv
        assert ainv is not None
        mean = sum(t * v for t, v in zip(theta, x))
        quad = sum(x[i] * sum(ainv[i][j] * x[j] for j in range(self.dim)) for i in range(self.dim))
        return mean, self.noise_std * math.sqrt(max(quad, 0.0))


# ──────────────────────────────────────────────────────────────────────────
# Track record (out-of-sample only)
# ──────────────────────────────────────────────────────────────────────────

def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda k: values[k])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    if va <= 0 or vb <= 0:
        return None
    return cov / math.sqrt(va * vb)


@dataclass
class TrackRecord:
    dates: int = 0
    ic_sum: float = 0.0
    ic_sq_sum: float = 0.0
    top_hits: int = 0
    spread_sum: float = 0.0
    eval_through: int = 0     # last day already scored - never score a day twice
    info_through: int = 0     # latest day whose outcome the model has learned

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, data: dict) -> "TrackRecord":
        return cls(**{k: type(getattr(cls(), k))(v) for k, v in data.items() if hasattr(cls(), k)})

    def add(self, predicted: list[float], realised: list[float]) -> None:
        ic = spearman(predicted, realised)
        if ic is None:
            return
        self.dates += 1
        self.ic_sum += ic
        self.ic_sq_sum += ic * ic
        best = max(range(len(predicted)), key=lambda k: predicted[k])
        if realised[best] > 0:
            self.top_hits += 1
        order = sorted(range(len(predicted)), key=lambda k: predicted[k])
        third = max(1, len(order) // 3)
        top = [realised[k] for k in order[-third:]]
        bottom = [realised[k] for k in order[:third]]
        self.spread_sum += sum(top) / len(top) - sum(bottom) / len(bottom)

    def summary(self, horizon: int) -> dict:
        if self.dates == 0:
            return {"scored_days": 0, "verdict": "insufficient_history",
                    "verdict_text": "Not enough history to judge this model yet."}
        mean_ic = self.ic_sum / self.dates
        var = max(self.ic_sq_sum / self.dates - mean_ic * mean_ic, 1e-12)
        # Consecutive days share (horizon-1) days of their forward window, so
        # they are not independent. Deflate the sample size accordingly -
        # otherwise the t-stat overstates confidence by roughly √horizon.
        effective_n = self.dates / horizon
        t_stat = mean_ic / math.sqrt(var) * math.sqrt(effective_n) if effective_n > 0 else 0.0
        if effective_n < 10:
            verdict, text = "insufficient_history", "Track record too short to trust - treat suggestions as unproven."
        elif mean_ic > 0 and t_stat >= 2.0:
            verdict, text = "edge", "Out-of-sample track record shows a statistically meaningful ranking edge on this universe."
        elif mean_ic > 0:
            verdict, text = "weak_edge", "Slightly better than random out-of-sample, but not statistically convincing."
        else:
            verdict, text = "no_edge", "No out-of-sample edge on this universe - rankings are indistinguishable from noise."
        return {
            "scored_days": self.dates,
            "effective_independent_periods": round(effective_n, 1),
            "mean_rank_ic": round(mean_ic, 4),
            "ic_t_stat": round(t_stat, 2),
            "top_pick_hit_rate": round(self.top_hits / self.dates, 3),
            "avg_top_minus_bottom": round(self.spread_sum / self.dates, 4),
            "verdict": verdict,
            "verdict_text": text,
        }


# ──────────────────────────────────────────────────────────────────────────
# Agent state + walk-forward learning
# ──────────────────────────────────────────────────────────────────────────

class AgentState:
    """Per-horizon learner, per-symbol learning cursor, and track record."""

    def __init__(self) -> None:
        self.learners: dict[int, BanditLearner] = {}
        self.learned_until: dict[int, dict[str, int]] = {}
        self.records: dict[int, TrackRecord] = {}
        self.updated_at: float = 0.0

    def learner(self, horizon: int) -> BanditLearner:
        return self.learners.setdefault(horizon, BanditLearner())

    def record(self, horizon: int) -> TrackRecord:
        return self.records.setdefault(horizon, TrackRecord())

    def to_dict(self) -> dict:
        return {
            "version": MODEL_FORMAT_VERSION,
            "updated_at": self.updated_at,
            "learners": {str(h): m.to_dict() for h, m in self.learners.items()},
            "learned_until": {str(h): v for h, v in self.learned_until.items()},
            "records": {str(h): r.to_dict() for h, r in self.records.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AgentState":
        if data.get("version") != MODEL_FORMAT_VERSION:
            raise ValueError("unsupported model version")
        state = cls()
        state.updated_at = float(data.get("updated_at", 0.0))
        for h, m in data.get("learners", {}).items():
            if int(h) in ALLOWED_HORIZONS:
                state.learners[int(h)] = BanditLearner.from_dict(m)
        for h, cursors in data.get("learned_until", {}).items():
            if int(h) in ALLOWED_HORIZONS and isinstance(cursors, dict):
                state.learned_until[int(h)] = {str(k): int(v) for k, v in cursors.items()}
        for h, r in data.get("records", {}).items():
            if int(h) in ALLOWED_HORIZONS:
                state.records[int(h)] = TrackRecord.from_dict(r)
        return state


def learn(state: AgentState, series: list[SymbolSeries], horizon: int) -> dict:
    """Walk-forward replay with delayed rewards. Mutates `state`.

    Day by day: (1) release every sample whose reward has matured by that
    day and learn from it, then (2) predict the day's cross-section with
    the model as it stands - scoring those predictions only if the day is
    newer than anything previously scored. Returns run statistics.
    """
    learner = state.learner(horizon)
    record = state.record(horizon)
    cursors = state.learned_until.setdefault(horizon, {})
    prior_cursors = dict(cursors)
    # A day can only be scored honestly if the model knew nothing that
    # happened on or after it - so never score anything at or before the
    # newest outcome learned in an earlier run.
    eval_from = max(record.eval_through, record.info_through)

    # Raw risk-adjusted forward rewards and per-date cross-sections.
    by_date: dict[int, list[tuple[SymbolSeries, int, float]]] = {}
    release_day: dict[int, int] = {}
    for s in series:
        for i, x in enumerate(s.features):
            if x is None:
                continue
            r = forward_reward(s, i, horizon)
            if r is None:
                continue
            day = s.days[i]
            by_date.setdefault(day, []).append((s, i, r))
            matured = s.days[i + horizon]
            release_day[day] = max(release_day.get(day, 0), matured)

    def excess(rows: list[tuple[SymbolSeries, int, float]]) -> list[float]:
        rewards = [r for _, _, r in rows]
        if len(rewards) >= 3:
            mean = sum(rewards) / len(rewards)
            return [r - mean for r in rewards]
        return rewards

    pending = sorted(by_date, key=lambda d: (release_day[d], d))
    eval_days = sorted(by_date)
    progress = {"next": 0, "learned": 0}

    def release_until(day: float) -> None:
        """Learn every sample group whose reward has matured by `day`."""
        while progress["next"] < len(pending) and release_day[pending[progress["next"]]] <= day:
            sample_day = pending[progress["next"]]
            rows = by_date[sample_day]
            fresh = [
                (s, s.features[i], reward)
                for (s, i, _), reward in zip(rows, excess(rows))
                if sample_day > prior_cursors.get(s.symbol, -1)  # skip what earlier runs learned
            ]
            # Score the batch with the model as it was *before* seeing it, so
            # the uncertainty estimate is calibrated on genuine forecast errors.
            if fresh and learner.samples >= DIM:
                for _, x, reward in fresh:
                    mean, _ = learner.predict(x)  # type: ignore[arg-type]
                    learner.record_error(reward - mean, sample_day)
            for s, x, reward in fresh:
                learner.update(x, reward, sample_day)  # type: ignore[arg-type]
                cursors[s.symbol] = max(cursors.get(s.symbol, -1), sample_day)
                progress["learned"] += 1
            if fresh:
                record.info_through = max(record.info_through, release_day[sample_day])
            progress["next"] += 1

    scored = 0
    for day in eval_days:
        # (1) learn everything whose outcome is known by `day`.
        release_until(day)

        # (2) out-of-sample scoring of today's cross-section.
        if day <= eval_from or learner.samples < 200:
            continue
        rows = by_date[day]
        if len(rows) < 3:
            continue
        predicted = [learner.predict(s.features[i])[0] for s, i, _ in rows]  # type: ignore[arg-type]
        record.add(predicted, excess(rows))
        record.eval_through = max(record.eval_through, day)
        scored += 1

    # Every remaining reward has matured by the end of the data - learn them
    # too, so the live suggestion uses the most recent evidence available.
    release_until(math.inf)
    learned = progress["learned"]

    state.updated_at = time.time()
    return {"samples_learned_this_run": learned, "days_scored_this_run": scored,
            "total_samples": learner.samples}


# ──────────────────────────────────────────────────────────────────────────
# Suggestions
# ──────────────────────────────────────────────────────────────────────────

def _cap_weights(raw: dict[str, float], cap: float) -> dict[str, float]:
    """Normalise to sum ≤ 1 with no position above `cap`; the rest is cash."""
    total = sum(raw.values())
    if total <= 0:
        return {}
    weights = {k: v / total for k, v in raw.items()}
    for _ in range(len(weights) + 1):
        over = {k for k, w in weights.items() if w > cap + 1e-12}
        if not over:
            break
        excess = sum(weights[k] - cap for k in over)
        for k in over:
            weights[k] = cap
        free = {k: w for k, w in weights.items() if k not in over and w < cap}
        free_total = sum(free.values())
        if free_total <= 0:
            break  # nowhere left to put it - stays in cash
        for k, w in free.items():
            weights[k] = w + excess * w / free_total
    return {k: round(w, 4) for k, w in weights.items() if w > 0}


def explain(learner: BanditLearner, x: list[float], limit: int = 3) -> list[str]:
    contributions = [
        (learner.theta[k] * x[k], FEATURE_NAMES[k], x[k])
        for k in range(DIM) if FEATURE_NAMES[k] != "bias"
    ]
    contributions.sort(key=lambda item: abs(item[0]), reverse=True)
    reasons = []
    for contribution, name, value in contributions[:limit]:
        if abs(contribution) < 1e-3:
            continue
        phrase = FEATURE_PHRASES[name][0 if value >= 0 else 1]
        reasons.append(f"{phrase} → {'supports' if contribution >= 0 else 'weighs against'}")
    return reasons


def suggest(
    state: AgentState,
    series: list[SymbolSeries],
    horizon: int,
    top: int = 5,
    risk: str = "medium",
) -> dict:
    """Rank the latest cross-section pessimistically and size positions."""
    profile = RISK_PROFILES.get(risk, RISK_PROFILES["medium"])
    learner = state.learner(horizon)
    track = state.record(horizon).summary(horizon)
    relative = len(series) >= 3

    ranked = []
    for s in series:
        last = len(s) - 1
        x = s.features[last]
        if x is None:
            continue
        mean, std = learner.predict(x)
        score = mean - profile["kappa"] * std
        scale = s.norm_vol[last] * math.sqrt(horizon)
        ranked.append({
            "symbol": s.symbol,
            "as_of": time.strftime("%Y-%m-%d", time.gmtime(s.days[last] * SECONDS_PER_DAY)),
            "last_close": round(s.closes[last], 4),
            "expected_return_pct": round((math.exp(mean * scale) - 1) * 100, 2),
            # How unsure the model is about its own estimate (shrinks with data)...
            "model_uncertainty_pct": round((math.exp(std * scale) - 1) * 100, 2),
            # ...versus how much the actual outcome typically scatters around it.
            "typical_outcome_range_pct": round((math.exp(learner.noise_std * scale) - 1) * 100, 2),
            "conservative_return_pct": round((math.exp(score * scale) - 1) * 100, 2),
            "annual_volatility_pct": round(s.ann_vol[last] * 100, 1),
            "score": round(score, 4),
            "signal": "favourable" if score > 0 else ("neutral" if mean > 0 else "unfavourable"),
            "reasons": explain(learner, x),
        })
    ranked.sort(key=lambda item: item["score"], reverse=True)

    allocatable = track["verdict"] in ("edge", "weak_edge")
    picks = [row for row in ranked if row["score"] > 0][:top] if allocatable else []
    raw = {row["symbol"]: row["score"] / max(row["annual_volatility_pct"] / 100, 0.05) for row in picks}
    weights = _cap_weights(raw, profile["max_weight"])
    for row in ranked:
        row["suggested_weight_pct"] = round(weights.get(row["symbol"], 0.0) * 100, 1)
    cash = round(max(0.0, 100.0 - sum(w * 100 for w in weights.values())), 1)

    if not relative:
        action = ("Hold / no new positions. Give ai-suggest at least 3 symbols - the agent learns by comparing "
                  "instruments against each other and cannot build a track record from fewer.")
    elif not allocatable:
        action = ("Hold / no new positions. The model has not demonstrated an out-of-sample edge on this "
                  "universe, so its ranking is shown for information only.")
    elif not picks:
        action = ("Hold / no new positions. Nothing clears the risk-adjusted bar for this horizon "
                  "once uncertainty is accounted for.")
    else:
        names = ", ".join(p["symbol"] for p in picks)
        action = f"Tilt toward {names}" + (f"; keep {cash}% in cash or your core index holding." if cash >= 0.5 else ".")

    return {
        "horizon_days": horizon,
        "risk_profile": risk,
        "mode": "relative_to_universe" if relative else "absolute",
        "action": action,
        "cash_pct": cash if picks else 100.0,
        "picks": picks,
        "ranking": ranked[: max(top * 2, 10)],
        "track_record": track,
        "model": {
            "type": "contextual bandit · Bayesian ridge value model · delayed rewards · walk-forward",
            "samples_learned": learner.samples,
            "memory_half_life_days": learner.half_life_days,
            "features": FEATURE_NAMES[:-1],
        },
        "disclaimer": ("Educational research output, not investment advice. Based only on historical price/volume "
                       "data from best-effort feeds; past patterns often fail. Do your own research or consult a "
                       "registered adviser before investing."),
    }


# ──────────────────────────────────────────────────────────────────────────
# Tamper-evident persistence
# ──────────────────────────────────────────────────────────────────────────

class ModelStore:
    """Load/save AgentState as JSON signed with HMAC-SHA256.

    A model file that has been edited, truncated or swapped is rejected and
    the agent starts fresh - a poisoned model must never silently drive
    investment suggestions. Writes are atomic (temp file + rename) and the
    file is created owner-read/write only.
    """

    def __init__(self, path: str | os.PathLike | None, secret: str):
        self.path = Path(path) if path else None
        self._key = hmac.new(secret.encode("utf-8"), b"tiberius-ai-model-v1", hashlib.sha256).digest()

    def _sign(self, payload: str) -> str:
        return hmac.new(self._key, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    def load(self) -> AgentState:
        if self.path is None or not self.path.exists():
            return AgentState()
        try:
            envelope = json.loads(self.path.read_text("utf-8"))
            payload = envelope["payload"]
            if not isinstance(payload, str) or not hmac.compare_digest(self._sign(payload), str(envelope["sig"])):
                logger.warning(json.dumps({"event": "ai_model_rejected", "reason": "signature_mismatch"}))
                return AgentState()
            return AgentState.from_dict(json.loads(payload))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning(json.dumps({"event": "ai_model_rejected", "reason": type(exc).__name__}))
            return AgentState()

    def save(self, state: AgentState) -> bool:
        if self.path is None:
            return False
        payload = json.dumps(state.to_dict(), separators=(",", ":"), sort_keys=True)
        envelope = json.dumps({"payload": payload, "sig": self._sign(payload)})
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".ai_model.", dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(envelope)
                os.chmod(tmp, 0o600)
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            return True
        except OSError as exc:
            # Read-only filesystems (e.g. serverless) just keep the model in memory.
            logger.warning(json.dumps({"event": "ai_model_save_failed", "error": type(exc).__name__}))
            return False


# ──────────────────────────────────────────────────────────────────────────
# Multi-horizon ensemble
# ──────────────────────────────────────────────────────────────────────────

_CONVICTION_ORDER = {"high": 3, "medium": 2, "low": 1, "none": 0}


def consensus(results: dict[int, dict]) -> list[dict]:
    """Combine independent 5/10/20-day agents into one conviction view.

    Each horizon has its own learner and its own out-of-sample record, so
    they are partly independent opinions. A horizon only gets a vote if its
    own track record shows an edge; a symbol earns high conviction when at
    least two proven horizons independently rate it favourable (positive
    *pessimistic* score) and none of them rates it unfavourable.
    """
    proven = {h: r for h, r in results.items()
              if r.get("track_record", {}).get("verdict") in ("edge", "weak_edge")}
    by_symbol: dict[str, dict] = {}
    for h, result in sorted(results.items()):
        for row in result.get("ranking", []):
            entry = by_symbol.setdefault(row["symbol"], {
                "symbol": row["symbol"], "favourable_horizons": [], "unfavourable_horizons": [],
                "expected_return_pct": {}, "proven_votes": 0,
            })
            entry["expected_return_pct"][str(h)] = row["expected_return_pct"]
            if h not in proven:
                continue
            if row["score"] > 0:
                entry["favourable_horizons"].append(h)
                entry["proven_votes"] += 1
            elif row["signal"] == "unfavourable":
                entry["unfavourable_horizons"].append(h)

    out = []
    for entry in by_symbol.values():
        fav, unfav = len(entry["favourable_horizons"]), len(entry["unfavourable_horizons"])
        if fav >= 2 and unfav == 0:
            conviction = "high"
        elif fav >= 1 and unfav == 0:
            conviction = "medium"
        elif fav >= 1:
            conviction = "low"   # horizons disagree
        else:
            conviction = "none"
        entry["conviction"] = conviction
        out.append(entry)
    out.sort(key=lambda e: (_CONVICTION_ORDER[e["conviction"]], e["proven_votes"],
                            sum(e["expected_return_pct"].values())), reverse=True)
    return out


# ──────────────────────────────────────────────────────────────────────────
# Merging (full-market training in batches)
# ──────────────────────────────────────────────────────────────────────────

def _merge_learner(a: BanditLearner, b: BanditLearner) -> BanditLearner:
    """Exact combination: evidence is recency-weighted relative to a common
    reference day, then the sufficient statistics simply add."""
    out = BanditLearner(a.dim, a.ridge, a.half_life_days)
    ref = max(a.ref_day, b.ref_day)
    out.ref_day = ref
    for src in (a, b):
        decay = src.gamma ** (ref - src.ref_day) if src.ref_day else 1.0
        for i in range(out.dim):
            for j in range(out.dim):
                out.A[i][j] += src.A[i][j] * decay
            out.b[i] += src.b[i] * decay
        out.weight += src.weight * decay
        out.sq_err += src.sq_err * decay
        out.err_weight += src.err_weight * decay
        out.samples += src.samples
    return out


def merge_states(base: AgentState, other: AgentState) -> AgentState:
    """Combine two agents trained on *disjoint* sets of instruments (e.g. two
    batches of the NSE universe) into one, as if trained together."""
    merged = AgentState()
    for h in set(base.learners) | set(other.learners):
        la, lb = base.learners.get(h), other.learners.get(h)
        merged.learners[h] = _merge_learner(la, lb) if la and lb else BanditLearner.from_dict((la or lb).to_dict())
    for h in set(base.records) | set(other.records):
        ra, rb = base.records.get(h, TrackRecord()), other.records.get(h, TrackRecord())
        merged.records[h] = TrackRecord(
            dates=ra.dates + rb.dates, ic_sum=ra.ic_sum + rb.ic_sum, ic_sq_sum=ra.ic_sq_sum + rb.ic_sq_sum,
            top_hits=ra.top_hits + rb.top_hits, spread_sum=ra.spread_sum + rb.spread_sum,
            eval_through=max(ra.eval_through, rb.eval_through), info_through=max(ra.info_through, rb.info_through),
        )
    for h in set(base.learned_until) | set(other.learned_until):
        cursors = dict(base.learned_until.get(h, {}))
        for symbol, day in other.learned_until.get(h, {}).items():
            cursors[symbol] = max(cursors.get(symbol, -1), day)
        merged.learned_until[h] = cursors
    merged.updated_at = max(base.updated_at, other.updated_at)
    return merged


def is_empty(state: AgentState) -> bool:
    return not any(l.samples for l in state.learners.values())
