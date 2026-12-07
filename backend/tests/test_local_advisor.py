import asyncio
import math
import random

import pytest

from app.services import ai_runtime
from app.services.advisor import briefing, engine, nlu, planner
from app.services.advisor.universes import SECTORS
from app.services.memory_store import store


# ── understanding ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, intent, extra", [
    ("which IT stock should i invest in the longer run according to today's gainer?", "pick",
     {"sectors": ["it"], "today": True, "long_term": True}),
    ("what to buy", "pick", {}),
    ("I have ₹2 lakh to invest for 3 years with moderate risk", "plan",
     {"amount": 200000.0, "horizon_years": 3.0, "risk": "medium"}),
    ("I'm 28, can do 25k per month SIP for 10 years, aggressive", "plan",
     {"monthly": 25000.0, "horizon_years": 10.0, "risk": "high"}),
    ("Compare TCS, Infosys and HCL Tech", "compare", {"symbols": ["TCS.NS", "INFY.NS", "HCLTECH.NS"]}),
    ("should I buy HDFC Bank?", "analyze", {"symbols": ["HDFCBANK.NS"], "sectors": []}),
    ("top losers today", "movers", {"direction": "losers"}),
    ("what is SIP", "learn", {"term": "sip"}),
    ("how is the market today", "briefing", {}),
    ("invest 1.5 cr for retirement, low risk", "plan", {"amount": 15_000_000.0, "risk": "low"}),
    ("AAPL vs MSFT", "compare", {"symbols": ["AAPL", "MSFT"]}),
    ("tell me a joke", "help", {}),
])
def test_parse(text, intent, extra):
    q = nlu.parse(text)
    assert q.intent == intent
    for key, value in extra.items():
        assert getattr(q, key) == value, key


def test_numbers_that_are_not_money_are_ignored():
    q = nlu.parse("I'm 30 and want to invest for 5 years, expecting 12% returns")
    assert q.amount is None and q.monthly is None and q.horizon_years == 5.0


def test_profile_fills_gaps_but_question_wins():
    q = nlu.merge_profile(nlu.parse("build me a plan, aggressive"),
                          {"risk": "low", "horizon_years": 8, "lump_sum": 500000, "monthly": 10000})
    assert q.risk == "high" and q.horizon_years == 8 and q.amount == 500000 and q.monthly == 10000


# ── planning ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("risk, horizon", [("low", 0.5), ("medium", 3), ("high", 12), (None, None)])
def test_plan_weights_sum_to_one_and_respect_caps(risk, horizon):
    picks = [{"symbol": "TCS.NS", "suggested_weight_pct": 60}, {"symbol": "INFY.NS", "suggested_weight_pct": 40}]
    plan = planner.build_plan(risk, horizon, 200000, 10000, "it", picks, model_proven=True)
    assert sum(line.weight for line in plan.lines) == pytest.approx(1.0)
    cap = planner.STOCK_CAP[plan.risk]
    for line in plan.lines:
        if line.role.startswith("satellite · model"):
            assert line.weight <= cap + 1e-9
    md = planner.plan_markdown(plan)
    assert "₹" in md and "rebalance" in md.lower()


def test_short_horizon_is_mostly_debt_and_unproven_model_gets_no_stocks():
    plan = planner.build_plan("high", 0.5, 100000, None, "it",
                              [{"symbol": "TCS.NS", "suggested_weight_pct": 100}], model_proven=False)
    assert plan.equity <= 0.10 and plan.debt >= 0.9
    assert not any(line.symbol == "TCS.NS" for line in plan.lines)


# ── full answers with mocked market data ──────────────────────────────────

def _candles(seed: int, n: int = 900, drift: float = 0.0004):
    rnd = random.Random(seed)
    price, out = 100.0, []
    for i in range(n):
        price *= math.exp(drift + rnd.gauss(0, 0.015))
        out.append({"ts": 1_600_000_000 + i * 86400, "close": price, "volume": 1e6})
    return out


