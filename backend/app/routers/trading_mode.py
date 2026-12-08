import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

from app.config import Settings, get_settings
from app.deps import CurrentUser, bearer_scheme, get_current_user, issue_live_intent
from app.rate_limit import limiter

router = APIRouter(prefix="/api/trading-mode", tags=["trading-mode"])

MAX_SESSION_AGE_FOR_LIVE_SECONDS = 300


@router.post("/confirm-live")
@limiter.limit("5/minute")
async def confirm_live_trading(
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> dict:
    payload = jwt.decode(
        creds.credentials,
        settings.supabase_jwt_secret,
        algorithms=["HS256"],
        audience="authenticated",
    )
    issued_at = payload.get("iat", 0)
    if time.time() - issued_at > MAX_SESSION_AGE_FOR_LIVE_SECONDS:
        raise HTTPException(
            status_code=403,
            detail="Session too old to confirm live trading - please sign in again, then retry.",
        )

    intent_token = issue_live_intent(user.user_id, settings)
    return {"live_intent_token": intent_token, "expires_in": settings.live_intent_ttl_seconds}
