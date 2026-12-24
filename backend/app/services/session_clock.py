from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("tiberius.clock")
IST = timezone(timedelta(hours=5, minutes=30))

PRE_OPEN = 9 * 60
CONTINUOUS_OPEN = 9 * 60 + 15
CONTINUOUS_CLOSE = 15 * 60 + 30
AUCTION_CLOSE = 15 * 60 + 45
POST_CLOSE_START = 15 * 60 + 50
POST_CLOSE_END = 16 * 60

LABELS = {
    "pre-open": "Pre-open",
    "open": "Open",
    "closing-auction": "Closing auction",
    "post-close": "Post-close session",
    "closed": "Closed",
}
HOURS_TEXT = ("pre-open 09:00-09:15, continuous trading 09:15-15:30 IST, closing auction 15:30-15:45 for stocks with "
              "derivatives, post-close session 15:50-16:00")

_holidays: dict[str, str] = {}
_loaded = {"at": 0.0, "task": None}


def remember_holidays(rows: list[dict]) -> None:
    for row in rows or []:
        if row.get("type") != "TRADING_HOLIDAY" or not row.get("date"):
            continue
        closed = row.get("closed") or []
        if not closed or "NSE" in closed:
            _holidays[str(row["date"])[:10]] = row.get("name") or "exchange holiday"


async def refresh_holidays() -> None:
    from app.services import research_data

    try:
        remember_holidays(await research_data.market_holidays())
        _loaded["at"] = time.time()
    except Exception as exc:
        _loaded["at"] = time.time() - 12 * 3600 + 600
        logger.info("exchange holiday list unavailable: %s", type(exc).__name__)


def ensure_holidays() -> None:
    if time.time() - _loaded["at"] < 12 * 3600:
        return
    task = _loaded["task"]
    if task is not None and not task.done():
        return
    try:
        _loaded["task"] = asyncio.get_running_loop().create_task(refresh_holidays())
    except RuntimeError:
        pass


def day_closed(now: datetime | None = None) -> str | None:
    now = (now or datetime.now(IST)).astimezone(IST)
    if now.weekday() >= 5:
        return "weekend"
    return _holidays.get(now.date().isoformat())


def phase(now: datetime | None = None) -> str:
    now = (now or datetime.now(IST)).astimezone(IST)
    if day_closed(now):
        return "closed"
    minutes = now.hour * 60 + now.minute
    if PRE_OPEN <= minutes < CONTINUOUS_OPEN:
        return "pre-open"
    if CONTINUOUS_OPEN <= minutes < CONTINUOUS_CLOSE:
        return "open"
    if CONTINUOUS_CLOSE <= minutes < AUCTION_CLOSE:
        return "closing-auction"
    if POST_CLOSE_START <= minutes < POST_CLOSE_END:
        return "post-close"
    return "closed"


def session(now: datetime | None = None) -> str:
    current = phase(now)
    if current == "closing-auction":
        return "open"
    return current if current in ("open", "pre-open") else "closed"


def next_open(now: datetime | None = None) -> datetime:
    now = (now or datetime.now(IST)).astimezone(IST)
    day = now.replace(hour=9, minute=15, second=0, microsecond=0)
    if now >= day:
        day += timedelta(days=1)
    for _ in range(15):
        if not day_closed(day):
            return day
        day += timedelta(days=1)
    return day


def describe(now: datetime | None = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    current = phase(now)
    why = day_closed(now)
    label = f"Closed ({why})" if why else LABELS[current]
    out = {"label": label, "open": current in ("open", "closing-auction"), "phase": current, "date": now.date().isoformat(),
           "source": "clock"}
    if why:
        out["day_closed"] = why
    if current in ("closed", "post-close", "pre-open"):
        out["next_open"] = next_open(now).isoformat()
    return out
