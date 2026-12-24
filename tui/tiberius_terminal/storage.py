import json
import re

from . import config


_RESERVED = {
    "INDIA-MOVERS", "INDIA", "SCREENER", "NSE", "MOVERS", "GAINERS", "LOSERS",
    "ACTIVE", "TURNOVER", "UNUSUAL-VOLUME", "TOP-GAINERS", "TOP-LOSERS",
    "MOST-ACTIVE", "VOLUME-SPIKE",
}
_SYMBOL_RE = re.compile(r"^[A-Z0-9^][A-Z0-9.^=&_-]{0,31}$")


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
        source = legacy
    try:
        raw = source.read_text()
        symbols = json.loads(raw)
        if isinstance(symbols, list) and all(isinstance(s, str) for s in symbols):
            cleaned = _clean_symbols(symbols)
            if cleaned:
                if source != config.WATCHLIST_FILE or cleaned != [s.upper() for s in symbols]:
                    save_watchlist(cleaned)
                return cleaned
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return _clean_symbols(list(config.DEFAULT_SYMBOLS))


def save_watchlist(symbols: list[str]) -> None:
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.WATCHLIST_FILE.write_text(json.dumps(sorted(set(_clean_symbols(symbols)))))
    except OSError:
        pass


PROFILE_KEYS = {"lump_sum": float, "monthly": float, "horizon_years": float, "risk": str, "goal": str}
_PROFILE_ALIASES = {"amount": "lump_sum", "lumpsum": "lump_sum", "lump": "lump_sum", "sip": "monthly",
                    "month": "monthly", "horizon": "horizon_years", "years": "horizon_years", "h": "horizon_years"}
_UNITS = {"k": 1e3, "l": 1e5, "lakh": 1e5, "lakhs": 1e5, "cr": 1e7, "crore": 1e7}


def parse_profile_args(args: list[str]) -> dict:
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


def load_desk() -> dict:
    try:
        data = json.loads(config.DESK_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    if data.get("horizon") in ("intraday", "swing", "positional", "longterm"):
        out["horizon"] = data["horizon"]
    for key, lo, hi in (("capital", 1000, 1e10), ("risk_pct", 0.1, 5), ("max_positions", 1, 20)):
        value = data.get(key)
        if isinstance(value, (int, float)) and lo <= value <= hi:
            out[key] = value
    if data.get("appetite") in ("low", "medium", "high"):
        out["appetite"] = data["appetite"]
    return out


def save_desk(settings: dict) -> None:
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.DESK_FILE.write_text(json.dumps(settings))
    except OSError:
        pass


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
                config.PROFILE_FILE.chmod(0o600)
            except OSError:
                pass
        elif config.PROFILE_FILE.exists():
            config.PROFILE_FILE.unlink()
    except OSError:
        pass


UI_DEFAULTS = {"explain": True, "lessons_read": [], "quiz": {}, "theme": "classic", "portfolio": [], "alerts": []}
ALERT_KINDS = ("above", "below", "move")


def _num(value) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n == n and n not in (float("inf"), float("-inf")) else None


def clean_holdings(rows) -> list[dict]:
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()[:32]
        qty, avg = _num(row.get("qty")), _num(row.get("avg"))
        if not symbol or symbol in seen or not qty or qty <= 0:
            continue
        seen.add(symbol)
        out.append({"symbol": symbol, "qty": qty, "avg": avg if avg and avg > 0 else None})
    return out[:30]


def clean_alerts(rows) -> list[dict]:
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").strip().upper()[:32]
        value = _num(row.get("value"))
        if not symbol or row.get("kind") not in ALERT_KINDS or not value or value <= 0:
            continue
        out.append({"id": str(row.get("id") or len(out))[:24], "symbol": symbol, "kind": row["kind"], "value": value,
                    "fired_at": _num(row.get("fired_at")), "fired_price": _num(row.get("fired_price"))})
    return out[:50]


def _ui_fresh() -> dict:
    return dict(UI_DEFAULTS, lessons_read=[], quiz={}, portfolio=[], alerts=[])


def load_ui() -> dict:
    try:
        data = json.loads(config.UI_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return _ui_fresh()
    if not isinstance(data, dict):
        return _ui_fresh()
    read = [str(x) for x in data.get("lessons_read") or [] if isinstance(x, str)][:500]
    quiz = {str(k): [int(v[0]), int(v[1])] for k, v in (data.get("quiz") or {}).items()
            if isinstance(v, list) and len(v) == 2 and all(isinstance(n, int) for n in v)} if isinstance(data.get("quiz"), dict) else {}
    theme = data.get("theme") if data.get("theme") in ("classic", "terminal") else "classic"
    return {"explain": bool(data.get("explain", True)), "lessons_read": read, "quiz": quiz, "theme": theme,
            "portfolio": clean_holdings(data.get("portfolio")), "alerts": clean_alerts(data.get("alerts"))}


def save_ui(settings: dict) -> None:
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        config.UI_FILE.write_text(json.dumps({"explain": bool(settings.get("explain", True)),
                                              "lessons_read": list(dict.fromkeys(settings.get("lessons_read") or []))[:500],
                                              "quiz": dict(list((settings.get("quiz") or {}).items())[:500]),
                                              "theme": settings.get("theme") if settings.get("theme") in ("classic", "terminal") else "classic",
                                              "portfolio": clean_holdings(settings.get("portfolio")),
                                              "alerts": clean_alerts(settings.get("alerts"))}))
    except OSError:
        pass
