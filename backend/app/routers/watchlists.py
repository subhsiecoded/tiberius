from fastapi import APIRouter, Depends
from supabase import Client

from app.deps import CurrentUser, get_current_user, get_user_scoped_supabase
from app.models.schemas import WatchlistCreate, WatchlistItemCreate

router = APIRouter(prefix="/api/watchlists", tags=["watchlists"])


@router.get("")
async def list_watchlists(sb: Client = Depends(get_user_scoped_supabase)) -> list[dict]:
    result = sb.table("watchlists").select("*, watchlist_items(instrument_id, sort_order)").execute()
    return result.data


@router.post("")
async def create_watchlist(
    body: WatchlistCreate,
    user: CurrentUser = Depends(get_current_user),
    sb: Client = Depends(get_user_scoped_supabase),
) -> dict:
    result = sb.table("watchlists").insert({"user_id": user.user_id, "name": body.name}).execute()
    return result.data[0]


@router.post("/{watchlist_id}/items")
async def add_item(
    watchlist_id: int,
    body: WatchlistItemCreate,
    sb: Client = Depends(get_user_scoped_supabase),
) -> dict:
    result = sb.table("watchlist_items").insert(
        {"watchlist_id": watchlist_id, "instrument_id": body.instrument_id}
    ).execute()
    return result.data[0]


@router.delete("/{watchlist_id}/items/{instrument_id}")
async def remove_item(
    watchlist_id: int,
    instrument_id: int,
    sb: Client = Depends(get_user_scoped_supabase),
) -> dict:
    sb.table("watchlist_items").delete().eq("watchlist_id", watchlist_id).eq(
        "instrument_id", instrument_id
    ).execute()
    return {"ok": True}
