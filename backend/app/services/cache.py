import json
import time

from app.services.memory_store import store
from app.services.pubsub import broker

QUOTE_KEY = "quote:{symbol}"
HEARTBEAT_KEY = "last_tick_at:{symbol}"
STALE_AFTER_SECONDS = 10


def publish_quote(quote: dict, ttl_seconds: int = 5) -> None:
    symbol = quote["symbol"]
    payload = json.dumps({k: v for k, v in quote.items() if k != "instrument_key"})
    store.set(QUOTE_KEY.format(symbol=symbol), payload, ttl_seconds)
    broker.publish(f"ticks:{symbol}", payload)
    store.set(HEARTBEAT_KEY.format(symbol=symbol), time.time(), STALE_AFTER_SECONDS * 6)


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
