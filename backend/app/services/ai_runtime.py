"""Process-wide runtime for the quant agent, shared by the `/api/ai/suggest`
endpoint and Tiberius AI's `run_quant_model` tool - one learner, one
lock, one signed model file, however it is reached.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from app.config import get_settings
from app.services import ai_advisor
from app.services.candle_history import get_candle_snapshot
from app.services.india_screener import ScreenerUnavailable, screen_india
from app.services.symbols import normalize_symbol

logger = logging.getLogger("tiberius.ai")

HISTORY_TTL_SECONDS = 60 * 60   # daily bars - an hour-old copy is fine
FETCH_CONCURRENCY = 4           # stay polite to the upstream provider
INDIA_UNIVERSE_SIZE = 30


class QuantError(Exception):
    """A user-facing problem (bad input, provider down) with an HTTP status."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


# Learning is single-writer; the number crunching runs in a worker thread so
# the event loop (and with it the live tick stream) never stalls.
_lock = asyncio.Lock()
_state: ai_advisor.AgentState | None = None
_store: ai_advisor.ModelStore | None = None


def _model_key() -> str:
    settings = get_settings()
    return settings.ai_model_key or settings.app_secret_key


def get_store() -> ai_advisor.ModelStore:
    global _store
    if _store is None:
        _store = ai_advisor.ModelStore(get_settings().ai_model_path or None, _model_key())
    return _store


