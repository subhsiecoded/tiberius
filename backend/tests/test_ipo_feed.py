import asyncio
from datetime import date

import pytest

from app.services import ipo_feed
from app.services.advisor import engine, nlu
from app.services.memory_store import store

UPSTOX_ROWS = [
    {"id": "yaashvi-jewellers-limited-ipo", "symbol": "YAASHVI", "name": "Yaashvi Jewellers IPO", "status": "open",
     "isin": "INE1T6L01010", "issue_type": "sme", "issue_size": 44, "industry": "Diamond & Jewellery",
     "minimum_price": 83, "maximum_price": 83, "bidding_start_date": "2026-05-25", "bidding_end_date": "2026-05-27",
     "total_subscription": "0.0"},
    {"id": "big-co-ipo", "symbol": "BIGCO", "name": "Big Co IPO", "status": "upcoming", "issue_type": "regular",
     "issue_size": 1200, "industry": "Financial Services", "minimum_price": 0, "maximum_price": 0,
     "bidding_start_date": "2026-06-02", "bidding_end_date": "2026-06-04", "total_subscription": "0.0"},
]


def test_upstox_rows_normalise():
    sme, regular = (ipo_feed.normalise_upstox(r) for r in UPSTOX_ROWS)
    assert sme == {"name": "Yaashvi Jewellers", "symbol": "YAASHVI", "status": "open", "segment": "sme",
                   "industry": "Diamond & Jewellery", "price_min": 83.0, "price_max": 83.0, "issue_size_cr": 44.0,
                   "open_date": "2026-05-25", "close_date": "2026-05-27", "subscription_x": 0.0, "source": "exchange"}
    assert regular["segment"] == "mainboard" and regular["price_min"] is None and regular["price_max"] is None


def test_nse_rows_normalise_with_tolerant_fields():
    row = ipo_feed.normalise_nse({"companyName": "Acme Foods Limited", "symbol": "ACME", "series": "SME",
                                  "issueStartDate": "03-Dec-2026", "issueEndDate": "05-Dec-2026",
                                  "issuePrice": "Rs.95 to Rs.100", "noOfTime": "12.40"}, today=date(2026, 12, 4))
    assert row["status"] == "open" and row["segment"] == "sme"
    assert (row["price_min"], row["price_max"]) == (95.0, 100.0) and row["subscription_x"] == 12.4
    assert ipo_feed.normalise_nse({"symbol": "X"}) is None
    later = ipo_feed.normalise_nse({"companyName": "Later Ltd", "issueStartDate": "2026-12-10",
                                    "issueEndDate": "2026-12-12"}, today=date(2026, 12, 4))
    assert later["status"] == "upcoming" and later["segment"] == "mainboard"


def test_sort_dedups_and_orders_open_first():
    rows = [ipo_feed.normalise_upstox(r) for r in reversed(UPSTOX_ROWS)]
    rows.append(dict(rows[0], status="closed"))
    ordered = ipo_feed._sort(rows)
    assert [r["status"] for r in ordered] == ["open", "upcoming"]


def test_ipo_questions_route_and_render(monkeypatch):
    store.delete(ipo_feed.CACHE_KEY)

    async def fake_calendar(force=False):
        return {"ipos": ipo_feed._sort([ipo_feed.normalise_upstox(r) for r in UPSTOX_ROWS]), "source": "Upstox",
                "as_of": "2026-05-26T10:00"}

    monkeypatch.setattr(ipo_feed, "calendar", fake_calendar)
    assert nlu.parse("upcoming IPOs").intent == "ipo"
    assert nlu.parse("any good IPO this week?").intent == "ipo"
    assert nlu.parse("what is an IPO?").intent == "learn"
    out = asyncio.run(engine.answer("show upcoming IPOs"))
    text = out["answer"]
    assert out["intent"] == "ipo"
    assert "Open now (1)" in text and "Yaashvi Jewellers" in text and "₹83" in text
    assert "Upcoming (1)" in text and "Big Co" in text and "TBA" in text
    assert "RHP" in text and "Upstox" in text
    sme = asyncio.run(engine.answer("show SME IPOs"))["answer"]
    assert "Big Co" not in sme


def test_calendar_falls_back_to_nse_and_reports_unavailable(monkeypatch):
    store.delete(ipo_feed.CACHE_KEY)
    from types import SimpleNamespace
    monkeypatch.setattr(ipo_feed, "get_settings", lambda: SimpleNamespace(upstox_access_token="tok"))

    async def broken(*a, **k):
        raise ipo_feed.httpx.HTTPError("down")

    async def nse_ok():
        return [ipo_feed.normalise_nse({"companyName": "Acme", "issueStartDate": "2099-01-01", "issueEndDate": "2099-01-03"})]

    monkeypatch.setattr(ipo_feed, "_from_upstox", broken)
    monkeypatch.setattr(ipo_feed, "_from_nse", nse_ok)
    payload = asyncio.run(ipo_feed.calendar(force=True))
    assert payload["source"] == "NSE" and payload["ipos"][0]["name"] == "Acme"

    monkeypatch.setattr(ipo_feed, "_from_nse", broken)
    with pytest.raises(ipo_feed.IpoUnavailable):
        asyncio.run(ipo_feed.calendar(force=True))
