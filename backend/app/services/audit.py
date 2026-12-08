from supabase import Client


def record(
    sb_service: Client,
    user_id: str,
    action: str,
    detail: dict | None = None,
    request_id: str | None = None,
) -> None:
    try:
        sb_service.table("audit_log").insert(
            {
                "user_id": user_id,
                "action": action,
                "detail": detail or {},
                "request_id": request_id,
            }
        ).execute()
    except Exception:
        pass
