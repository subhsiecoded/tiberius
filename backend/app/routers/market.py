import json

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.config import Settings, get_settings
from app.models.schemas import Candle, Quote
from app.rate_limit import limiter
from app.services import branding, indicators, ipo_feed, live_quotes, market_data, yahoo_client
from app.services.upstox import feed as upstox_feed
from app.services.india_screener import ScreenerUnavailable, screen_india
from app.services.cache import get_staleness
from app.services.memory_store import store
from app.services.candle_history import get_candle_snapshot
from app.services.watch_registry import registry
from app.services.symbols import normalize_symbol

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/quote/{symbol}", response_model=Quote)
@limiter.limit("120/minute")
async def get_quote(
    request: Request,
    symbol: str,
    settings: Settings = Depends(get_settings),
) -> Quote:
    symbol = normalize_symbol(symbol)
    if symbol is None:
        raise HTTPException(status_code=422, detail="Invalid ticker symbol (command labels are not market symbols)")
    registry.touch_rest_interest(symbol)
    quotes = await _live([symbol])
    quote = quotes.get(symbol)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"No quote found for '{symbol}'")
    return Quote(**quote)


async def _live(symbols: list[str]) -> dict[str, dict]:
    out = {s: upstox_feed.latest[s] for s in symbols if upstox_feed.covers(s) and s in upstox_feed.latest}
    rest = [s for s in symbols if s not in out]
    if rest:
        try:
            out.update(await live_quotes.get(rest))
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            if not out:
                raise HTTPException(status_code=503, detail="Market data provider unreachable - try again shortly") from exc
    return out


@router.get("/quotes", response_model=list[Quote])
@limiter.limit("240/minute")
async def get_quotes_batch(
    request: Request,
    symbols: str = Query(..., description="Comma-separated symbols, e.g. AAPL,MSFT,TCS.NS"),
    settings: Settings = Depends(get_settings),
) -> list[Quote]:
    wanted = [s for raw in symbols.split(",") if (s := normalize_symbol(raw))][:50]
    for s in wanted:
        registry.touch_rest_interest(s)

    out = await _live(wanted)
    return [Quote(**out[s]) for s in wanted if s in out]


@router.get("/tape")
@limiter.limit("240/minute")
async def get_market_tape(
    request: Request,
    since: int = Query(0, ge=0, le=100_000_000_000_000, description="Send back the seq from the last reply to get changes only"),
) -> dict:
    from app.services.market_tape import tape

    await tape.ensure()
    if not tape.rows:
        raise HTTPException(status_code=503, detail="Whole-market prices are not available right now - try again shortly")
    return tape.delta(since)


@router.get("/quote/{symbol}/staleness")
async def get_quote_staleness(symbol: str) -> dict:
    return get_staleness(symbol.upper())


@router.get("/candles/{symbol}", response_model=list[Candle])
@limiter.limit("60/minute")
async def get_candles(
    request: Request,
    symbol: str,
    interval: str = Query("5m", pattern="^(1m|5m|15m|1h|1d|1w)$"),
) -> list[Candle]:
    symbol = normalize_symbol(symbol)
    if symbol is None:
        raise HTTPException(status_code=422, detail="Invalid ticker symbol (command labels are not market symbols)")
    try:
        candles = await get_candle_snapshot(symbol, interval)
    except (httpx.HTTPError, httpx.TimeoutException, ValueError) as exc:
        raise HTTPException(
            status_code=503, detail="Market data provider temporarily unavailable; retry later"
        ) from exc
    if not candles:
        raise HTTPException(status_code=404, detail=f"No candle data found for '{symbol}'")
    return [Candle(**row) for row in candles]


@router.get("/movers")
@limiter.limit("30/minute")
async def get_movers(
    request: Request,
    category: str = Query("gainers", pattern="^(gainers|losers|active)$"),
) -> list[dict]:
    cache_key = f"movers:{category}"
    cached = store.get(cache_key)
    if cached:
        return json.loads(cached)

    try:
        movers = await yahoo_client.get_movers(category)
    except (httpx.HTTPError, httpx.TimeoutException) as exc:
        raise HTTPException(
            status_code=503, detail="Market data provider unreachable - try again shortly"
        ) from exc

    settings = get_settings()
    store.set(cache_key, json.dumps(movers), max(settings.quote_cache_ttl_seconds, 15))
    return movers


