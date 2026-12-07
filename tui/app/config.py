import os
from pathlib import Path

API_BASE = os.environ.get("MARKET_TERMINAL_API_BASE", "http://localhost:8000")
WS_BASE = os.environ.get("MARKET_TERMINAL_WS_BASE", "ws://localhost:8000")
# Only needed when the backend has TERMINAL_BACKEND_TOKEN set (e.g. a remote
# backend). Read from the environment; never stored in the watchlist file.
BACKEND_TOKEN = os.environ.get("MARKET_TERMINAL_BACKEND_TOKEN", "")

STATE_DIR = Path(os.environ.get("MARKET_TERMINAL_STATE_DIR", Path.home() / ".tiberius"))
WATCHLIST_FILE = STATE_DIR / "watchlist.json"
PROFILE_FILE = STATE_DIR / "profile.json"  # advisor investor profile (local only)
# Watchlists saved before the Tiberius rename lived here; read once as a
# fallback so existing users keep their symbols after upgrading.
LEGACY_WATCHLIST_FILE = Path.home() / ".market-terminal" / "watchlist.json"

DEFAULT_SYMBOLS = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "^NSEI", "^NSEBANK", "BTC-USD", "AAPL"]

HEARTBEAT_TIMEOUT_SECONDS = 30  # two missed 15s server heartbeats = treat the socket as dead
RECONNECT_MAX_BACKOFF_SECONDS = 15

# ai-suggest runs a walk-forward learning pass over years of daily history
# for every symbol in the universe - give it far longer than a quote call.
AI_REQUEST_TIMEOUT_SECONDS = 150.0
