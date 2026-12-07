"""HTTP surface for `ai-suggest` (quant agent) and Tiberius AI: the built-in
advisor, the daily briefing, and Tiberius AI (engine analysis + optional language model)."""

import asyncio
import json
import logging
from typing import AsyncIterator, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rate_limit import limiter
from app.services import ai_runtime, llm_advisor
from app.services.advisor import briefing, engine, progress

router = APIRouter(prefix="/api/ai", tags=["ai"])
logger = logging.getLogger("tiberius.ai")

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@router.get("/suggest")
@limiter.limit("6/minute")  # each call can pull years of history for dozens of symbols
async def ai_suggest(
    request: Request,
    symbols: str | None = Query(None, max_length=1500, description="Comma-separated universe, e.g. RELIANCE.NS,TCS.NS,INFY.NS"),
    universe: str = Query("custom", pattern="^(custom|india)$", description="india = the most-traded NSE equities right now"),
    horizon: int = Query(10, description="Holding horizon in trading days: 5, 10 or 20"),
    top: int = Query(5, ge=1, le=10),
    risk: str = Query("medium", pattern="^(low|medium|high)$"),
    ensemble: bool = Query(True, description="Also run the 5/10/20-day agents and report their consensus"),
) -> dict:
    """Learn from history (walk-forward, delayed rewards), then rank the
    universe and propose a risk-capped allocation - or explicitly decline
    to, when the agent's out-of-sample record shows no edge.
    """
    try:
        return await ai_runtime.run_quant(
            ai_runtime.parse_symbols(symbols), universe=universe, horizon=horizon,
            risk=risk, top=top, ensemble=ensemble,
        )
    except ai_runtime.QuantError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/status")
@limiter.limit("30/minute")
async def ai_status(request: Request) -> dict:
    """What the quant agent has learned, and which advisor engines are available."""
    return {
        **(await ai_runtime.status()),
        "advisor": {"name": "Tiberius AI", "language_model": {**llm_advisor.describe_model(),
                                                              "available": llm_advisor.available()}},
    }


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class InvestorProfile(BaseModel):
    """Saved in the user's own browser/TUI and sent with each question;
    the server never stores it."""
    lump_sum: float | None = Field(None, ge=0, le=1e12)
    monthly: float | None = Field(None, ge=0, le=1e10)
    horizon_years: float | None = Field(None, gt=0, le=60)
    risk: Literal["low", "medium", "high"] | None = None
    goal: str | None = Field(None, max_length=200)


class AskRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=llm_advisor.MAX_PROMPT_CHARS)
    history: list[ChatTurn] = Field(default_factory=list, max_length=24)
    profile: InvestorProfile | None = None
    # One assistant. "instant"/"fast" skip the language-model write-up for the
    # quickest answer; "research"/"deep" are accepted from older clients and
    # behave like "auto".
    mode: Literal["auto", "instant", "research", "fast", "deep"] = "auto"


class BriefingRequest(BaseModel):
    profile: InvestorProfile | None = None


def _research_blocked(request: Request) -> str | None:
    """Reason research mode can't run for this request, or None if it can."""
    if not llm_advisor.is_configured():
        return "research mode isn't set up on this server"
    # Research questions spend API credit. With a server token configured the
    # global middleware already requires it; without one, only this machine may ask.
    if not get_settings().terminal_backend_token:
        host = request.client.host if request.client else ""
        if host not in _LOOPBACK:
            return "research mode is only available to authorised clients"
    return None


def _merge_sources(*groups: list) -> list:
    seen, out = set(), []
    for group in groups:
        for src in group:
            url = src.get("url") if isinstance(src, dict) else None
            if url and url not in seen:
                seen.add(url)
                out.append(src)
    return out[:10]


