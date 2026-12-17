import asyncio
import os
import tempfile
import time

os.environ.setdefault("TIBERIUS_HOME", tempfile.mkdtemp())

from rich.console import Console

from fake_site import BOARD, CODE, MODEL_STATUS, STATE, STOCK, FakeSite, advisor, quote
from tiberius_terminal import explain, glossary, storage
from tiberius_terminal.client import Target
from tiberius_terminal.lessons import BY_ID, LESSONS
from tiberius_terminal.screens.compare import compare_table, verdict
from tiberius_terminal.widgets import desk, learn


def text_of(renderable, width: int = 120) -> str:
    console = Console(width=width, record=True, color_system=None, force_terminal=False)
    console.print(renderable)
    return console.export_text()


def test_glossary_is_consistent():
    assert len(glossary.TERMS) >= 100
    for term in glossary.TERMS.values():
        assert term.cat in glossary.CATEGORIES
        assert term.short and term.body
        for key in term.related:
            assert key in glossary.TERMS, (term.key, key)
        assert "\u2014" not in term.body + term.short + term.read
    for lesson in LESSONS:
        for key in lesson.terms:
            assert key in glossary.TERMS, (lesson.id, key)
        assert "\u2014" not in " ".join(lesson.paragraphs)


def test_every_screen_label_has_a_definition():
    labels = ["P/E", "PCR", "A/D", "Adv/Dec", "52W H/L", ">200 DMA", "Max pain", "ATM IV", "1σ range", "FII", "VWAP", "Rel volume",
              "Upper circuit", "Mkt cap", "Volatility 1Y", "Beta", "RSI 14", "MACD", "SMA 200", "ATR 14", "BB band", "Pivot", "R2",
              "EV/EBITDA", "PEG", "Div yield", "ROE", "Op margin", "Debt/Equity", "Free cash flow", "Insiders", "Next results", "R:R",
              "Conf", "Entry", "Stop", "Targets", "India VIX"]
    missing = [label for label in labels if glossary.lookup(label) is None]
    assert not missing


def test_questions_resolve_to_terms():
    assert glossary.match_question("what is pe?") == "pe"
    assert glossary.match_question("what does vwap mean") == "vwap"
    assert glossary.match_question("define rsi") == "rsi"
    assert glossary.match_question("which stock should I buy for 5 years") is None
    assert glossary.search("vol")[0].key in ("volatility", "volume")


def test_board_readings_are_plain_english():
    readings = {k: v.plain for k, v in explain.board_readings(BOARD, STATE).items()}
    assert "Nifty 50 +0.42%" in readings["indices"] and "India VIX 13.1" in readings["indices"]
    assert "1,342 up vs 801 down" in readings["pulse"] and "FIIs sold ₹1,204 cr" in readings["pulse"]
    assert readings["sectors"].startswith("ⓘ IT leads")
    assert "31 of 50" in readings["heatmap"]
    assert readings["world"].startswith("ⓘ US markets")


def test_stock_summary_and_guards():
    detail = {**STOCK, "quote": {**quote("TCS.NS"), "ltp": 4210.0, "change_pct": 0.8, "high": 4220.0, "low": 4150.0}}
    rows = {r[0]: r for r in explain.stock_summary(detail, None)}
    assert rows["Trend"][2] == explain.GOOD
    assert "pricier than" in rows["Valuation"][1]
    assert "excellent" in rows["Quality"][1]
    assert "almost debt-free" in rows["Debt"][1]
    assert "near the day's high" in rows["Today"][1]
    assert "Analysts" in rows
    odd = {**STOCK, "quote": {**quote("TCS.NS"), "ltp": 1100.0}}
    odd_rows = {r[0]: r for r in explain.stock_summary(odd, None)}
    assert "below its 52-week low" in odd_rows["1-year range"][1]
    assert "Analysts" not in odd_rows
    assert explain.rsi_reading(75)[0].startswith("RSI 75 is overbought")
    assert explain.pcr_reading(0.5)[1] == explain.BAD


def test_idea_in_plain_english():
    idea = advisor("intraday")["ideas"][0]
    line = explain.idea_plain(idea).plain
    assert "Buy only if the price trades above ₹5,412.50" in line
    assert "lose about" in line and "1.0x the risk" in line