@router.get("/india/screener")
@limiter.limit("15/minute")
async def get_india_screener(
    request: Request,
    category: str = Query("gainers", pattern="^(gainers|losers|active|turnover|unusual-volume|all)$"),
    series: str = Query("EQ", description="NSE series: EQ by default, ALL to include every series"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    min_change_pct: float | None = Query(None, ge=-100, le=1000),
    max_change_pct: float | None = Query(None, ge=-100, le=1000),
    min_volume: int | None = Query(None, ge=0),
    min_turnover: float | None = Query(None, ge=0, description="Approximate INR turnover: price × reported volume"),
    min_relative_volume: float | None = Query(None, ge=0),
    sort_by: str | None = Query(None, pattern="^(change_pct|volume|turnover|relative_volume|ltp|market_cap|symbol)$"),
    order: str = Query("auto", pattern="^(auto|asc|desc)$"),
    refresh: bool = Query(False, description="Bypass the 60-second snapshot cache"),
) -> dict:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price cannot exceed max_price")
    if min_change_pct is not None and max_change_pct is not None and min_change_pct > max_change_pct:
        raise HTTPException(status_code=422, detail="min_change_pct cannot exceed max_change_pct")

    series_filter = None if series.upper() in ("ALL", "*") else series.upper()
    try:
        return await screen_india(
            category=category,
            series=series_filter,
            limit=limit,
            offset=offset,
            refresh=refresh,
            min_price=min_price,
            max_price=max_price,
            min_change_pct=min_change_pct,
            max_change_pct=max_change_pct,
            min_volume=min_volume,
            min_turnover=min_turnover,
            min_relative_volume=min_relative_volume,
            sort_by=sort_by,
            order=order,
        )
    except (httpx.HTTPError, httpx.TimeoutException, ValueError, ScreenerUnavailable) as exc:
        raise HTTPException(status_code=503, detail=branding.scrub(str(exc)) or "India screener unavailable") from exc


@router.get("/indicators/{symbol}")
@limiter.limit("60/minute")
async def get_indicators(
    request: Request,
    symbol: str,
    interval: str = Query("1d", pattern="^(1m|5m|15m|1h|1d|1w)$"),
) -> dict:
    symbol = normalize_symbol(symbol)
    if symbol is None:
        raise HTTPException(status_code=422, detail="Invalid ticker symbol (command labels are not market symbols)")
    try:
        candles = await get_candle_snapshot(symbol, interval)
    except (httpx.HTTPError, httpx.TimeoutException, ValueError) as exc:
        raise HTTPException(
            status_code=503, detail="Market data provider temporarily unavailable; retry later"
        ) from exc
    if not candles:
        raise HTTPException(status_code=404, detail=f"No candle data found for '{symbol}'")

    closes = [c["close"] for c in candles]
    return {"symbol": symbol, "interval": interval, **indicators.compute_all(closes)}


@router.get("/stock/{symbol}")
@limiter.limit("30/minute")
async def get_stock_detail(request: Request, symbol: str) -> dict:
    from app.services.stock_detail import stock_detail

    symbol = normalize_symbol(symbol)
    if symbol is None:
        raise HTTPException(status_code=422, detail="Invalid ticker symbol (command labels are not market symbols)")
    registry.touch_rest_interest(symbol)
    quote = None
    try:
        quote = (await _live([symbol])).get(symbol)
    except HTTPException:
        quote = None
    detail = await stock_detail(symbol, quote=json.loads(Quote(**quote).model_dump_json()) if quote else None)
    if not quote and not detail.get("stats") and not detail.get("profile"):
        raise HTTPException(status_code=404, detail=f"No data found for '{symbol}'")
    return detail


@router.get("/news/{symbol}")
@limiter.limit("30/minute")
async def get_news(request: Request, symbol: str) -> dict:
    from app.services import newsroom
    sym = normalize_symbol(symbol)
    if sym is None:
        raise HTTPException(status_code=422, detail="Invalid ticker symbol")
    payload = await newsroom.company_news(sym, 15)
    return {"configured": True, "symbol": sym, "items": [
        {"id": i["id"], "headline": i["title"], "url": i["url"], "source": i["publisher"], "published": i["published"],
         "summary": i.get("summary") or "", "tone": i.get("tone")} for i in payload["items"]]}


@router.get("/board")
@limiter.limit("240/minute")
async def get_board(request: Request) -> dict:
    from app.services import market_board

    return await market_board.build_board()


@router.get("/ipos")
@limiter.limit("30/minute")
async def ipos(
    request: Request,
    status: str = Query("all", pattern="^(all|open|upcoming|closed|listed)$"),
    segment: str = Query("all", pattern="^(all|mainboard|sme)$"),
) -> dict:
    try:
        payload = await ipo_feed.calendar()
    except ipo_feed.IpoUnavailable as exc:
        raise HTTPException(status_code=503, detail="IPO data is unavailable right now - try again shortly") from exc
    return {**payload, "ipos": ipo_feed.filter_ipos(payload["ipos"], status, segment)}
