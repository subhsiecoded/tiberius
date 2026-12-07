import json
import re

from . import config


_RESERVED = {
    "INDIA-MOVERS", "INDIA", "SCREENER", "NSE", "MOVERS", "GAINERS", "LOSERS",
    "ACTIVE", "TURNOVER", "UNUSUAL-VOLUME", "TOP-GAINERS", "TOP-LOSERS",
    "MOST-ACTIVE", "VOLUME-SPIKE",
}
_SYMBOL_RE = re.compile(r"^[A-Z0-9^][A-Z0-9.^=_-]{0,31}$")


def _clean_symbols(symbols: list[str]) -> list[str]:
    cleaned = []
    for value in symbols:
        symbol = str(value).strip().upper()
        if symbol and symbol not in _RESERVED and _SYMBOL_RE.fullmatch(symbol) and symbol not in cleaned:
            cleaned.append(symbol)
    return cleaned


def load_watchlist() -> list[str]:
    source = config.WATCHLIST_FILE
    legacy = getattr(config, "LEGACY_WATCHLIST_FILE", None)
    if not source.exists() and legacy is not None and legacy.exists():
        source = legacy  # one-time pickup of a pre-rename watchlist
    try:
        raw = source.read_text()
        symbols = json.loads(raw)
        if isinstance(symbols, list) and all(isinstance(s, str) for s in symbols):
            cleaned = _clean_symbols(symbols)
            if cleaned:
                if source != config.WATCHLIST_FILE or cleaned != [s.upper() for s in symbols]:
                    save_watchlist(cleaned)  # migrate polluted/duplicate/legacy files once
                return cleaned
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return _clean_symbols(list(config.DEFAULT_SYMBOLS))


def save_watchlist(symbols: list[str]) -> None:
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.WATCHLIST_FILE.write_text(json.dumps(sorted(set(_clean_symbols(symbols)))))
    except OSError:
        pass  # best-effort - a failed save just means it falls back to defaults next launch


# ── Advisor investor profile ─────────────────────────────────────────────

PROFILE_KEYS = {"lump_sum": float, "monthly": float, "horizon_years": float, "risk": str, "goal": str}
_PROFILE_ALIASES = {"amount": "lump_sum", "lumpsum": "lump_sum", "lump": "lump_sum", "sip": "monthly",
                    "month": "monthly", "horizon": "horizon_years", "years": "horizon_years", "h": "horizon_years"}
_UNITS = {"k": 1e3, "l": 1e5, "lakh": 1e5, "lakhs": 1e5, "cr": 1e7, "crore": 1e7}


def parse_profile_args(args: list[str]) -> dict:
    """`amount=2L sip=10k horizon=5 risk=medium goal=house` -> clean dict."""
    out: dict = {}
    goal_words: list[str] = []
    for token in args:
        if "=" not in token:
            if "goal" in out or goal_words:
                goal_words.append(token)
            continue
        key, value = token.split("=", 1)
        key = _PROFILE_ALIASES.get(key.lower(), key.lower())
        if key == "goal":
            goal_words = [value]
            out["goal"] = ""
            continue
        if key == "risk":
            value = value.lower()
            if value in ("low", "medium", "high"):
                out["risk"] = value
            continue
        if key in ("lump_sum", "monthly", "horizon_years"):
            raw = value.lower().replace(",", "").replace("₹", "").replace("rs", "")
            unit = 1.0
            for suffix, mult in sorted(_UNITS.items(), key=lambda kv: -len(kv[0])):
                if raw.endswith(suffix) and key != "horizon_years":
                    raw, unit = raw[: -len(suffix)], mult
                    break
            try:
                number = float(raw) * unit
            except ValueError:
                continue
            if number > 0:
                out[key] = number
    if goal_words:
        out["goal"] = " ".join(goal_words)[:200]
    return out


def load_profile() -> dict:
    try:
        data = json.loads(config.PROFILE_FILE.read_text())
        return {k: v for k, v in data.items() if k in PROFILE_KEYS and isinstance(v, (int, float, str))} if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError, AttributeError):
        return {}


def save_profile(profile: dict) -> None:
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        if profile:
            config.PROFILE_FILE.write_text(json.dumps(profile))
            try:
                config.PROFILE_FILE.chmod(0o600)  # personal finances: owner-only
            except OSError:
                pass
        elif config.PROFILE_FILE.exists():
            config.PROFILE_FILE.unlink()
    except OSError:
        pass
