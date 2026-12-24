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

THEMES = ("classic", "terminal")


def saved_theme() -> str:
    import json
    import os
    name = os.environ.get("TIBERIUS_THEME", "").strip().lower()
    if name in THEMES:
        return name
    try:
        from .config import UI_FILE
        data = json.loads(UI_FILE.read_text(encoding="utf-8"))
        return data.get("theme") if data.get("theme") in THEMES else "classic"
    except (OSError, ValueError, AttributeError):
        return "classic"


THEME_NAME = saved_theme()
UP = "#2ee07a"
DOWN = "#ff4d4d"
GOLD = "#ffa028"
AMBER = GOLD
if THEME_NAME == "terminal":
    PAPER, WHITE, SECONDARY, MUTED, DIM = "#ffb340", "#ffd27a", "#e09a35", "#a77d3c", "#5a4520"
else:
    PAPER, WHITE, SECONDARY, MUTED, DIM = "#e8e8e8", "#ffffff", "#c4c4c4", "#8a8a8a", "#4a4a4a"
CYAN = "#5ccfe6"
RULE = "#2b2b2b"
PANEL = "#0a0a0a"
UP_FLASH = "#0d5c2c"
DOWN_FLASH = "#6e1212"
FLASH_SECONDS = 0.9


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


_closed_days: dict[str, str] = {}


def remember_status(status: dict | None) -> None:
    if not isinstance(status, dict) or not status.get("date"):
        return
    if status.get("day_closed"):
        _closed_days[status["date"]] = str(status["day_closed"])
    else:
        _closed_days.pop(status["date"], None)


def market_phase(now: datetime | None = None) -> str:
    moment = (now or ist_now()).astimezone(IST)
    if moment.weekday() >= 5 or moment.date().isoformat() in _closed_days:
        return "closed"
    minutes = moment.hour * 60 + moment.minute
    if 540 <= minutes < 555:
        return "pre-open"
    if 555 <= minutes < 930:
        return "open"
    if 930 <= minutes < 945:
        return "closing-auction"
    if 950 <= minutes < 960:
        return "post-close"
    return "closed"


def market_session(now: datetime | None = None) -> str:
    phase = market_phase(now)
    if phase == "closing-auction":
        return "open"
    return phase if phase in ("open", "pre-open") else "closed"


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


def heat(change, cap: float = 3.0) -> str:
    try:
        c = max(-cap, min(cap, float(change or 0)))
    except (TypeError, ValueError):
        c = 0.0
    k = abs(c) / cap
    if c >= 0:
        r, g, b = int(0x12 + (0x0b - 0x12) * k), int(0x12 + (0x7a - 0x12) * k), int(0x12 + (0x3a - 0x12) * k)
    else:
        r, g, b = int(0x12 + (0x9c - 0x12) * k), int(0x12 + (0x16 - 0x12) * k), int(0x12 + (0x16 - 0x12) * k)
    return f"#{r:02x}{g:02x}{b:02x}"


def to_float(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def range_bar(low, high, value, width: int = 20, marker: str = "●"):
    from rich.text import Text
    lo, hi, v = to_float(low), to_float(high), to_float(value)
    text = Text()
    if lo is None or hi is None or v is None or hi <= lo or width < 3:
        text.append("─" * max(width, 1), style=DIM)
        return text
    pos = round(max(0.0, min(1.0, (v - lo) / (hi - lo))) * (width - 1))
    text.append("━" * pos, style=DOWN if pos < (width - 1) / 2 else UP)
    text.append(marker, style=f"bold {WHITE}")
    text.append("─" * (width - 1 - pos), style=DIM)
    return text


def pct_of_range(low, high, value) -> float | None:
    lo, hi, v = to_float(low), to_float(high), to_float(value)
    if lo is None or hi is None or v is None or hi <= lo:
        return None
    return max(0.0, min(100.0, (v - lo) / (hi - lo) * 100))


def big_money(value) -> str:
    number = to_float(value)
    if number is None:
        return "-"
    if abs(number) >= 1e12:
        return f"₹{number / 1e12:,.2f} L cr"
    if abs(number) >= 1e7:
        return f"₹{number / 1e7:,.0f} cr"
    return inr(number)


class Flasher:
    def __init__(self):
        self.marks: dict[str, tuple[float, int]] = {}
        self.last: dict[str, float] = {}

    def see(self, key: str, value, now: float | None = None) -> None:
        price = to_float(value)
        if price is None:
            return
        before = self.last.get(key)
        self.last[key] = price
        if before is not None and price != before:
            import time as _time
            self.marks[key] = (now or _time.time(), 1 if price > before else -1)

    def style(self, key: str, base: str, now: float | None = None) -> str:
        mark = self.marks.get(key)
        if not mark:
            return base
        import time as _time
        if (now or _time.time()) - mark[0] > FLASH_SECONDS:
            return base
        return f"bold {WHITE} on {UP_FLASH if mark[1] > 0 else DOWN_FLASH}"

    def active(self, now: float | None = None) -> bool:
        import time as _time
        moment = now or _time.time()
        return any(moment - t <= FLASH_SECONDS for t, _ in self.marks.values())


FLASH = Flasher()
