import json
import time

from app.services.memory_store import store
from app.services.pubsub import broker

QUOTE_KEY = "quote:{symbol}"
HEARTBEAT_KEY = "last_tick_at:{symbol}"
STALE_AFTER_SECONDS = 10
MIN_HOLD_SECONDS = 15
MAX_HELD_SYMBOLS = 20_000

_held: dict[str, tuple[int, float, float]] = {}
quote_listeners: list = []


def quote_rank(quote: dict) -> int:
    if quote.get("feed") != "exchange":
        return 1
    return 3 if quote.get("source") == "stream" else 2


def _seconds(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value / 1000 if value > 1e11 else float(value)


def _outranked(symbol: str, rank: int, traded_at: float | None, now: float) -> bool:
    held = _held.get(symbol)
    if held is None or now >= held[2]:
        return False
    held_rank, held_ts, _until = held
    if rank < held_rank and held_rank > 1:
        if rank == 1:
            return True
        return traded_at is None or traded_at <= held_ts
    return rank > 1 and held_rank > 1 and traded_at is not None and held_ts - traded_at > 1.0


def publish_quote(quote: dict, ttl_seconds: int = 5) -> bool:
    symbol = quote["symbol"]
    now = time.time()
    rank = quote_rank(quote)
    traded_at = _seconds(quote.get("ts"))
    if _outranked(symbol, rank, traded_at, now):
        return False
    if len(_held) > MAX_HELD_SYMBOLS:
        for key in [k for k, v in _held.items() if v[2] < now]:
            _held.pop(key, None)
    _held[symbol] = (rank, min(traded_at or now, now), now + max(MIN_HOLD_SECONDS, ttl_seconds))
    payload = json.dumps({k: v for k, v in quote.items() if k != "instrument_key"})
    store.set(QUOTE_KEY.format(symbol=symbol), payload, ttl_seconds)
    broker.publish(f"ticks:{symbol}", payload)
    store.set(HEARTBEAT_KEY.format(symbol=symbol), now, STALE_AFTER_SECONDS * 6)
    for listener in quote_listeners:
        listener(quote)
    return True


def get_cached_quote(symbol: str) -> dict | None:
    raw = store.get(QUOTE_KEY.format(symbol=symbol))
    if raw is None:
        return None
    return json.loads(raw)


def get_staleness(symbol: str) -> dict:
    last = store.get(HEARTBEAT_KEY.format(symbol=symbol))
    if last is None:
        return {"symbol": symbol, "stale": True, "age_seconds": None}
    age = time.time() - float(last)
    return {"symbol": symbol, "stale": age > STALE_AFTER_SECONDS, "age_seconds": round(age, 1)}