@pytest.fixture
def market(monkeypatch):
    store.delete(briefing.CACHE_KEY)

    async def quotes(symbols):
        return {s: {"symbol": s, "ltp": 100 + i, "change_pct": (i % 7) - 3.0} for i, s in enumerate(symbols)}

    async def candles(symbol, interval, fresh_ttl=None, history_range=None):
        return _candles(abs(hash(symbol)) % 1000, drift=0.0002 + (abs(hash(symbol)) % 7) * 0.0001)

    async def quant(symbols, universe="custom", horizon=10, risk="medium", top=5, ensemble=True):
        ranking = [{"symbol": s, "score": 0.5 - i * 0.1, "expected_return_pct": 2 - i * 0.5, "suggested_weight_pct": 20,
                    "reasons": ["3-month uptrend → supports"], "signal": "favourable"} for i, s in enumerate(symbols)]
        return {"track_record": {"verdict": "edge", "mean_rank_ic": 0.08, "ic_t_stat": 3.1},
                "horizon_verdicts": {"5": "edge", "10": "edge", "20": "weak_edge"},
                "ranking": ranking, "picks": ranking[:3],
                "consensus": [{"symbol": s, "conviction": "high" if i < 2 else "none"} for i, s in enumerate(symbols)]}

    async def market_rows(series="EQ", max_age=1800):
        rnd = random.Random(7)
        rows = []
        for i in range(120):
            price = 50 + rnd.random() * 2000
            rows.append({"symbol": f"STK{i:03d}.NS", "name": f"STOCK {i} LTD", "ltp": price,
                         "market_cap": 1e12 / (i + 1), "average_volume": 2e6 if i % 9 else 1e3,
                         "fifty_two_week_change_pct": rnd.uniform(-40, 120) if i != 5 else 900.0,
                         "two_hundred_day_average": price * rnd.uniform(0.8, 1.1), "fifty_day_average": price * 0.97,
                         "fifty_two_week_high": price * 1.1, "fifty_two_week_low": price * 0.6})
        return {"rows": rows, "scanned_at": 1_700_000_000, "universe_total": 120}

    monkeypatch.setattr(engine.market_data, "get_quotes", quotes)
    monkeypatch.setattr(engine, "get_candle_snapshot", candles)
    monkeypatch.setattr(engine, "market_rows", market_rows)
    monkeypatch.setattr(engine.market_scan, "load_trained_snapshot", lambda: None)
    monkeypatch.setattr(ai_runtime, "run_quant", quant)


def ask(text, profile=None, history=None):
    return asyncio.run(engine.answer(text, profile, history))


def test_it_long_run_question_answers_with_todays_gainers_and_scorecard(market):
    out = ask("which IT stock should i invest in the longer run according to today's gainer?")
    text = out["answer"]
    assert out["engine"] == "tiberius" and out["intent"] == "pick"
    assert "Today's gainers in IT services" in text and "Scorecard" in text and "Recommendation" in text
    assert [step["title"] for step in out["reasoning"]][:2] == ["Understood the question", "Picked the universe"]
    assert "SEBI-registered" in text
    names = [s.replace(".NS", "") for s in SECTORS["it"]["symbols"]]
    assert any(n in text for n in names)


def test_plan_answer_sizes_in_rupees(market):
    out = ask("I have 2 lakh for 5 years, moderate risk, how should I invest?")
    assert out["intent"] == "plan"
    assert "₹2.00 L" in out["answer"] and "Nifty 50" in out["answer"]


def test_analyze_compare_movers_learn_and_help(market):
    assert "stance" in ask("should I buy Infosys?")["answer"]
    assert "Side by side" in ask("TCS vs Infosys")["answer"]
    assert "Top losers" in ask("top IT losers today")["answer"]
    assert "Systematic Investment Plan" in ask("what is SIP?")["answer"]
    assert "Tiberius AI" in ask("tell me a joke")["answer"]
    assert ask("thanks")["answer"].startswith("You're welcome")


def test_follow_up_inherits_previous_subject(market):
    history = [{"role": "user", "content": "best bank stocks for long term"}, {"role": "assistant", "content": "..."}]
    out = ask("and with 50k?", history=history)
    assert out["understood"].get("sectors") == ["bank"]


def test_briefing_uses_profile_and_is_cached(market):
    first = ask("how is the market today", profile={"lump_sum": 300000, "horizon_years": 6, "risk": "medium"})
    assert "daily briefing" in first["answer"] and "Sector heatmap" in first["answer"] and "₹3.00 L" in first["answer"]
    assert store.get(briefing.CACHE_KEY) is not None


def test_one_failing_source_does_not_break_the_answer(market, monkeypatch):
    async def broken(*args, **kwargs):
        raise RuntimeError("provider down")
    monkeypatch.setattr(ai_runtime, "run_quant", broken)
    out = ask("best pharma stocks for 10 years")
    assert "Scorecard" in out["answer"]
    assert any(t.get("error") for t in out["tools_used"])


