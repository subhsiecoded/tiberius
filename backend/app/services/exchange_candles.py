from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx

from app.config import get_settings
from app.services import live_quotes
from app.services.session_clock import IST

logger = logging.getLogger("tiberius.candles")

BASE_URL = "https://api.upstox.com/v3/historical-candle"
SPANS = {"1m": ("minutes", 1, 7), "5m": ("minutes", 5, 29), "15m": ("minutes", 15, 29), "1h": ("hours", 1, 85)}
MIN_ROWS = 5
SPLIT_JUMP = 1.6
_state = {"backoff_until": 0.0}


def parse(payload: dict) -> list[dict]:
    out = []
    for raw in ((payload or {}).get("data") or {}).get("candles") or []:
        if not isinstance(raw, (list, tuple)) or len(raw) < 6:
            continue
        stamp = raw[0]
        try:
            ts = datetime.fromisoformat(stamp).timestamp() if isinstance(stamp, str) else float(stamp)
            values = [float(v) for v in raw[1:5]]
            volume = max(0, int(float(raw[5] or 0)))
        except (TypeError, ValueError):
            continue
        if ts > 1e11:
            ts /= 1000
        o, h, low, c = values
        if not all(math.isfinite(v) and v > 0 for v in values) or h < max(o, c, low) or low > min(o, c, h):
            continue
        out.append({"ts": int(ts), "open": o, "high": h, "low": low, "close": c, "volume": volume})
    return out


def merge(*parts: list[dict]) -> list[dict]:
    by_ts: dict[int, dict] = {}
    for part in parts:
        for row in part:
            by_ts[row["ts"]] = row
    return [by_ts[ts] for ts in sorted(by_ts)]


def looks_unadjusted(rows: list[dict]) -> bool:
    for before, after in zip(rows, rows[1:]):
        ratio = after["open"] / before["close"]
        if ratio > SPLIT_JUMP or ratio < 1 / SPLIT_JUMP:
            return True
    return False


async def get(symbol: str, interval: str, client: httpx.AsyncClient | None = None) -> list[dict] | None:
    token = get_settings().upstox_access_token
    span = SPANS.get(interval)
    if not token or not span or time.time() < _state["backoff_until"]:
        return None
    key = live_quotes.key_for(symbol)
    if not key:
        return None
    unit, size, days = span
    today = datetime.now(IST).date()
    path = quote(key, safe="")
    urls = [f"{BASE_URL}/{path}/{unit}/{size}/{today.isoformat()}/{(today - timedelta(days=days)).isoformat()}",
            f"{BASE_URL}/intraday/{path}/{unit}/{size}"]
    owns = client is None
    client = client or httpx.AsyncClient(timeout=8.0)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        responses = await asyncio.gather(*(client.get(url, headers=headers) for url in urls), return_exceptions=True)
    finally:
        if owns:
            await client.aclose()
    parts = []
    for response in responses:
        if isinstance(response, BaseException):
            logger.info("exchange candles failed: %s", type(response).__name__)
            return None
        if response.status_code == 429:
            _state["backoff_until"] = time.time() + 60
            return None
        if response.status_code != 200:
            return None
        try:
            parts.append(parse(response.json()))
        except ValueError:
            return None
    rows = merge(*parts)
    if len(rows) < MIN_ROWS or looks_unadjusted(rows):
        return None
    return rows
