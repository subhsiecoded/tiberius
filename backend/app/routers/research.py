import asyncio
import logging
import time
from datetime import date, datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from app.rate_limit import limiter
from app.services import analytics, newsroom
from app.services.candle_history import get_candle_snapshot
from app.services.symbols import normalize_symbol

logger = logging.getLogger("tiberius.research")
router = APIRouter(prefix="/api/research", tags=["research"])
IST = timezone(timedelta(hours=5, minutes=30))
RANGES = {"6m": ("1y", 126), "1y": ("1y", None), "2y": ("2y", None), "5y": ("5y", None), "10y": ("10y", None)}
BENCH = ("^NSEI", "Nifty 50")


def _symbol(raw: str) -> str:
    sym = normalize_symbol(raw)
    if sym is None:
        raise HTTPException(status_code=422, detail=f"'{raw[:24]}' is not a valid symbol")
    return sym


async def _daily(symbol: str, history: str) -> list[dict]:
    try:
        return await get_candle_snapshot(symbol, "1d", fresh_ttl=900, history_range=history)
    except (httpx.HTTPError, httpx.TimeoutException, ValueError):
        return []


def _trim(candles: list[dict], keep: int | None) -> list[dict]:
    return candles[-keep:] if keep and len(candles) > keep else candles


async def _closes(symbols: list[str], range_key: str) -> dict[str, dict[str, float]]:
    history, keep = RANGES[range_key]
    rows = await asyncio.gather(*(_daily(s, history) for s in symbols))
    return {s: analytics.daily_closes(_trim(c, keep)) for s, c in zip(symbols, rows)}


@router.get("/news/top")
@limiter.limit("60/minute")
async def news_top(request: Request, hours: int = Query(24, ge=1, le=168), limit: int = Query(20, ge=1, le=50)) -> dict:
    await newsroom.refresh()
    tg = await newsroom.tagger()
    return newsroom.top_stories(hours, limit, names=tg.names)


@router.get("/news/trends")
@limiter.limit("60/minute")
async def news_trends(request: Request, hours: int = Query(24, ge=6, le=72)) -> dict:
    await newsroom.refresh()
    return newsroom.trends(hours, tg=await newsroom.tagger())


@router.get("/news/company/{symbol}")
@limiter.limit("60/minute")
async def news_company(request: Request, symbol: str) -> dict:
    return await newsroom.company_news(_symbol(symbol))


@router.get("/news/search")
@limiter.limit("30/minute")
async def news_search(request: Request, q: str = Query(..., min_length=2, max_length=80)) -> dict:
    return {"query": q, "items": await newsroom.search(q, 12)}


@router.get("/news/open")
@limiter.limit("120/minute")
async def news_open(request: Request, t: str = Query(..., min_length=10, max_length=4000)) -> dict:
    url = await newsroom.resolve(t)
    if not url:
        raise HTTPException(status_code=404, detail="This link has expired or is not valid.")
    return {"url": url}


def _fmt_cr(x: float | None) -> str:
    return f"₹{abs(x):,.0f} cr" if x is not None else "n/a"


