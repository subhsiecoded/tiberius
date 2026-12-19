from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone

from app.services import research_data
from app.services.advisor.analytics import price_history_stats, trend_label
from app.services.candle_history import get_candle_snapshot
from app.services.india_screener import ADVISOR_CACHE_PREFIX
from app.services.memory_store import store

logger = logging.getLogger("tiberius.stock")
IST = timezone(timedelta(hours=5, minutes=30))
_cache: dict[str, tuple[float, dict]] = {}
CACHE_SECONDS = 60


def _f(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _r(value, digits: int = 2) -> float | None:
    number = _f(value)
    return None if number is None else round(number, digits)


async def _step(name: str, coro, seconds: float, errors: dict):
    try:
        return await asyncio.wait_for(coro, timeout=seconds)
    except Exception as exc:
        errors[name] = type(exc).__name__
        logger.info("stock detail %s failed: %s", name, type(exc).__name__)
        return None


def pivots(candles: list[dict], now: datetime | None = None) -> dict | None:
    rows = sorted((c for c in candles if _f(c.get("high")) and _f(c.get("low")) and _f(c.get("close"))), key=lambda c: _ts(c))
    if len(rows) < 2:
        return None
    today = (now or datetime.now(IST)).astimezone(IST).date()
    last = rows[-1]
    base = rows[-2] if datetime.fromtimestamp(_ts(last), IST).date() >= today else last
    h, l, c = float(base["high"]), float(base["low"]), float(base["close"])
    p = (h + l + c) / 3
    return {"basis": datetime.fromtimestamp(_ts(base), IST).date().isoformat(), "pivot": _r(p),
            "r1": _r(2 * p - l), "r2": _r(p + (h - l)), "r3": _r(h + 2 * (p - l)),
            "s1": _r(2 * p - h), "s2": _r(p - (h - l)), "s3": _r(l - 2 * (h - p)),
            "prev_high": _r(h), "prev_low": _r(l), "prev_close": _r(c)}


def _ts(candle: dict) -> float:
    ts = candle.get("ts")
    if isinstance(ts, datetime):
        return ts.timestamp()
    if isinstance(ts, str):
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0
    return float(ts or 0)


def screener_rows() -> list[dict]:
    raw = store.get(ADVISOR_CACHE_PREFIX + "EQ")
    if not raw:
        return []
    try:
        return json.loads(raw).get("rows") or []
    except ValueError:
        return []


def peers_from(rows: list[dict], symbol: str, industry: str | None, members: dict[str, dict], limit: int = 8) -> list[dict]:
    if not industry:
        return []
    same = {s for s, m in members.items() if (m.get("industry") or "").lower() == industry.lower()}
    picked = [r for r in rows if r.get("symbol") in same and r.get("symbol") != symbol]
    picked.sort(key=lambda r: _f(r.get("market_cap")) or _f(r.get("turnover")) or 0, reverse=True)
    return [{"symbol": r["symbol"], "name": members.get(r["symbol"], {}).get("name") or r.get("name"), "ltp": _r(r.get("ltp")),
             "change_pct": _r(r.get("change_pct")), "market_cap": _f(r.get("market_cap")), "pe": _r(r.get("trailing_pe")),
             "pb": _r(r.get("price_to_book")), "return_1y_pct": _r(r.get("fifty_two_week_change_pct"))} for r in picked[:limit]]


def snapshot_fields(row: dict | None) -> dict:
    if not row:
        return {}
    keys = ("market_cap", "average_volume", "relative_volume", "fifty_two_week_high", "fifty_two_week_low",
            "fifty_day_average", "two_hundred_day_average", "trailing_pe", "forward_pe", "price_to_book", "eps_ttm",
            "dividend_yield_pct", "day_range_position_pct", "turnover", "isin", "series")
    return {k: row.get(k) for k in keys if row.get(k) is not None}


def _ema_series(values: list[float], period: int) -> list[float]:
    if len(values) < period:
        return []
    k = 2 / (period + 1)
    out = [sum(values[:period]) / period]
    for v in values[period:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def extra_indicators(candles: list[dict]) -> dict:
    rows = sorted((c for c in candles if _f(c.get("close"))), key=_ts)
    closes = [float(c["close"]) for c in rows]
    out: dict = {}
    for period in (50, 200):
        if len(closes) >= period:
            out[f"sma{period}"] = round(sum(closes[-period:]) / period, 2)
    fast, slow = _ema_series(closes, 12), _ema_series(closes, 26)
    if slow:
        macd = [f - s for f, s in zip(fast[len(fast) - len(slow):], slow)]
        signal = _ema_series(macd, 9)
        if signal:
            out.update(macd=round(macd[-1], 2), macd_signal=round(signal[-1], 2), macd_hist=round(macd[-1] - signal[-1], 2))
    if len(rows) >= 15:
        trs = []
        for prev, cur in zip(rows[-15:], rows[-14:]):
            h, l, pc = float(cur.get("high") or cur["close"]), float(cur.get("low") or cur["close"]), float(prev["close"])
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        out["atr14"] = round(sum(trs) / len(trs), 2)
        out["atr14_pct"] = round(out["atr14"] / closes[-1] * 100, 2) if closes[-1] else None
    if len(closes) >= 20:
        window = closes[-20:]
        mean = sum(window) / 20
        sd = math.sqrt(sum((x - mean) ** 2 for x in window) / 20)
        out.update(bb_upper=round(mean + 2 * sd, 2), bb_lower=round(mean - 2 * sd, 2))
    return out


def technical_read(stats: dict | None, ltp: float | None, candles: list[dict] | None = None) -> dict:
    if not stats:
        return {}
    tech = {**(stats.get("technicals") or {}), **extra_indicators(candles or [])}
    out = {"trend": trend_label(stats), **{k: v for k, v in tech.items() if v is not None and k != "latest_close"}}
    rsi = _f(tech.get("rsi14"))
    if rsi is not None:
        out["rsi_label"] = "overbought" if rsi >= 70 else "oversold" if rsi <= 30 else "strong" if rsi >= 55 else "weak" if rsi <= 45 else "neutral"
    macd, signal = _f(tech.get("macd")), _f(tech.get("macd_signal"))
    if macd is not None and signal is not None:
        out["macd_label"] = "bullish" if macd > signal else "bearish"
    price = _f(ltp) or _f(stats.get("last_close"))
    if price:
        for key in ("sma20", "sma50", "sma200", "ema12", "ema26"):
            level = _f(tech.get(key))
            if level:
                out[f"vs_{key}_pct"] = round((price / level - 1) * 100, 2)
    return out


async def stock_detail(symbol: str, quote: dict | None = None) -> dict:
    hit = _cache.get(symbol)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        cached = dict(hit[1])
        if quote:
            cached["quote"] = quote
        return cached
    errors: dict[str, str] = {}
    from app.services.advisor.market_state import index_members

    profile_t = _step("fundamentals", research_data.company_profile(symbol), 9, errors)
    daily_t = _step("history", get_candle_snapshot(symbol, "1d", fresh_ttl=3600, history_range="5y"), 10, errors)
    actions_t = _step("corporate_actions", research_data.corporate_actions(symbol), 8, errors)
    members_t = _step("index", index_members(), 8, errors)
    profile, daily, actions, members = await asyncio.gather(profile_t, daily_t, actions_t, members_t)
    members = members or {}
    name = (profile or {}).get("name") or members.get(symbol, {}).get("name") or symbol.removesuffix(".NS").removesuffix(".BO")
    from app.services import newsroom
    company = await _step("news", newsroom.company_news(symbol, 8), 10, errors) or {}
    news = [{"title": n["title"], "source": n["publisher"], "published": n["published"], "url": n["url"]}
            for n in company.get("items") or []]
    stats = None
    if daily:
        try:
            stats = price_history_stats(daily)
        except ValueError:
            errors["history"] = "too short"
    rows = screener_rows()
    row = next((r for r in rows if r.get("symbol") == symbol), None)
    industry = members.get(symbol, {}).get("industry") or (profile or {}).get("industry")
    ltp = (quote or {}).get("ltp") or (row or {}).get("ltp") or (stats or {}).get("last_close")
    detail = {
        "symbol": symbol, "name": name, "index_industry": members.get(symbol, {}).get("industry"),
        "in_nifty500": symbol in members, "quote": quote, "snapshot": snapshot_fields(row), "profile": profile,
        "stats": stats, "technicals": technical_read(stats, ltp, daily), "pivots": pivots(daily or []),
        "actions": {"dividends": (actions or {}).get("dividends", [])[:6], "splits_and_bonus": (actions or {}).get("splits_and_bonus", [])[:4]}
        if actions else None,
        "peers": peers_from(rows, symbol, industry, members),
        "news": [{"title": n.get("title"), "source": n.get("source"), "published": n.get("published"), "url": n.get("url")} for n in news[:8]],
        "errors": errors, "built_at": time.time(),
    }
    _cache[symbol] = (time.time(), detail)
    if len(_cache) > 200:
        for key, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:50]:
            _cache.pop(key, None)
    return detail
