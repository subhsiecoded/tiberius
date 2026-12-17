import os
import platform
import sys
from pathlib import Path

VERSION = "2.2.0"
DEFAULT_SITE = os.environ.get("TIBERIUS_SITE", "https://tiberius.vercel.app")

API_BASE = os.environ.get("MARKET_TERMINAL_API_BASE", "http://localhost:8000")
WS_BASE = os.environ.get("MARKET_TERMINAL_WS_BASE", "ws://localhost:8000")
BACKEND_TOKEN = os.environ.get("MARKET_TERMINAL_BACKEND_TOKEN", "")


def platform_name() -> str:
    system = platform.system()
    return {"Darwin": "macOS"}.get(system, system or "Unknown")


def state_dir() -> Path:
    override = os.environ.get("TIBERIUS_HOME") or os.environ.get("MARKET_TERMINAL_STATE_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "tiberius"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "tiberius"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tiberius"


STATE_DIR = state_dir()
WATCHLIST_FILE = STATE_DIR / "watchlist.json"
PROFILE_FILE = STATE_DIR / "profile.json"
DESK_FILE = STATE_DIR / "advisor.json"
UI_FILE = STATE_DIR / "ui.json"
SESSION_FILE = STATE_DIR / "session.bin"
LEGACY_WATCHLIST_FILE = Path.home() / ".tiberius" / "watchlist.json"

USER_AGENT = f"tiberius-terminal/{VERSION} ({platform_name()}; Python {sys.version_info.major}.{sys.version_info.minor})"

DEFAULT_SYMBOLS = ["^NSEI", "^NSEBANK", "RELIANCE.NS", "HDFCBANK.NS", "TCS.NS", "INFY.NS", "ICICIBANK.NS", "BTC-USD"]

HEARTBEAT_TIMEOUT_SECONDS = 35
RECONNECT_MAX_BACKOFF_SECONDS = 30
AI_REQUEST_TIMEOUT_SECONDS = 170.0