@pytest.mark.parametrize("text, expect", [
    ("SIP of 10k per month for 20 years at 12%", "₹99.91 L"),
    ("how much should I invest monthly to reach 1 crore in 15 years", "₹19,819"),
    ("5 lakh for 10 years at 10%, how much will it become?", "₹12.97 L"),
    ("CAGR from 1 lakh to 3 lakh in 7 years", "16.99%"),
])
def test_calculators(text, expect):
    out = ask(text)
    assert out["intent"] == "calc" and expect in out["answer"]


@pytest.mark.parametrize("text, topic", [
    ("what is the stock market?", "stock market"),
    ("how do I start investing?", "start investing"),
    ("is crypto a good idea?", "crypto"),
    ("what are futures and options", "fno"),
    ("why does a weak rupee help IT stocks?", "rupee"),
])
def test_knowledge_questions(text, topic):
    out = ask(text)
    assert out["intent"] == "learn" and out["understood"]["term"] == topic


# ── whole-market scan ─────────────────────────────────────────────────────

def test_market_wide_pick_from_the_screenshot_question(market):
    out = ask("tell me what to invest in based on 1 year of the stocks in indian stock market?")
    text = out["answer"]
    assert out["intent"] == "pick"
    assert "Judged on the last **1 year** across **the whole NSE market**" in text
    assert "## The picks" in text and "Return (1 year)" in text
    assert "momentum" in text  # explains what 1-year performance can and can't tell you
    titles = [step["title"] for step in out["reasoning"]]
    for needed in ("Understood the question", "Filtered for quality", "Shortlisted the strongest", "Weighed the evidence",
                   "Asked the trained quant model", "Built a diversified list", "Reached a conclusion"):
        assert needed in titles, needed
    filtered = next(s["detail"] for s in out["reasoning"] if s["title"] == "Filtered for quality")
    assert "300%" in filtered            # the +900% special situation was dropped
    assert "STK005" not in text
    assert text.count("**Stock ") >= 5   # five picks by default, readable names


def test_market_pick_respects_count_risk_and_budget(market):
    out = ask("top 3 low risk stocks based on last 6 months, I have 5 lakh")
    text = out["answer"]
    assert "Judged on the last **6 months**" in text
    table = text.split("## The picks")[1].split("\n\n")[0]
    assert sum(1 for line in table.splitlines() if line.startswith("| ") and line[2].isdigit()) == 3
    assert "₹5 lakh" in text and "satellite of your plan" in text
    plan_rows = [line for line in text.split("## Your plan")[1].splitlines() if "researched pick" in line]
    assert len(plan_rows) == 3                         # the same three picks, sized inside the plan
    assert "## What could go wrong" in text and "## Why each one" in text
    weights = next(s["detail"] for s in out["reasoning"] if s["title"] == "Weighed the evidence")
    assert "For low risk" in weights


def test_market_pick_falls_back_when_the_scan_fails(market, monkeypatch):
    async def down(series="EQ", max_age=1800):
        raise RuntimeError("quotes unavailable")
    monkeypatch.setattr(engine, "market_rows", down)
    out = ask("what should i buy")
    assert out["intent"] == "pick" and "## The picks" in out["answer"]
    assert any(step["title"] == "Fell back to a broad list" for step in out["reasoning"])


def test_correlated_stocks_are_not_both_picked():
    from app.services.advisor import market_scan
    from app.services.advisor.reasoning import Reasoning
    base = _candles(1)
    twin = [{**c, "close": c["close"] * 1.01} for c in base]
    other = _candles(99)
    closes = {"A": [c["close"] for c in base], "B": [c["close"] for c in twin], "C": [c["close"] for c in other]}
    ranked = [{"symbol": s, "name": s, "score": sc} for s, sc in (("A", 0.9), ("B", 0.8), ("C", 0.7))]
    rs = Reasoning()
    picks = market_scan.diversify(ranked, closes, 2, rs)
    assert [p["symbol"] for p in picks] == ["A", "C"]
    assert "skipped B" in rs.steps[-1]["detail"]


