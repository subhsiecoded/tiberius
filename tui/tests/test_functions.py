import asyncio
import os
import tempfile
import time

os.environ.setdefault("TIBERIUS_HOME", tempfile.mkdtemp())

import pytest
from rich.console import Console

from fake_site import CODE, RESEARCH, FakeSite
from tiberius_terminal import functions as fn
from tiberius_terminal import storage
from tiberius_terminal.client import Target
from tiberius_terminal.widgets import functions as fw


def text_of(renderable, width: int = 140) -> str:
    console = Console(width=width, record=True, color_system=None, force_terminal=False)
    console.print(renderable)
    return console.export_text()


def test_parse_functions_match_the_website():
    assert fn.parse_function("bt reliance sma 10 30") == ("BT", ["reliance", "sma", "10", "30"])
    assert fn.parse_function("NT")[0] == "TRENDS" and fn.parse_function("add TCS") is None
    assert fn.normalize_symbol("m&m") == "M&M.NS" and fn.normalize_symbol("nifty") == "^NSEI" and fn.normalize_symbol("x y") is None
    assert fn.parse_compare(["tcs", "infy", "5y"]) == (["TCS.NS", "INFY.NS"], "5y")
    assert fn.parse_backtest(["tcs", "rsi", "14", "25", "75", "10y", "cost", "0.2"]) == {
        "symbol": "TCS.NS", "strategy": "rsi", "params": {"period": 14, "low": 25.0, "high": 75.0}, "range": "10y", "cost": 0.2}
    assert fn.parse_backtest(["reliance"])["params"] == {"fast": 20, "slow": 50}
    for bad in (["tcs", "sma", "50", "20"], ["tcs", "wat"], [], ["tcs", "cost", "9"]):
        with pytest.raises(fn.FunctionError):
            fn.parse_backtest(bad)
    with pytest.raises(fn.FunctionError):
        fn.parse_compare(["tcs"])
    assert fn.parse_holding("hdfcbank 20 1650") == {"symbol": "HDFCBANK.NS", "qty": 20.0, "avg": 1650.0}
    assert fn.holdings_param([{"symbol": "A.NS", "qty": 10.0, "avg": 12.5}, {"symbol": "B.NS", "qty": 3.0, "avg": None}]) == "A.NS:10:12.5,B.NS:3"


def test_alerts_fire_once():
    alerts = [fn.parse_alert(["tcs", "above", "3,500"]), fn.parse_alert(["itc", "move", "3%"]), fn.parse_alert(["infy", "below", "1400"])]
    quotes = {"TCS.NS": {"ltp": 3501.0, "change_pct": 0.4}, "ITC.NS": {"ltp": 400.0, "change_pct": -3.1}, "INFY.NS": {"ltp": 1450.0}}
    fired, updated = fn.evaluate_alerts(alerts, quotes, now=100)
    assert [a["symbol"] for a in fired] == ["TCS.NS", "ITC.NS"]
    assert updated[0]["fired_price"] == 3501.0 and updated[2]["fired_at"] is None
    assert fn.evaluate_alerts(updated, quotes)[0] == []
    assert fn.describe_alert(alerts[1], lambda s: s[:-3]) == "ITC moves 3% or more in a day"


def test_storage_keeps_clean_holdings_and_alerts():
    ui = storage.load_ui()
    ui.update(theme="terminal", portfolio=[{"symbol": "TCS.NS", "qty": 5, "avg": 3000}, {"symbol": "TCS.NS", "qty": 1}, {"symbol": "X", "qty": -1}],
              alerts=[{"symbol": "TCS.NS", "kind": "above", "value": 1}, {"symbol": "Y", "kind": "sideways", "value": 1}])
    storage.save_ui(ui)
    back = storage.load_ui()
    assert back["theme"] == "terminal"
    assert back["portfolio"] == [{"symbol": "TCS.NS", "qty": 5.0, "avg": 3000.0}]
    assert [a["kind"] for a in back["alerts"]] == ["above"]
    storage.save_ui({**back, "theme": "classic", "portfolio": [], "alerts": []})


