import asyncio
import json
import logging
from datetime import date, timedelta

import httpx
import websockets

logger = logging.getLogger("tiberius.finnhub")

WS_URL = "wss://ws.finnhub.io?token={token}"
NEWS_URL = "https://finnhub.io/api/v1/company-news"


def looks_like_us_symbol(symbol: str) -> bool:
    return "." not in symbol and ":" not in symbol and symbol.isupper()


async def get_company_news(api_key: str, symbol: str, days: int = 7) -> list[dict]:
    to_date = date.today()
    from_date = to_date - timedelta(days=days)
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(
            NEWS_URL,
            params={"symbol": symbol, "from": from_date.isoformat(), "to": to_date.isoformat(), "token": api_key},
        )
        resp.raise_for_status()
        items = resp.json()

    return [
        {
            "headline": item.get("headline"),
            "url": item.get("url"),
            "source": item.get("source"),
            "ts": item.get("datetime"),
        }
        for item in items
        if item.get("headline") and item.get("url")
    ][:20]


async def stream(api_key: str, get_watched_symbols, on_tick) -> None:
    backoff = 1.0
    subscribed: set[str] = set()

    while True:
        try:
            async with websockets.connect(WS_URL.format(token=api_key)) as ws:
                logger.info("Finnhub WS connected")
                backoff = 1.0
                subscribed.clear()

                async def resync_subscriptions():
                    while True:
                        wanted = {s for s in get_watched_symbols() if looks_like_us_symbol(s)}
                        for symbol in wanted - subscribed:
                            await ws.send(json.dumps({"type": "subscribe", "symbol": symbol}))
                            subscribed.add(symbol)
                        for symbol in subscribed - wanted:
                            await ws.send(json.dumps({"type": "unsubscribe", "symbol": symbol}))
                            subscribed.discard(symbol)
                        await asyncio.sleep(5)

                resync_task = asyncio.create_task(resync_subscriptions())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") != "trade":
                            continue
                        for trade in msg.get("data", []):
                            await on_tick(
                                {
                                    "symbol": trade["s"],
                                    "ltp": trade["p"],
                                    "volume": trade.get("v", 0),
                                    "ts": trade["t"] / 1000,
                                    "source": "stream",
                                }
                            )
                finally:
                    resync_task.cancel()
        except Exception as exc:
            logger.warning("Finnhub WS dropped (%s) - retrying in %.1fs, quote polling continues meanwhile", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)
