import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from app.rate_limit import limiter
from app.services import yahoo_client
from app.services.nse_universe import universe as nse_universe

router = APIRouter(prefix="/api/instruments", tags=["instruments"])


@router.get("/search")
@limiter.limit("60/minute")
async def search_instruments(request: Request, q: str = Query(..., min_length=1)) -> list[dict]:
    try:
        return await yahoo_client.search(q)
    except (httpx.HTTPError, httpx.TimeoutException) as exc:
        raise HTTPException(
            status_code=503, detail="Market data provider unreachable - try again shortly"
        ) from exc


@router.get("/india")
@limiter.limit("60/minute")
async def search_india(
    request: Request,
    q: str | None = Query(None, min_length=1, description="Search by symbol or company name"),
    series: str | None = Query("EQ", description="NSE series filter; pass empty to include all series"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict:
    series_filter = series or None
    try:
        await nse_universe.ensure_loaded()
    except (httpx.HTTPError, httpx.TimeoutException, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="NSE's equity list is unreachable right now - try again shortly",
        ) from exc

    if q:
        results = nse_universe.search(q, limit=limit, series=series_filter)
        return {"total": len(results), "offset": 0, "limit": limit, "results": results}

    full = nse_universe.all(series=series_filter)
    page = full[offset : offset + limit]
    return {"total": len(full), "offset": offset, "limit": limit, "results": page}