def test_renderers_show_the_backend_numbers():
    top = text_of(fw.render_top(RESEARCH["top"]))
    assert RESEARCH["top"]["stories"][0]["title"][:40] in top and "stories from" in top
    trends = text_of(fw.render_trends(RESEARCH["trends"]), 180)
    first = RESEARCH["trends"]["companies"][0]
    assert first["name"] in trends and "Topics" in trends
    brief = text_of(fw.render_brief(RESEARCH["brief"]))
    assert "FIIs net sold ₹1,834 cr in cash on 18-Dec-2026" in brief and "Acme Ltd" in brief and "₹100-110" in brief
    comp = RESEARCH["compare"]
    out = text_of(fw.render_compare(comp), 160)
    assert f"{comp['rows'][0]['return_pct']:+,.2f}%" in out and "Correlation" in out
    bt = RESEARCH["backtest"]
    out = text_of(fw.render_backtest(bt, 120), 160)
    assert f"{bt['stats']['return_pct']:+,.2f}%" in out and f"{bt['buy_hold']['return_pct']:+,.2f}%" in out
    assert f"₹{bt['stats']['final_value']:,.0f}" in out and "next day's open" in out
    pf = RESEARCH["portfolio"]
    out = text_of(fw.render_portfolio(pf, 120), 160)
    assert f"₹{pf['summary']['value']:,.0f}" in out and f"₹{pf['risk']['var_95']['amount']:,.0f}" in out
    assert "Nifty 50 -10%" in out and "Where the risk comes from" in out
    company = text_of(fw.render_company(RESEARCH["company"]))
    assert "HDFC Bank" in company
    assert "BT RELIANCE sma 20 50 5y" in text_of(fw.render_func(), 180)
    assert "Watching" in text_of(fw.render_alerts([fn.parse_alert(["tcs", "above", "100"])]))


def test_full_app_functions_view():
    from tiberius_terminal.app import TiberiusApp
    from tiberius_terminal.session import SiteSession

    async def run():
        with FakeSite() as site:
            session = SiteSession(site.url)
            app = TiberiusApp(target=Target(mode="remote", site=session.site), session=session)
            async with app.run_test(size=(170, 46)) as pilot:
                await pilot.pause(0.6)
                await pilot.click("#login-code")
                await pilot.press(*list(CODE.lower()))
                await pilot.press("enter")
                await pilot.pause(1.5)
                await pilot.press("f7")
                deadline = time.time() + 6
                while not any(p == "research/news/top" for p, _ in site.research) and time.time() < deadline:
                    await pilot.pause(0.2)
                await pilot.pause(0.5)
                assert app.view == "functions"
                content = text_of(app.query_one("#functions-view").last_body)
                assert RESEARCH["top"]["stories"][0]["title"][:30] in content
                await pilot.press(*list("bt tcs rsi 14 30 70 2y"), "enter")
                await pilot.pause(1.2)
                path, params = site.research[-1]
                assert path == "research/backtest/TCS.NS"
                assert params["strategy"] == "rsi" and params["range"] == "2y" and params["low"] == "30.0"
                app.run_function("PORT ADD TCS 20 150")
                await pilot.pause(1.2)
                assert app.ui["portfolio"] == [{"symbol": "TCS.NS", "qty": 20.0, "avg": 150.0}]
                assert site.research[-1] == ("research/portfolio", {"holdings": "TCS.NS:20:150", "range": "1y"})
                app.run_function("ALRT TCS above 1")
                await pilot.pause(0.3)
                assert app.ui["alerts"][-1]["symbol"] == "TCS.NS"
                await app._check_alerts()
                assert app.ui["alerts"][-1]["fired_at"]
                app.run_function("ALRT CLEAR")
                app.run_function("PORT CLEAR")
                await pilot.pause(0.3)
                assert app.ui["alerts"] == [] and app.ui["portfolio"] == []
                await pilot.press("escape", "slash", *list("theme terminal"), "enter")
                await pilot.pause(0.3)
                assert app.theme == "tiberius-terminal" and storage.load_ui()["theme"] == "terminal"
                app.set_theme_name("classic")
            await session.close()

    asyncio.run(run())
