import asyncio
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("TIBERIUS_HOME", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))

import pytest

from fake_site import CODE, FakeSite
from tiberius_terminal import fmt
from tiberius_terminal.client import ApiClient, Target, parse_sse
from tiberius_terminal.secure_store import SessionStore, protect, unprotect
from tiberius_terminal.session import AuthRequired, SignInError, SiteSession, clean_code, format_code, normalize_site
from tiberius_terminal.tickstream import stream_url
from tiberius_terminal.widgets.desk import track_idea

IST = timezone(timedelta(hours=5, minutes=30))


def test_normalize_site_requires_https_except_localhost():
    assert normalize_site("tiberius.vercel.app/") == "https://tiberius.vercel.app"
    assert normalize_site("http://127.0.0.1:3000/login") == "http://127.0.0.1:3000"
    with pytest.raises(ValueError):
        normalize_site("http://tiberius.vercel.app")


def test_code_cleaning_handles_pasted_text_and_lookalikes():
    assert clean_code("k7p2-qx9m-tb4z") == "K7P2QX9MTB4Z"
    assert clean_code("Your code is K7P2 QX9M TB4Z, valid 30 min") == "K7P2QX9MTB4Z"
    assert clean_code("o1lI") == "0111"
    assert format_code("K7P2QX9MTB4Z") == "K7P2-QX9M-TB4Z"


def test_session_store_round_trip_and_expiry(tmp_path):
    store = SessionStore(tmp_path / "session.bin")
    store.save("https://a.example", "tiberius_session", "secret", time.time() + 3600)
    raw = (tmp_path / "session.bin").read_bytes()
    assert b"secret" not in raw or sys.platform != "win32"
    assert store.load("https://a.example")["value"] == "secret"
    assert store.load("https://b.example") is None
    store.save("https://a.example", "tiberius_session", "old", time.time() - 10)
    assert store.load("https://a.example") is None
    assert not (tmp_path / "session.bin").exists()
    if os.name != "nt":
        store.save("https://a.example", "tiberius_session", "x", time.time() + 60)
        assert oct((tmp_path / "session.bin").stat().st_mode & 0o777) == "0o600"


def test_protect_round_trip():
    assert unprotect(protect(b"hello")) == b"hello"


def test_parse_sse_keeps_partial_tail():
    events, rest = parse_sse('event: progress\ndata: {"step": 1}\n\nevent: answer\ndata: {"answer": "ok"}\n\nevent: par')
    assert events == [("progress", {"step": 1}), ("answer", {"answer": "ok"})]
    assert rest == "event: par"


def test_stream_url_validates_scheme():
    assert stream_url({"wsBaseUrl": "wss://api.example/", "ticket": "a b"}) == "wss://api.example/ws/ticks?ticket=a+b"
    with pytest.raises(Exception):
        stream_url({"wsBaseUrl": "https://api.example"})


def test_formatting_helpers():
    assert fmt.inr(12345678) == "₹1,23,45,678"
    assert fmt.signed(1.5, suffix="%") == "+1.50%"
    assert fmt.num(None) == "-"
    monday = datetime(2026, 12, 14, 10, 0, tzinfo=IST)
    assert fmt.market_session(monday) == "open"
    assert fmt.market_session(monday.replace(hour=9, minute=5)) == "pre-open"
    assert fmt.market_session(monday.replace(hour=16)) == "closed"
    assert fmt.market_session(monday + timedelta(days=5)) == "closed"


def test_track_idea_states():
    long_idea = {"side": "long", "entry": 100, "stop": 95, "targets": [105, 110]}
    assert track_idea(long_idea, {"ltp": 94})["key"] == "stopped"
    assert track_idea(long_idea, {"ltp": 106})["label"] == "Target 1 hit"
    assert track_idea(long_idea, {"ltp": 111})["label"] == "Target 2 hit"
    assert track_idea(long_idea, {"ltp": 101})["key"] == "active"
    assert track_idea(long_idea, {"ltp": 99})["key"] == "waiting"
    short_idea = {"side": "short", "entry": 100, "stop": 105, "targets": [95]}
    assert track_idea(short_idea, {"ltp": 94})["key"] == "target"
    assert track_idea(short_idea, {"ltp": 106})["key"] == "stopped"
    assert track_idea(long_idea, {"ltp": 900}) is None
    assert track_idea(long_idea, None) is None


def test_sign_in_and_data_through_the_site(tmp_path):
    async def run():
        with FakeSite() as site:
            store = SessionStore(tmp_path / "s.bin")
            session = SiteSession(site.url, store=store)
            settings = await session.settings()
            assert settings.inbox
            with pytest.raises(SignInError):
                await session.sign_in("AAAA-AAAA-AAAA")
            assert not session.signed_in
            await session.sign_in(CODE.lower())
            assert session.signed_in
            api = ApiClient(Target(mode="remote", site=session.site), session=session)
            board = await api.board()
            assert board
            ticket = await api.ws_ticket()
            assert stream_url(ticket).startswith("ws")
            again = SiteSession(site.url, store=store)
            assert again.signed_in
            await session.sign_out()
            assert store.load(session.site) is None
            with pytest.raises(AuthRequired):
                await ApiClient(Target(mode="remote", site=session.site), session=session).board()
            await again.close()
            await session.close()

    asyncio.run(run())