def watch_points(state: dict, holiday: dict | None, ipos: list[dict], today: date) -> list[str]:
    out: list[str] = []
    idx = {i.get("label"): i for i in state.get("indices") or []}
    nifty = idx.get("Nifty 50")
    if nifty and nifty.get("change_pct") is not None:
        out.append(f"Nifty 50 {'up' if nifty['change_pct'] >= 0 else 'down'} {abs(nifty['change_pct']):.2f}% at {nifty.get('ltp'):,.2f}"
                   if nifty.get("ltp") else f"Nifty 50 change {nifty['change_pct']:+.2f}%")
    vix = idx.get("India VIX")
    if vix and vix.get("ltp"):
        level = "calm" if vix["ltp"] < 13 else "normal" if vix["ltp"] < 18 else "nervous"
        out.append(f"India VIX {vix['ltp']:.2f} ({level}; {vix.get('change_pct', 0):+.2f}%)")
    flows = state.get("flows") or {}
    for key, label in (("fii", "FIIs"), ("dii", "DIIs")):
        net = (flows.get(key) or {}).get("net_cr")
        if net is not None:
            out.append(f"{label} net {'bought' if net >= 0 else 'sold'} {_fmt_cr(net)} in cash on {flows.get('date') or 'the last session'}")
    nifty_d = (state.get("derivatives") or {}).get("nifty") or {}
    if nifty_d.get("days_to_expiry") == 0:
        out.append(f"Nifty weekly options expire today ({nifty_d.get('expiry')}); expect pinning near max pain {nifty_d.get('max_pain')}")
    elif nifty_d.get("expiry"):
        out.append(f"Next Nifty expiry {nifty_d['expiry']} ({nifty_d.get('days_to_expiry')} days); PCR {nifty_d.get('pcr_oi')}, "
                   f"call wall {nifty_d.get('resistance_call_oi')}, put wall {nifty_d.get('support_put_oi')}")
    movers = sorted((g for g in state.get("global") or [] if g.get("change_pct") is not None), key=lambda g: -abs(g["change_pct"]))
    if movers:
        out.append("Biggest global moves: " + ", ".join(f"{g['label']} {g['change_pct']:+.2f}%" for g in movers[:3]))
    open_ipos = [i for i in ipos if i.get("status") == "open"]
    if open_ipos:
        out.append("IPOs open: " + ", ".join(i["name"] for i in open_ipos[:4]))
    if holiday:
        days = (date.fromisoformat(holiday["date"]) - today).days
        out.append(f"Market holiday {'today' if days == 0 else 'tomorrow' if days == 1 else 'on ' + holiday['date']}: {holiday['name']}")
    return out


async def _bounded(coro, seconds: float, default=None):
    try:
        return await asyncio.wait_for(coro, seconds)
    except Exception as exc:
        logger.info("brief part failed: %s", type(exc).__name__)
        return default


@router.get("/brief")
@limiter.limit("30/minute")
async def brief(request: Request) -> dict:
    from app.services import ipo_feed, research_data
    from app.services.advisor import market_state

    state_t = asyncio.create_task(_bounded(market_state.snapshot(), 25, {}))
    ipo_t = asyncio.create_task(_bounded(ipo_feed.calendar(), 10, {}))
    hol_t = asyncio.create_task(_bounded(research_data.market_holidays(), 10, []))
    await _bounded(newsroom.refresh(), 15)
    tg = await newsroom.tagger()
    state, ipo_payload, holidays = await state_t, await ipo_t, await hol_t
    today = datetime.now(IST).date()
    upcoming = sorted((h for h in holidays or [] if h.get("date") and h.get("type") == "TRADING_HOLIDAY"
                       and today.isoformat() <= h["date"] <= (today + timedelta(days=14)).isoformat()), key=lambda h: h["date"])
    holiday = upcoming[0] if upcoming else None
    ipos = [i for i in (ipo_payload or {}).get("ipos") or [] if i.get("status") in ("open", "upcoming")][:8]
    tr = newsroom.trends(24, tg=tg)
    return {
        "as_of": time.time(), "date": today.isoformat(), "session": state.get("session"),
        "market_status": state.get("market_status"), "regime": {k: (state.get("regime") or {}).get(k) for k in ("label", "score", "headline", "stance")},
        "narrative": state.get("narrative"), "indices": state.get("indices") or [], "sectors": state.get("sector_indices") or [],
        "global": state.get("global") or [], "flows": state.get("flows"), "derivatives": state.get("derivatives"),
        "breadth": state.get("breadth") or {}, "leaders": state.get("leaders") or {},
        "watch": watch_points(state, holiday, ipos, today), "holiday": holiday,
        "ipos": [{k: i.get(k) for k in ("name", "status", "segment", "open_date", "close_date", "price_low", "price_high")} for i in ipos],
        "stories": newsroom.top_stories(18, 8, names=tg.names)["stories"],
        "trending": tr["companies"][:6], "topics": tr["topics"][:6],
    }