def test_term_and_lesson_render_with_live_examples():
    ctx = {"state": STATE, "board": BOARD, "detail": STOCK, "quote": {**quote("TCS.NS"), "ltp": 4210.0}, "symbol": "TCS.NS"}
    pcr = text_of(learn.render_term(glossary.get("pcr"), ctx))
    assert "Right now" in pcr and "PCR 1.12" in pcr
    pe = text_of(learn.render_term(glossary.get("pe"), ctx))
    assert "TCS: P/E 31.2" in pe and "Related" in pe
    lesson = text_of(learn.render_lesson(BY_ID["l10"], ctx, False, True))
    assert "100 shares" in lesson and "Quick check" in lesson


def test_advisor_head_shows_model_exposure_and_plan():
    data = advisor("longterm")
    head = text_of(desk.render_head(data, "longterm", {"capital": 100000, "risk_pct": 1}, False, model=MODEL_STATUS), 160)
    assert "10d" in head and "edge" in head and "IC 0.031" in head and "hit 56%" in head
    assert "Exposure" in head and "₹2,900 at risk" in head
    assert "Plan" in head and "55%" in head
    detail = text_of(desk.render_detail(data["ideas"][0], data, None, show_method=True), 120)
    assert "How this scan works" in detail and "2,214" in detail


def test_compare_marks_the_best():
    a = {**STOCK, "quote": {"ltp": 4200.0, "change_pct": 1.0}}
    b = {**STOCK, "quote": {"ltp": 1600.0, "change_pct": -0.5},
         "profile": {**STOCK["profile"], "valuation": {"trailing_pe": 22.0}, "profitability": {"roe_pct": 30.0}}}
    table, wins = compare_table(["TCS.NS", "INFY.NS"], {"TCS.NS": a, "INFY.NS": b})
    assert "P/E" in wins["INFY.NS"] and "ROE" in wins["TCS.NS"]
    out = text_of(table, 100)
    assert "★" in out
    assert "cheaper on P/E" in " ".join(t.plain for t in verdict(["TCS.NS", "INFY.NS"], wins))


def test_ui_settings_round_trip():
    storage.save_ui({"explain": False, "lessons_read": ["l1", "l1", "l2"]})
    assert storage.load_ui() == {"explain": False, "lessons_read": ["l1", "l2"]}
    storage.save_ui({"explain": True, "lessons_read": []})


def test_full_app_learn_explain_best_and_compare():
    from tiberius_terminal.app import TiberiusApp
    from tiberius_terminal.screens.compare import CompareScreen
    from tiberius_terminal.screens.term import TermScreen
    from tiberius_terminal.session import SiteSession

    async def run():
        with FakeSite() as site:
            session = SiteSession(site.url)
            app = TiberiusApp(target=Target(mode="remote", site=session.site), session=session)
            async with app.run_test(size=(170, 44)) as pilot:
                await pilot.pause(0.6)
                await pilot.click("#login-code")
                await pilot.press(*list(CODE.lower()))
                await pilot.press("enter")
                deadline = time.time() + 8
                while not app.query_one("#board-view").board and time.time() < deadline:
                    await pilot.pause(0.2)
                board = app.query_one("#board-view")
                assert board.explain and board._readings.get("indices")
                await pilot.press("x")
                assert not app.explain and not board._readings
                await pilot.press("x")
                assert app.explain
                await pilot.press("f2")
                await pilot.pause(2.0)
                desk_view = app.query_one("#desk-view")
                assert desk_view.model and desk_view.data
                await pilot.press("b")
                await pilot.pause(2.0)
                assert desk_view.mode == "best" and len({i["symbol"] for i in desk_view.ideas}) == len(desk_view.ideas)
                await pilot.press("o")
                assert desk_view.sort == "score"
                await pilot.press("f")
                assert desk_view.side == "long" and all(i.get("side") != "short" for i in desk_view.ideas)
                await pilot.press("s")
                await pilot.pause(1.5)
                assert desk_view.mode == "horizon"
                await pilot.press("slash", *list("what is pcr?"), "enter")
                await pilot.pause(0.5)
                assert isinstance(app.screen, TermScreen) and app.screen.key == "pcr"
                await pilot.press("l")
                await pilot.pause(0.5)
                assert app.view == "learn"
                learn_view = app.query_one("#learn-view")
                assert learn_view.current == ("term", "pcr")
                await pilot.press("n")
                await pilot.press("space")
                await pilot.pause(0.3)
                assert learn_view.current == ("lesson", "l1") and "l1" in learn_view.read
                await pilot.press("slash", *list("compare tcs infy"), "enter")
                await pilot.pause(2.0)
                assert isinstance(app.screen, CompareScreen) and len(app.screen.details) == 2
                await pilot.press("escape")
                await pilot.pause(0.2)
                await pilot.press("escape")
                await pilot.press("right_square_bracket")
                assert app.view == "board"
            await session.close()

    asyncio.run(run())
