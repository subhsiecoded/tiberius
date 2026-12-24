import asyncio
import functools
import json
import os
from datetime import datetime
from types import SimpleNamespace

import pytest
from textual.app import App

from tiberius_terminal import fmt, fonts
from tiberius_terminal.tape import Tape
from tiberius_terminal.widgets.price_chart import PriceChart, candle_chart, with_tick
from tiberius_terminal.widgets.stock import x_labels


def sync(test):
    @functools.wraps(test)
    def run():
        asyncio.run(test())
    del run.__wrapped__
    return run


def ist(text: str) -> float:
    return datetime.fromisoformat(f"{text}+05:30").timestamp()


def bars(n: int, step: int = 300) -> list[dict]:
    start = ist("2026-12-24T09:15:00")
    return [{"ts": start + i * step, "open": 100 + i, "high": 102 + i, "low": 99 + i, "close": 101 + i, "volume": 10 * i} for i in range(n)]


class Host(App):
    CSS = "PriceChart { height: 100%; }"

    def compose(self):
        yield PriceChart(x_labels, id="c")

    def on_mount(self):
        self.query_one(PriceChart).set_rows(bars(200), key="X:5m", interval="5m", label="1D")


@sync
async def test_pointing_reads_the_bar_under_the_mouse():
    app = Host()
    async with app.run_test(size=(111, 30)) as pilot:
        chart = app.query_one(PriceChart)
        assert chart.plot_width == 100
        await pilot.hover("#c", offset=(50, 8))
        await pilot.pause()
        assert chart.index == 101 and "O 201.00" in chart.render().plain and "24 Dec 17:40" in chart.render().plain
        await pilot.hover("#c", offset=(105, 8))
        await pilot.pause()
        assert chart.index is None


@sync
async def test_wheel_zooms_at_the_pointer_and_drag_moves():
    app = Host()
    async with app.run_test(size=(111, 30)) as pilot:
        chart = app.query_one(PriceChart)
        before = chart.index_at(50)
        for _ in range(4):
            chart._zoom(0.8, 50)
        assert chart.count < 100 and abs(chart.index_at(50) - before) <= 1
        start = chart.start
        await pilot.mouse_down("#c", offset=(20, 8))
        assert chart._drag == (20, start) and chart.has_focus
        chart.on_mouse_move(SimpleNamespace(x=70, y=8, button=1))
        assert chart.start == max(0, start - round(50 * chart.count / 100))
        await pilot.mouse_up("#c", offset=(70, 8))
        assert chart._drag is None
        await pilot.press("k")
        assert chart.mode == "candles" and len(chart.render().plain.splitlines()) >= 25
        await pilot.press("0")
        assert (chart.start, chart.count) == (0, 200)
        for _ in range(60):
            chart._zoom(0.5, 0)
        assert chart.count == 12


@sync
async def test_keys_walk_the_crosshair_and_scroll_the_window():
    app = Host()
    async with app.run_test(size=(111, 30)) as pilot:
        chart = app.query_one(PriceChart)
        chart.focus()
        await pilot.press("left", "left")
        assert chart.index == 198
        await pilot.press("plus", "plus")
        for _ in range(130):
            chart.action_cursor(-1)
        assert chart.index == 68 and chart.start <= 68
        await pilot.press("escape")
        assert chart.index is None


@sync
async def test_refreshing_keeps_the_zoom_and_follows_the_newest_bar():
    app = Host()
    async with app.run_test(size=(111, 30)):
        chart = app.query_one(PriceChart)
        chart._zoom(0.25, None)
        count = chart.count
        assert chart.start + count == 200
        chart.set_rows(bars(203), key="X:5m", interval="5m", label="1D")
        assert chart.count == count and chart.start + count == 203
        chart.set_rows(bars(40), key="Y:5m", interval="5m", label="1D")
        assert (chart.start, chart.count) == (0, 40)