def test_market_pick_prefers_the_trained_snapshot(market, monkeypatch):
    rnd = random.Random(3)
    rows = [{"symbol": f"TRN{i:03d}.NS", "name": f"Trained {i}", "ltp": 500.0, "avg_turnover": 5e8 / (i + 1),
             "returns": {"1m": rnd.uniform(-5, 9), "3m": rnd.uniform(-10, 20), "6m": rnd.uniform(-20, 40),
                         "1y": rnd.uniform(-30, 80)},
             "two_hundred_day_average": 480.0, "fifty_day_average": 495.0,
             "fifty_two_week_high": 560.0, "fifty_two_week_low": 380.0} for i in range(80)]
    monkeypatch.setattr(engine.market_scan, "load_trained_snapshot",
                        lambda: {"rows": rows, "as_of": "2026-12-04", "generated_at": 0})
    out = ask("best stocks over the past 6 months")
    filtered = next(s["detail"] for s in out["reasoning"] if s["title"] == "Filtered for quality")
    assert "nightly trained snapshot (2026-12-04)" in filtered and "by trading value" in filtered
    assert "TRN" in out["answer"] and "Judged on the last **6 months**" in out["answer"]


def test_answers_change_with_the_data_and_report_it(market, monkeypatch):
    from app.services.advisor import insight
    import time as _time
    store.delete(insight.history_key(nlu.parse("what should i buy")))
    first = ask("what should i buy")["answer"]
    assert "Compared with the last scan" not in first
    real_time = _time.time
    monkeypatch.setattr(insight.time, "time", lambda: real_time() + 3 * 86400)   # three days later...
    async def other_candles(symbol, interval, fresh_ttl=None, history_range=None):
        return _candles(abs(hash(symbol + "later")) % 1000, drift=0.0002 + (abs(hash(symbol + "x")) % 7) * 0.0001)
    monkeypatch.setattr(engine, "get_candle_snapshot", other_candles)            # ...and the prices moved
    second = ask("what should i buy")["answer"]
    assert "Compared with the last scan (3 days ago)" in second
    assert second.split("## Why each one")[0] != first.split("## Why each one")[0]


def test_market_backdrop_changes_the_advice():
    from app.services.advisor import insight
    def rows(above):
        return [{"symbol": f"R{i}", "ltp": 100.0, "average_volume": 1e6, "two_hundred_day_average": 90.0 if i < above else 110.0,
                 "fifty_two_week_high": 101.0 if i < above else 150.0, "fifty_two_week_change_pct": 20.0} for i in range(100)]
    hot, weak = insight.market_regime(rows(80)), insight.market_regime(rows(20))
    assert hot["tone"] == "hot" and weak["tone"] == "weak"
    assert insight.regime_advice(hot) != insight.regime_advice(weak)
    assert hot["entry_weeks"] != weak["entry_weeks"]


def test_each_pick_is_described_by_what_sets_it_apart(market):
    text = ask("which IT stock looks best for the long run?")["answer"]
    recs = text.split("## Recommendation")[1].split("**Together")[0]
    assert "of the group" in recs or "strongest recent performer" in recs
    lines = [line for line in recs.splitlines() if line.startswith("- **")]
    assert len(set(line.split("): ", 1)[1] for line in lines)) == len(lines)   # no two picks explained identically
    assert "## What could go wrong" in text and "70% of your equity money" in text


def test_sell_and_why_questions_get_answers_shaped_to_them(market):
    sell = ask("should I sell my infosys shares")
    assert "**If you own it:**" in sell["answer"] and "## The case against" in sell["answer"]
    why = ask("why is tcs falling")
    assert "Prices show *that* it moved, not *why*" in why["answer"]
    assert any(s["title"] == "Separated company from sector" for s in why["reasoning"])
    titles = [s["title"] for s in sell["reasoning"]]
    assert {"Decided the stance", "Judged my confidence", "Argued against myself"} <= set(titles)


def test_comparison_says_when_the_runner_up_is_the_better_choice(market):
    out = ask("tcs vs infosys vs wipro")
    assert "## Side by side" in out["answer"] and "Type" in out["answer"]
    assert any(s["title"] == "Looked for the trade-off" for s in out["reasoning"])


def test_valuation_notes_name_whose_median_they_use():
    from app.services.advisor import insight
    assert "the shortlist median of 40" in insight.valuation_note(100, 5, 40, basis="shortlist")
    picks = [{"name": "Pricey Ltd", "pe": 120, "rsi": 50, "ret": 10}]
    risk = " ".join(insight.counter_case(picks, None, 1, None, 50, basis="shortlist"))
    assert "shortlist median P/E (50)" in risk and "market" not in risk
