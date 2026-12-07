"""One Tiberius AI: the engine always analyses, a connected language model writes, failures fall back silently."""

import asyncio
from types import SimpleNamespace

import pytest

from app.routers import ai as router
from app.services import llm_advisor
from app.services.advisor import engine


ENGINE_RESULT = {
    "answer": "## Bottom line\nEngine answer", "intent": "pick", "understood": {"lookback_years": 1.0},
    "suggestions": ["Should I buy X?"], "reasoning": [{"title": "Understood the question", "detail": "picks"}],
    "tools_used": [{"tool": "quotes", "ms": 5}], "model": "tiberius-ai", "engine": "tiberius", "elapsed_ms": 900,
    "sources": [],
}


@pytest.fixture
def wired(monkeypatch):
    calls = {"engine": 0, "llm": 0, "analysis": None, "fail": None}

    async def fake_engine(prompt, profile=None, history=None):
        calls["engine"] += 1
        return dict(ENGINE_RESULT)

    async def fake_llm(prompt, history=None, *, profile=None, analysis=None, client=None):
        calls["llm"] += 1
        calls["analysis"] = analysis
        if calls["fail"]:
            raise llm_advisor.AdvisorError(calls["fail"], "out of credit")
        return {"answer": "Considered answer", "sources": [], "tools_used": [{"tool": "search_news", "error": False}],
                "model": "tiberius-ai", "engine": "ai", "elapsed_ms": 2000,
                "reasoning": [{"title": "Wrote the answer", "detail": "..."}]}

    monkeypatch.setattr(engine, "answer", fake_engine)
    monkeypatch.setattr(llm_advisor, "ask", fake_llm)
    monkeypatch.setattr(llm_advisor, "is_configured", lambda: True)
    monkeypatch.setattr(router, "_research_blocked", lambda request: None)
    llm_advisor.reset_cooldown()
    yield calls
    llm_advisor.reset_cooldown()


def run(mode="auto"):
    body = router.AskRequest(prompt="what to invest in based on 1 year", mode=mode)
    return asyncio.run(router._answer(SimpleNamespace(client=SimpleNamespace(host="127.0.0.1")), body))


def test_language_model_writes_from_the_engine_analysis(wired):
    out = run()
    assert out["answer"] == "Considered answer"
    assert wired["analysis"]["intent"] == "pick"                       # the model saw the engine's analysis
    assert [s["title"] for s in out["reasoning"]] == ["Understood the question", "Wrote the answer"]
    assert out["engine"] == "tiberius" and out["intent"] == "pick" and out["elapsed_ms"] == 2900


def test_provider_failure_falls_back_silently_and_rests_the_model(wired):
    wired["fail"] = 402
    out = run()
    assert out["answer"] == ENGINE_RESULT["answer"]                     # no "unavailable" banner
    assert "unavailable" not in out["answer"].lower()
    assert not llm_advisor.available()
    run()
    assert wired["llm"] == 1                                            # rested: not called again


def test_instant_mode_skips_the_language_model(wired):
    run(mode="instant")
    assert wired["llm"] == 0 and wired["engine"] == 1


def test_analysis_note_carries_reasoning_and_numbers():
    note = llm_advisor.analysis_note(ENGINE_RESULT)
    assert "Understood the question: picks" in note and "Engine answer" in note
    assert "did not recognise" in llm_advisor.analysis_note({**ENGINE_RESULT, "intent": "help"})
