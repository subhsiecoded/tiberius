import asyncio
import json

from app.routers import ai as router
from app.services.advisor import engine, progress


class _Req:
    client = type("C", (), {"host": "127.0.0.1"})()


def test_stream_emits_progress_then_answer(monkeypatch):
    async def fake_answer(prompt, profile=None, history=None):
        progress.notify("quotes")
        progress.notify("quotes")  # duplicates are collapsed
        progress.notify("quant_model")
        return {"answer": "ok", "engine": "instant", "intent": "pick"}

    monkeypatch.setattr(engine, "answer", fake_answer)

    async def collect():
        return [c async for c in router.stream_answer(_Req(), router.AskRequest(prompt="best IT stock?", mode="instant"))]

    chunks = asyncio.run(collect())
    events = [c for c in chunks if c.startswith("event:")]
    labels = [json.loads(c.split("data: ", 1)[1])["label"] for c in events if c.startswith("event: progress")]
    assert labels == ["Pulling live quotes", "Running the market-trained quant model"]
    assert events[-1].startswith("event: answer") and json.loads(events[-1].split("data: ", 1)[1])["answer"] == "ok"
