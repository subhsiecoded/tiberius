from datetime import datetime

import pytest

from app.services import live_quotes, market_board, session_clock as clock


@pytest.fixture(autouse=True)
def holidays(monkeypatch):
    monkeypatch.setattr(clock, "_holidays", {})


def at(day, hour, minute):
    return datetime(2026, 12, day, hour, minute, tzinfo=clock.IST)


@pytest.mark.parametrize("hour,minute,expected", [
    (8, 59, "closed"), (9, 0, "pre-open"), (9, 14, "pre-open"), (9, 15, "open"), (15, 29, "open"), (15, 30, "closing-auction"),
    (15, 44, "closing-auction"), (15, 45, "closed"), (15, 50, "post-close"), (16, 0, "closed"),
])
def test_phases_follow_the_december_2026_timetable(hour, minute, expected):
    assert clock.phase(at(24, hour, minute)) == expected


def test_closing_auction_keeps_prices_refreshing():
    assert clock.session(at(24, 15, 40)) == "open" and live_quotes.session(at(24, 15, 50)) == "closed"


def test_exchange_holidays_close_the_market():
    assert clock.phase(at(25, 11, 0)) == "open"
    clock.remember_holidays([
        {"date": "2026-12-25", "name": "Christmas", "type": "TRADING_HOLIDAY", "closed": ["NSE", "BSE"]},
        {"date": "2026-12-28", "name": "Commodity only", "type": "TRADING_HOLIDAY", "closed": ["MCX"]},
        {"date": "2026-12-29", "name": "Bank day", "type": "SETTLEMENT_HOLIDAY", "closed": []},
    ])
    assert clock.phase(at(25, 11, 0)) == "closed" and clock.phase(at(28, 11, 0)) == "open" and clock.phase(at(29, 11, 0)) == "open"
    status = market_board.market_status(at(25, 11, 0))
    assert status["label"] == "Closed (Christmas)" and status["day_closed"] == "Christmas"
    assert status["next_open"].startswith("2026-12-28T09:15")


def test_next_open_skips_the_weekend_and_todays_passed_open():
    assert clock.next_open(at(24, 8, 0)) == at(24, 9, 15)
    assert clock.next_open(at(25, 16, 0)) == at(28, 9, 15)


def test_exchange_status_wins_but_the_auction_is_named(monkeypatch):
    state = market_board.upstox_feed.state
    monkeypatch.setattr(state, "connected", True)
    monkeypatch.setattr(state, "segment_status", {"NSE_EQ": "NORMAL_CLOSE"})
    assert market_board.market_status(at(24, 12, 0))["label"] == "Closed"
    auction = market_board.market_status(at(24, 15, 35))
    assert auction["phase"] == "closing-auction" and auction["open"]