async def _answer(request: Request, body: AskRequest) -> dict:
    """Plain-language question for Tiberius AI - one assistant, no modes to choose.

    1. Tiberius's own engine always runs first: it understands the question,
       pulls live and historical data, scans the market, runs the trained quant
       model and records each reasoning step.
    2. When a language model is connected (and healthy), it receives that whole
       analysis, reasons through it and writes the final answer - adding news
       and anything the engine doesn't cover.
    3. If the language model is missing, out of credit or failing, the engine's
       own answer is returned and the model is rested for a while, so users
       never see a provider error.

    `mode="instant"` (or legacy "fast") skips step 2 for the quickest reply.
    """
    history = [turn.model_dump() for turn in body.history]
    profile = body.profile.model_dump(exclude_none=True) if body.profile else None
    result = await engine.answer(body.prompt, profile, history)
    if body.mode in ("instant", "fast") or _research_blocked(request) is not None or not llm_advisor.available():
        return result
    progress.notify("llm")
    try:
        written = await llm_advisor.ask(body.prompt, history, profile=profile, analysis=result)
    except llm_advisor.AdvisorError as exc:
        llm_advisor.trip(exc.status_code)
        logger.info(json.dumps({"event": "llm_fallback", "status": exc.status_code, "reason": exc.detail}))
        return result
    return {
        **written,
        "engine": "tiberius",
        "model": result["model"],
        "intent": result.get("intent"),
        "understood": result.get("understood"),
        "suggestions": result.get("suggestions", []),
        "sources": _merge_sources(written.get("sources") or [], result.get("sources") or []),
        "reasoning": (result.get("reasoning") or []) + (written.get("reasoning") or []),
        "tools_used": (result.get("tools_used") or []) + (written.get("tools_used") or []),
        "elapsed_ms": int(result.get("elapsed_ms") or 0) + int(written.get("elapsed_ms") or 0),
    }


@router.post("/ask")
@limiter.limit("20/minute")
async def ai_ask(request: Request, body: AskRequest) -> dict:
    return await _answer(request, body)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_answer(request: Request, body: AskRequest) -> AsyncIterator[str]:
    """Server-sent events: `progress` for each research step as it starts,
    then one `answer` (or `error`). Comment heartbeats keep proxies from
    closing a quiet connection during long research."""
    queue: asyncio.Queue = asyncio.Queue()
    seen: set[str] = set()

    def on_progress(step: str, label: str) -> None:
        if label not in seen:
            seen.add(label)
            queue.put_nowait(("progress", {"step": step, "label": label}))

    async def run() -> None:
        token = progress.set_callback(on_progress)
        try:
            queue.put_nowait(("answer", await _answer(request, body)))
        except HTTPException as exc:
            queue.put_nowait(("error", {"detail": str(exc.detail), "status": exc.status_code}))
        except Exception as exc:  # noqa: BLE001
            logger.error(json.dumps({"event": "stream_failed", "error": type(exc).__name__}))
            queue.put_nowait(("error", {"detail": "Tiberius AI hit an unexpected error - please try again.", "status": 500}))
        finally:
            progress.reset(token)
            queue.put_nowait(None)

    task = asyncio.create_task(run())
    try:
        yield ": connected\n\n"
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=10)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                break
            yield _sse(*item)
    finally:
        if not task.done():
            task.cancel()  # client went away - stop researching


@router.post("/ask/stream")
@limiter.limit("20/minute")
async def ai_ask_stream(request: Request, body: AskRequest) -> StreamingResponse:
    """Same as /ask, streamed as server-sent events with live progress."""
    return StreamingResponse(stream_answer(request, body), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/briefing")
@limiter.limit("20/minute")
async def ai_briefing(request: Request, body: BriefingRequest) -> dict:
    """Today's pre-planned briefing (market part cached for 30 minutes)."""
    profile = body.profile.model_dump(exclude_none=True) if body.profile else None
    return {"answer": await briefing.build_briefing(profile), "engine": "instant", "model": engine.ENGINE_NAME}
