from fastapi import APIRouter, Depends, Header, HTTPException, Request
from supabase import Client

from app.config import Settings, get_settings
from app.deps import (
    CurrentUser,
    get_current_user,
    get_service_supabase,
    get_user_scoped_supabase,
    verify_live_intent,
)
from app.models.schemas import OrderCreate, OrderOut
from app.rate_limit import limiter
from app.services import audit

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("", response_model=OrderOut)
@limiter.limit("20/minute")
async def place_order(
    request: Request,
    body: OrderCreate,
    user: CurrentUser = Depends(get_current_user),
    sb: Client = Depends(get_user_scoped_supabase),
    sb_service: Client = Depends(get_service_supabase),
    settings: Settings = Depends(get_settings),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    live_intent_token: str | None = Header(default=None, alias="X-Live-Intent-Token"),
) -> OrderOut:
    if not body.is_paper:
        if not live_intent_token:
            raise HTTPException(
                status_code=403,
                detail="Live orders require a live-trading intent token - call POST /api/trading-mode/confirm-live first.",
            )
        verify_live_intent(live_intent_token, user.user_id, settings)
        raise HTTPException(
            status_code=501,
            detail="No broker is wired up in this build - everything is paper-trading only. This confirmation gate exists for when one is added.",
        )

    if idempotency_key:
        existing = (
            sb.table("orders")
            .select("*")
            .eq("idempotency_key", idempotency_key)
            .execute()
        )
        if existing.data:
            return OrderOut(**existing.data[0])

    row = {
        "user_id": user.user_id,
        "instrument_id": body.instrument_id,
        "side": body.side,
        "qty": body.qty,
        "price": body.price,
        "order_type": body.order_type,
        "status": "FILLED",
        "is_paper": True,
        "idempotency_key": idempotency_key,
    }
    try:
        result = sb.table("orders").insert(row).execute()
    except Exception as exc:
        if idempotency_key:
            existing = (
                sb.table("orders").select("*").eq("idempotency_key", idempotency_key).execute()
            )
            if existing.data:
                return OrderOut(**existing.data[0])
        raise HTTPException(status_code=500, detail="Order could not be placed") from exc

    order = result.data[0]
    audit.record(
        sb_service,
        user.user_id,
        "order.place",
        detail={"order_id": order["id"], "side": body.side, "qty": body.qty, "is_paper": True},
        request_id=getattr(request.state, "request_id", None),
    )
    return OrderOut(**order)


@router.get("", response_model=list[OrderOut])
async def list_orders(
    sb: Client = Depends(get_user_scoped_supabase),
) -> list[OrderOut]:
    result = sb.table("orders").select("*").order("ts", desc=True).execute()
    return [OrderOut(**row) for row in result.data]


@router.delete("/{order_id}")
async def cancel_order(
    order_id: int,
    sb: Client = Depends(get_user_scoped_supabase),
) -> dict:
    sb.table("orders").update({"status": "CANCELLED"}).eq("id", order_id).execute()
    return {"ok": True}
