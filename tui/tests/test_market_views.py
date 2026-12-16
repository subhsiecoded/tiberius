import asyncio
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ.setdefault("TIBERIUS_HOME", tempfile.mkdtemp())

from rich.console import Console

from fake_site import BOARD, CODE, STATE, STOCK, FakeSite, quote
from tiberius_terminal import fmt
from tiberius_terminal.client import ApiClient, Target
from tiberius_terminal.plot import line_chart, sparkline, volume_bars
from tiberius_terminal.tickstream import TickStream
from tiberius_terminal.widgets import board, stock

IST = timezone(timedelta(hours=5, minutes=30))


def text_of(renderable, width: int = 120) -> str:
    console = Console(width=width, record=True, color_system=None, force_terminal=False)
    console.print(renderable)
    return console.export_text()


def test_line_chart_shape_and_labels():
    values = [100 + i * 0.5 for i in range(300)]
    lines = line_chart(values, 60, 8, ref=100, xlabels=[(0, "09:15"), (1, "15:30")])
    assert len(lines) == 9
    assert all(line.cell_len == 60 for line in lines[:8])
    assert "09:15" in lines[-1].plain and "15:30" in lines[-1].plain
    assert any("249.50" in line.plain for line in lines)
    assert line_chart([], 40, 6)[0].plain.startswith("No price data")
    assert volume_bars([1, 5, 2], [True, False, True], 30).cell_len == 30
    assert sparkline([1, 2, 3], 10).cell_len == 10


def test_range_bar_and_flash():
    bar = fmt.range_bar(100, 200, 150, 21)
    assert bar.cell_len == 21 and "●" in bar.plain
    assert fmt.range_bar(None, 200, 150, 10).plain == "─" * 10
    flasher = fmt.Flasher()
    flasher.see("x", 10, now=100)
    assert flasher.style("x", "base", now=100.1) == "base"
    flasher.see("x", 11, now=100.2)
    assert "on" in flasher.style("x", "base", now=100.3)
    assert flasher.style("x", "base", now=102) == "base"
    assert fmt.big_money(1.52e13) == "₹15.20 L cr"


def test_board_panels_render_everything():
    indices = text_of(board.render_indices(BOARD, STATE, 120))
    assert "Nifty 50" in indices and "24,912.40" in indices and "India VIX" in indices
    pulse = text_of(board.render_pulse(BOARD, STATE), 60)
    for word in ("Constructive", "PCR", "24,900", "FII", "-1,204 cr", "24700/25200", "Large"):
        assert word in pulse
    sectors = text_of(board.render_sectors(BOARD, STATE, 34), 40)
    assert "IT" in sectors and "Capital Goods" in sectors
    heat = text_of(board.render_heatmap(BOARD, 70), 80)
    assert "Information Technology" in heat and "TCS" in heat
    movers = text_of(board.render_movers(BOARD, STATE), 50)
    assert "Nifty 50 gainers" in movers and "SUZLON" in movers
    world = text_of(board.render_world(BOARD, STATE, 120))
    assert "Nikkei 225" in world and "Bitcoin" in world
    news = text_of(board.render_news(STATE, 80), 90)
    assert "FIIs turn net sellers" in news


def test_symbols_on_the_board_are_clickable():
    style = board.clickable("TCS.NS", "#ffffff")
    assert style.meta == {"symbol": "TCS.NS"}
    assert board.clickable(None).meta == {}


def test_stock_page_sections():
    detail = {**STOCK, "quote": quote("TCS.NS")}
    head = text_of(stock.render_head("TCS.NS", detail, None, 140), 140)
    assert "Tata Consultancy Services Limited" in head and "52W" in head
    q = text_of(stock.render_quote(detail, None), 44)
    for word in ("Prev close", "Order book", "Returns", "+88.0%", "Volatility 1Y"):
        assert word in q
    tech = text_of(stock.render_technicals(detail, None, 90), 90)
    for word in ("uptrend", "RSI 14", "SMA 200", "Pivot", "R3", "MACD"):
        assert word in tech
    company = text_of(stock.render_company(detail, 56), 56)
    for word in ("Valuation", "ROE", "Analysts", "4,420.00", "Peers", "INFY", "News", "About"):
        assert word in company


def test_chart_windows():
    day = datetime(2026, 12, 15, 9, 15, tzinfo=IST)
    candles = [{"ts": (day + timedelta(days=d, minutes=m)).isoformat(), "close": 100 + m} for d in range(3) for m in range(0, 375, 5)]
    one = stock.window(candles, "1D", 1)
    assert len(one) == 75 and one[0]["ts"].startswith("2026-12-17")
    assert len(stock.window(candles, "5D", 5)) == len(candles)
    labels = stock.x_labels(one, "1D")
    assert labels[0][1] == "09:15"


def test_stream_sends_the_site_origin():
    from types import SimpleNamespace
    remote = TickStream(SimpleNamespace(target=Target(mode="remote", site="https://tiberius.vercel.app/")), ["TCS.NS"])
    assert remote.origin == "https://tiberius.vercel.app"
    assert TickStream(ApiClient(Target(mode="local")), ["TCS.NS"]).origin is None


def test_full_app_sign_in_stream_and_stock_page():
    from tiberius_terminal.app import TiberiusApp
    from tiberius_terminal.session import SiteSession

    async def run():
        with FakeSite() as site:
            session = SiteSession(site.url)
            app = TiberiusApp(target=Target(mode="remote", site=session.site), session=session)
            async with app.run_test(size=(160, 42)) as pilot:
                await pilot.pause(0.6)
                await pilot.click("#login-code")
                await pilot.press(*list(CODE.lower()))
                await pilot.press("enter")
                deadline = time.time() + 8
                while app.stream_status != "live" and time.time() < deadline:
                    await pilot.pause(0.2)
                assert app.stream_status == "live"
                assert site.ws_origins and site.ws_origins[-1] == site.url
                await pilot.pause(1.0)
                assert app.query_one("#board-view").board
                await pilot.press("slash", *list("infy"), "enter")
                await pilot.pause(2.5)
                assert app.view == "stock" and app.stock_symbol == "INFY.NS"
                view = app.query_one("#stock-view")
                assert view.detail.get("name")
                assert view.candles
                await pilot.press("4")
                await pilot.pause(1.5)
                assert view.range_label == "6M" and view.candles
                app.open_stock("TCS.NS")
                await pilot.pause(1.0)
                assert app.view == "stock" and app.stock_symbol == "TCS.NS"
            await session.close()

    asyncio.run(run())