def test_ticks_build_the_live_bar():
    rows = bars(3)
    rows = with_tick(rows, {"ltp": 120.0, "ts": ist("2026-12-24T09:26:00")}, "5m")
    assert len(rows) == 3 and rows[-1]["high"] == 120.0 and rows[-1]["close"] == 120.0
    for ltp, at in ((90.0, "09:31:00"), (95.0, "09:32:00"), (88.0, "09:33:00")):
        rows = with_tick(rows, {"ltp": ltp, "ts": ist(f"2026-12-24T{at}")}, "5m")
    assert len(rows) == 4 and [rows[-1][k] for k in ("open", "high", "low", "close")] == [90.0, 95.0, 88.0, 88.0]
    assert rows[-1]["ts"] == ist("2026-12-24T09:30:00")
    daily = [{"ts": ist("2026-12-23T09:15:00"), "open": 1, "high": 2, "low": 1, "close": 2, "volume": 5}]
    out = with_tick(daily, {"ltp": 3.0, "open": 2.5, "high": 3.5, "low": 2.4, "volume": 9, "ts": "2026-12-24T09:59:00+05:30"}, "1d")
    assert len(out) == 2 and out[-1]["low"] == 2.4 and out[-1]["volume"] == 9
    assert with_tick(daily, {"ltp": 3.0, "ts": ist("2026-12-22T10:00:00")}, "1d") == daily


def test_candles_draw_bodies_and_wicks():
    lines = candle_chart([{"open": 10, "high": 20, "low": 5, "close": 15}, {"open": 15, "high": 16, "low": 6, "close": 8}], 31, 12)
    plain = "\n".join(line.plain for line in lines)
    assert "│" in plain and ("█" in plain or "▀" in plain) and len(lines) == 13


def test_session_follows_the_new_timetable_and_holidays():
    at = lambda text: datetime.fromisoformat(f"{text}+05:30")
    assert fmt.market_phase(at("2026-12-24T15:35:00")) == "closing-auction" and fmt.market_session(at("2026-12-24T15:35:00")) == "open"
    assert fmt.market_phase(at("2026-12-24T15:55:00")) == "post-close"
    fmt.remember_status({"date": "2026-12-25", "day_closed": "Christmas"})
    assert fmt.market_session(at("2026-12-25T11:00:00")) == "closed"
    fmt.remember_status({"date": "2026-12-25"})
    assert fmt.market_session(at("2026-12-25T11:00:00")) == "open"


def test_tape_search_and_movers():
    tape = Tape()
    tape.apply({"seq": 5, "rows": [["TCS.NS", 4000.0, -1.0, 900_000, 10], ["INFY.NS", 1500.0, 2.0, 900_000, 10], ["X.BO", 5.0, 9.0, 10, 10]],
                "names": {"TCS.NS": ["Tata Consultancy", "NSE", "EQ"]}, "source": "exchange"})
    assert [r[0] for r in tape.find([])[0]] == ["TCS.NS", "INFY.NS", "X.BO"]
    assert [r[0] for r in tape.find(["gainers"])[0]] == ["X.BO", "INFY.NS"] and [r[0] for r in tape.find(["tata"])[0]] == ["TCS.NS"]
    assert tape.apply({"seq": 6, "rows": [["TCS.NS", 3990.0, -1.2, 900_100, 4], ["BAD"], None]}) == 0 and tape.since == 6


@pytest.mark.skipif(os.name == "nt", reason="uses the user font folder")
def test_font_installs_and_removes_cleanly(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(fonts.sys, "platform", "linux")
    monkeypatch.setattr(fonts.shutil, "which", lambda name: None)
    assert "tiberius Mono" in "\n".join(fonts.install())
    placed = sorted(p.name for p in (tmp_path / "fonts").iterdir())
    assert placed == ["tiberiusMono-Bold.ttf", "tiberiusMono-Regular.ttf"]
    fonts.remove()
    assert not list((tmp_path / "fonts").iterdir())
    profile = json.loads(json.dumps(fonts.fragment()))["profiles"][0]
    assert profile["font"]["face"] == "tiberius Mono" and "-m tiberius_terminal" in profile["commandline"]
