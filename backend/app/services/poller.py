import asyncio
import logging

from app.services import market_data, yahoo_client
from app.services.cache import publish_quote
from app.services.upstox import feed as upstox_feed
from app.services.watch_registry import registry

logger = logging.getLogger("tiberius.poller")


async def run(interval_seconds: float, cache_ttl_seconds: int) -> None:
    base_delay = max(float(interval_seconds), 1.0)
    retry_delay = base_delay
    while True:
        symbols = [s for s in registry.active_symbols() if not upstox_feed.covers(s)]
        if not symbols:
            retry_delay = base_delay
            await asyncio.sleep(base_delay)
            continue
        try:
            quotes = await market_data.get_quotes(symbols)
            for quote in quotes.values():
                publish_quote(quote, ttl_seconds=cache_ttl_seconds)
            retry_delay = base_delay
        except Exception as exc:
            logger.warning(
                "poll failed for %d symbols (%s) - retrying in %.0fs",
                len(symbols), yahoo_client.error_summary(exc), min(max(retry_delay * 2, base_delay), 60.0),
            )
            retry_delay = min(max(retry_delay * 2, base_delay), 60.0)
            await asyncio.sleep(retry_delay)
            continue
        await asyncio.sleep(base_delay)
