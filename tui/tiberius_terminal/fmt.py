import math
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

ALIASES = {
    "^NSEI": "NIFTY 50", "^NSEBANK": "BANK NIFTY", "^BSESN": "SENSEX", "^CNXIT": "NIFTY IT", "^CNXAUTO": "NIFTY AUTO",
    "^CNXPHARMA": "NIFTY PHARMA", "^CNXFMCG": "NIFTY FMCG", "^CNXMETAL": "NIFTY METAL", "^CNXREALTY": "NIFTY REALTY",
    "^CNXENERGY": "NIFTY ENERGY", "^CNXPSUBANK": "NIFTY PSU BANK", "^CNXFIN": "NIFTY FIN SERVICES", "^INDIAVIX": "INDIA VIX",
    "NIFTY_FIN_SERVICE.NS": "NIFTY FIN SERVICES", "^GSPC": "S&P 500", "^IXIC": "NASDAQ", "^DJI": "DOW JONES",
    "^N225": "NIKKEI 225", "^HSI": "HANG SENG", "^FTSE": "FTSE 100", "GC=F": "GOLD", "SI=F": "SILVER", "CL=F": "CRUDE OIL",
    "BZ=F": "BRENT", "INR=X": "USD/INR", "USDINR=X": "USD/INR",
}

UP = "#6fae84"
DOWN = "#d0644f"
GOLD = "#e0a33a"
PAPER = "#ece3cc"
MUTED = "#8d8370"
DIM = "#5c5446"


def display_symbol(symbol: str | None) -> str:
    raw = str(symbol or "").strip().upper()
    if not raw:
        return ""
    if raw in ALIASES:
        return ALIASES[raw]
    if raw.endswith((".NS", ".BO")):
        return raw[:-3]
    if raw.endswith("-USD") and raw[:-4].isalpha():
        return raw[:-4]
    return raw.lstrip("^")


def num(value, digits: int = 2, fallback: str = "-") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(number):
        return fallback
    return f"{number:,.{digits}f}"


def signed(value, digits: int = 2, suffix: str = "", fallback: str = "-") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(number):
        return fallback
    return f"{number:+,.{digits}f}{suffix}"


def tone(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return MUTED
    return UP if number > 0 else DOWN if number < 0 else MUTED


def compact(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    for limit, unit in ((1e7, " cr"), (1e5, " L"), (1e3, "k")):
        if abs(number) >= limit:
            return f"{number / limit:,.1f}{unit}"
    return f"{number:,.0f}"


def inr(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    whole = f"{abs(number):.0f}"
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{'-' if number < 0 else ''}₹{whole}"


def ist_now() -> datetime:
    return datetime.now(IST)


def ist_clock(ts: float | None = None, seconds: bool = True) -> str:
    moment = datetime.fromtimestamp(ts, IST) if ts else ist_now()
    return moment.strftime("%H:%M:%S" if seconds else "%H:%M")


def market_session(now: datetime | None = None) -> str:
    moment = (now or ist_now()).astimezone(IST)
    if moment.weekday() >= 5:
        return "closed"
    minutes = moment.hour * 60 + moment.minute
    if 9 * 60 <= minutes < 9 * 60 + 15:
        return "pre-open"
    if 9 * 60 + 15 <= minutes < 15 * 60 + 30:
        return "open"
    return "closed"


def ago(ts: float | None, now: float | None = None) -> str:
    if not ts:
        return ""
    seconds = (now or datetime.now(timezone.utc).timestamp()) - float(ts)
    if seconds < 5:
        return "just now"
    if seconds < 60:
        return f"{int(seconds)}s ago"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    return f"{int(seconds // 3600)} h ago"


def bar(score, width: int = 20) -> tuple[str, str]:
    try:
        value = max(-100.0, min(100.0, float(score)))
    except (TypeError, ValueError):
        return " " * width, MUTED
    half = width // 2
    filled = round(abs(value) / 100 * half)
    if value >= 0:
        text = " " * half + "█" * filled + " " * (half - filled)
    else:
        text = " " * (half - filled) + "█" * filled + " " * half
    return text, UP if value >= 0 else DOWN