def _load_state() -> ai_advisor.AgentState:
    """Runtime model if present, else the shipped full-market base model."""
    state = get_store().load()
    base_path = get_settings().ai_base_model_path
    if ai_advisor.is_empty(state) and base_path:
        path = Path(base_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        if path.exists():
            base = ai_advisor.ModelStore(path, _model_key()).load()
            if not ai_advisor.is_empty(base):
                logger.info(json.dumps({"event": "ai_base_model_loaded",
                                        "samples": {h: l.samples for h, l in base.learners.items()}}))
                return base
    return state


async def get_state() -> ai_advisor.AgentState:
    global _state
    if _state is None:
        _state = await asyncio.to_thread(_load_state)
    return _state


def reset_for_tests() -> None:
    global _state, _store
    _state = None
    _store = None


def parse_symbols(raw: str | list[str] | None) -> list[str]:
    items = raw.split(",") if isinstance(raw, str) else list(raw or [])
    out: list[str] = []
    for item in items:
        symbol = normalize_symbol(str(item))
        if symbol and symbol not in out:
            out.append(symbol)
    return out


async def fetch_series(symbols: list[str]) -> tuple[list[ai_advisor.SymbolSeries], list[dict]]:
    settings = get_settings()
    gate = asyncio.Semaphore(FETCH_CONCURRENCY)
    skipped: list[dict] = []

    async def one(symbol: str) -> ai_advisor.SymbolSeries | None:
        async with gate:
            try:
                candles = await get_candle_snapshot(
                    symbol, "1d", fresh_ttl=HISTORY_TTL_SECONDS, history_range=settings.ai_history_range
                )
            except (httpx.HTTPError, httpx.TimeoutException, ValueError) as exc:
                skipped.append({"symbol": symbol, "reason": f"history unavailable ({type(exc).__name__})"})
                return None
        series = await asyncio.to_thread(ai_advisor.prepare_series, symbol, candles)
        if series is None:
            skipped.append({"symbol": symbol, "reason": f"needs at least {ai_advisor.MIN_BARS} daily bars"})
        return series

    results = await asyncio.gather(*(one(s) for s in symbols))
    return [s for s in results if s is not None], skipped


async def resolve_universe(symbols: list[str], universe: str) -> list[str]:
    settings = get_settings()
    wanted = list(symbols)
    if universe == "india":
        try:
            payload = await screen_india(category="turnover", series="EQ", limit=INDIA_UNIVERSE_SIZE)
        except (httpx.HTTPError, httpx.TimeoutException, ValueError, ScreenerUnavailable) as exc:
            raise QuantError(503, "NSE universe unavailable right now - try again shortly") from exc
        for row in payload.get("results", []):
            symbol = normalize_symbol(str(row.get("symbol", "")))
            if symbol and symbol not in wanted:
                wanted.append(symbol)
    wanted = wanted[: max(1, settings.ai_max_universe)]
    if not wanted:
        raise QuantError(422, "Give ai-suggest some symbols (or use universe=india)")
    return wanted


async def run_quant(
    symbols: list[str],
    universe: str = "custom",
    horizon: int = 10,
    risk: str = "medium",
    top: int = 5,
    ensemble: bool = True,
) -> dict:
    """Learn (walk-forward, delayed rewards) and suggest. With `ensemble`,
    all three horizon agents learn and vote, and the result carries a
    per-symbol conviction view alongside the requested horizon's plan.
    """
    if horizon not in ai_advisor.ALLOWED_HORIZONS:
        raise QuantError(422, f"horizon must be one of {list(ai_advisor.ALLOWED_HORIZONS)}")
    if risk not in ai_advisor.RISK_PROFILES:
        raise QuantError(422, "risk must be low, medium or high")
    top = max(1, min(10, int(top)))

    wanted = await resolve_universe(symbols, universe)
    series, skipped = await fetch_series(wanted)
    if not series:
        raise QuantError(503, "No usable price history for the requested symbols")

    horizons = list(ai_advisor.ALLOWED_HORIZONS) if ensemble else [horizon]
    async with _lock:
        state = await get_state()

        def work() -> tuple[dict, dict[int, dict]]:
            stats, results = {}, {}
            for h in horizons:
                stats[h] = ai_advisor.learn(state, series, h)
                results[h] = ai_advisor.suggest(state, series, h, top=top, risk=risk)
            return stats, results

        stats, results = await asyncio.to_thread(work)
        persisted = await asyncio.to_thread(get_store().save, state)

    primary = results[horizon]
    payload = {
        **primary,
        "universe": [s.symbol for s in series],
        "skipped": skipped,
        "learning": {**stats[horizon], "model_persisted": persisted},
    }
    if ensemble:
        payload["consensus"] = ai_advisor.consensus(results)[: max(top * 2, 10)]
        payload["horizon_verdicts"] = {
            str(h): r["track_record"].get("verdict") for h, r in sorted(results.items())
        }
    logger.info(json.dumps({
        "event": "ai_quant", "universe": len(series), "horizon": horizon, "risk": risk,
        "ensemble": ensemble, "verdict": primary["track_record"]["verdict"],
        "learned": stats[horizon]["samples_learned_this_run"],
    }))
    return payload


async def status() -> dict:
    state = await get_state()
    return {
        "updated_at": state.updated_at or None,
        "horizons": {
            str(h): {
                "samples_learned": state.learner(h).samples,
                "symbols_seen": len(state.learned_until.get(h, {})),
                "track_record": state.record(h).summary(h),
            }
            for h in ai_advisor.ALLOWED_HORIZONS
        },
    }


# ──────────────────────────────────────────────────────────────────────────
# Recursive learning while the backend runs
# ──────────────────────────────────────────────────────────────────────────

IST = timezone(timedelta(hours=5, minutes=30))


def seconds_until_next_close(now: datetime | None = None, hour: int = 16, minute: int = 45) -> float:
    """Seconds until the next weekday 16:45 IST - after NSE's close, once prices have settled."""
    now = (now or datetime.now(IST)).astimezone(IST)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    while target.weekday() >= 5:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def nightly_learning_loop(symbols: list[str]) -> None:
    """Every weekday after the close, the quant agents learn the new day across the
    most-followed NSE stocks and the model is saved - so the live model keeps
    improving on top of the shipped full-market base model."""
    while True:
        await asyncio.sleep(seconds_until_next_close())
        try:
            result = await run_quant(symbols, universe="custom", horizon=10, risk="medium", top=5, ensemble=True)
            logger.info(json.dumps({"event": "ai_nightly_learning", "learned": result.get("learning", {}).get(
                "samples_learned_this_run"), "symbols": len(symbols)}))
        except Exception as exc:  # noqa: BLE001 - try again tomorrow, never crash the server
            logger.warning(json.dumps({"event": "ai_nightly_learning_failed", "error": type(exc).__name__}))
