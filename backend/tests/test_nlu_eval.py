"""Tiberius AI must understand plain-language questions the way a person means them."""

import pytest

from advisor_eval_cases import CASES
from app.services.advisor import nlu


def _matches(got, want) -> bool:
    if isinstance(want, bool):
        return got is want
    if isinstance(want, (int, float)):
        return got is not None and abs(float(got) - want) < 1e-6
    if isinstance(want, list):
        return list(got or [])[: len(want)] == want
    return got == want


@pytest.mark.parametrize("text,intent,slots", CASES, ids=[c[0][:48] for c in CASES])
def test_understands(text, intent, slots):
    q = nlu.parse(text)
    assert q.intent == intent, f"{text!r}: got {q.intent} ({q.signals})"
    for key, want in slots.items():
        assert _matches(getattr(q, key), want), f"{text!r}: {key}={getattr(q, key)!r}, want {want!r}"


def test_lookback_is_not_a_holding_period():
    q = nlu.parse("tell me what to invest in based on 1 year of the stocks in indian stock market?")
    assert (q.intent, q.lookback_years, q.horizon_years, q.scope) == ("pick", 1.0, None, "market")


def test_typos_are_reported_for_the_reasoning_trace():
    q = nlu.parse("relaince stock outlook")
    assert q.symbols == ["RELIANCE.NS"] and any("Reliance" in c for c in q.corrected)
