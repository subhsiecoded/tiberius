import json

from tiberius_terminal import storage


def test_load_watchlist_removes_command_labels_and_persists_clean_copy(tmp_path, monkeypatch):
    watch_file = tmp_path / "watchlist.json"
    watch_file.write_text(json.dumps([
        "RELIANCE.NS", "INDIA-MOVERS", "TCS.NS", "SCREENER", "RELIANCE.NS"
    ]))
    monkeypatch.setattr(storage.config, "WATCHLIST_FILE", watch_file)
    monkeypatch.setattr(storage.config, "STATE_DIR", tmp_path)

    result = storage.load_watchlist()

    assert result == ["RELIANCE.NS", "TCS.NS"]
    assert json.loads(watch_file.read_text()) == ["RELIANCE.NS", "TCS.NS"]


def test_save_watchlist_never_persists_reserved_commands(tmp_path, monkeypatch):
    watch_file = tmp_path / "watchlist.json"
    monkeypatch.setattr(storage.config, "WATCHLIST_FILE", watch_file)
    monkeypatch.setattr(storage.config, "STATE_DIR", tmp_path)

    storage.save_watchlist(["INDIA-MOVERS", "INFY.NS", "NSE"])

    assert json.loads(watch_file.read_text()) == ["INFY.NS"]


def test_load_watchlist_picks_up_pre_rename_file_once(tmp_path, monkeypatch):
    new_dir = tmp_path / "tiberius"
    legacy = tmp_path / "legacy" / "watchlist.json"
    legacy.parent.mkdir()
    legacy.write_text(json.dumps(["TCS.NS", "INFY.NS"]))
    monkeypatch.setattr(storage.config, "STATE_DIR", new_dir)
    monkeypatch.setattr(storage.config, "WATCHLIST_FILE", new_dir / "watchlist.json")
    monkeypatch.setattr(storage.config, "LEGACY_WATCHLIST_FILE", legacy)

    assert storage.load_watchlist() == ["TCS.NS", "INFY.NS"]
    assert json.loads((new_dir / "watchlist.json").read_text()) == ["INFY.NS", "TCS.NS"]


def test_profile_args_parse_units_and_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.config, "STATE_DIR", tmp_path)
    monkeypatch.setattr(storage.config, "PROFILE_FILE", tmp_path / "profile.json")
    parsed = storage.parse_profile_args(["amount=2L", "sip=10k", "horizon=5", "risk=Medium", "goal=house", "in", "2031"])
    assert parsed == {"lump_sum": 200000.0, "monthly": 10000.0, "horizon_years": 5.0, "risk": "medium", "goal": "house in 2031"}
    storage.save_profile(parsed)
    assert storage.load_profile() == parsed
    storage.save_profile({})
    assert storage.load_profile() == {}