@router.get("/compare")
@limiter.limit("30/minute")
async def compare(request: Request, symbols: str = Query(..., max_length=200),
                  range: str = Query("1y", pattern="^(6m|1y|2y|5y|10y)$")) -> dict:
    syms = list(dict.fromkeys(_symbol(s.strip()) for s in symbols.split(",") if s.strip()))
    if not 2 <= len(syms) <= 6:
        raise HTTPException(status_code=422, detail="Compare between 2 and 6 symbols")
    closes = await _closes(syms, range)
    empty = [s for s, c in closes.items() if len(c) < 20]
    if empty:
        raise HTTPException(status_code=404, detail=f"No daily history for {', '.join(empty)}")
    out = analytics.compare(closes)
    if "error" in out:
        raise HTTPException(status_code=422, detail=out["error"])
    return {**out, "range": range}


@router.get("/backtest/{symbol}")
@limiter.limit("20/minute")
async def backtest(request: Request, symbol: str,
                   strategy: str = Query("sma", pattern="^(sma|ema|rsi|breakout|macd|buyhold)$"),
                   range: str = Query("5y", pattern="^(1y|2y|5y|10y)$"),
                   fast: int = Query(20, ge=2, le=200), slow: int = Query(50, ge=3, le=400),
                   period: int = Query(14, ge=2, le=50), low: float = Query(30, gt=0, lt=100), high: float = Query(70, gt=0, lt=100),
                   entry: int = Query(55, ge=5, le=250), exit: int = Query(20, ge=2, le=250),
                   cost: float = Query(0.1, ge=0, le=2), capital: float = Query(100000, ge=1000, le=1e10)) -> dict:
    sym = _symbol(symbol)
    candles = await _daily(sym, RANGES[range][0])
    params = {"sma": {"fast": fast, "slow": slow}, "ema": {"fast": fast, "slow": slow},
              "rsi": {"period": period, "low": low, "high": high}, "breakout": {"entry": entry, "exit": exit},
              "macd": {}, "buyhold": {}}[strategy]
    try:
        out = analytics.backtest(candles, strategy, params, cost_pct=cost, capital=capital)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if "error" in out:
        raise HTTPException(status_code=422 if candles else 404, detail=out["error"] if candles else f"No daily history for {sym}")
    return {"symbol": sym, "range": range, **out}


@router.get("/portfolio")
@limiter.limit("20/minute")
async def portfolio(request: Request, holdings: str = Query(..., max_length=1500),
                    range: str = Query("1y", pattern="^(6m|1y|2y)$")) -> dict:
    from app.routers.market import _live
    from app.services.advisor import market_state

    try:
        parsed = analytics.parse_holdings(holdings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    for h in parsed:
        h["symbol"] = _symbol(h["symbol"])
    syms = [h["symbol"] for h in parsed]
    closes_t = asyncio.create_task(_closes(syms + [BENCH[0]], range))
    try:
        quotes = await asyncio.wait_for(_live(syms), 12)
    except Exception:
        quotes = {}
    members = await _bounded(market_state.index_members(), 10, {}) or {}
    closes = await closes_t
    bench = closes.pop(BENCH[0], {})
    sectors = {s: (members.get(s) or {}).get("industry") for s in syms}
    names = {s: (members.get(s) or {}).get("name") for s in syms}
    out = analytics.portfolio(parsed, closes, bench, quotes=quotes, sectors=sectors, bench_label=BENCH[1])
    if "error" in out:
        raise HTTPException(status_code=404, detail=out["error"])
    for row in out["holdings"]:
        row["name"] = names.get(row["symbol"])
    return {"range": range, **out}
