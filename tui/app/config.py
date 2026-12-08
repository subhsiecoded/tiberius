import os
from pathlib import Path

API_BASE = os.environ.get("MARKET_TERMINAL_API_BASE", "http://localhost:8000")
WS_BASE = os.environ.get("MARKET_TERMINAL_WS_BASE", "ws://localhost:8000")
BACKEND_TOKEN = os.environ.get("MARKET_TERMINAL_BACKEND_TOKEN", "")

STATE_DIR = Path(os.environ.get("MARKET_TERMINAL_STATE_DIR", Path.home() / ".tiberius"))
WATCHLIST_FILE = STATE_DIR / "watchlist.json"
PROFILE_FILE = STATE_DIR / "profile.json"
LEGACY_WATCHLIST_FILE = Path.home() / ".market-terminal" / "watchlist.json"

DEFAULT_SYMBOLS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "^NSEI", "^NSEBANK", "BTC-USD", "AAPL"]

HEARTBEAT_TIMEOUT_SECONDS = 30
RECONNECT_MAX_BACKOFF_SECONDS = 15

AI_REQUEST_TIMEOUT_SECONDS = 150.0
