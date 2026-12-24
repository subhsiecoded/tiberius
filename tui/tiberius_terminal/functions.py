import re
import time

FUNCTIONS = [
    ("TOP", "Top stories", "News", "TOP", "The biggest market stories now, grouped across publishers and ranked by coverage."),
    ("BRIEF", "Morning brief", "News", "BRIEF", "Indices, global cues, FII and DII flows, options positioning, what to watch, stories and IPOs."),
    ("TRENDS", "News trends", "News", "TRENDS", "Which Nifty 500 companies and topics are most in the news, against before, with headline tone."),
    ("CN", "Company news", "News", "CN RELIANCE", "Latest stories about one company from Indian business publishers."),
    ("COMP", "Compare", "Charts", "COMP TCS INFY WIPRO 1y", "Rebase up to six symbols to 100: returns, volatility, drawdowns, correlation."),
    ("BT", "Backtest", "Charts", "BT RELIANCE sma 20 50 5y", "Test a rule on daily prices with costs, against buy and hold."),
    ("PORT", "Portfolio", "Portfolio", "PORT", "Holdings P&L, weights, sectors, beta, volatility, VaR, stress tests, risk contribution."),
    ("ALRT", "Alerts", "Portfolio", "ALRT RELIANCE above 1500", "Price and move alerts while tiberius is running."),
    ("ALL", "All stocks", "Markets", "ALL gainers", "Every listed stock with live prices. Add gainers, losers, volume or part of a name."),
    ("FUNC", "All functions", "Help", "FUNC", "This list."),
]
CODES = [f[0] for f in FUNCTIONS]
ALIASES = {"TOP": "TOP", "N": "TOP", "HEADLINES": "TOP", "BRIEF": "BRIEF", "AM": "BRIEF", "MORNING": "BRIEF",
           "TRENDS": "TRENDS", "TREND": "TRENDS", "NT": "TRENDS", "CN": "CN", "COMP": "COMP", "COMPARE": "COMP", "VS": "COMP",
           "BT": "BT", "BACKTEST": "BT", "PORT": "PORT", "PORTFOLIO": "PORT", "PF": "PORT", "ALRT": "ALRT", "ALERT": "ALRT",
           "ALERTS": "ALRT", "ALL": "ALL", "TAPE": "ALL", "STOCKS": "ALL", "FUNC": "FUNC", "FUNCTIONS": "FUNC", "MENU": "FUNC"}
INDEX_NAMES = {"NIFTY": "^NSEI", "NIFTY50": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN", "NIFTYIT": "^CNXIT",
               "VIX": "^INDIAVIX", "INDIAVIX": "^INDIAVIX"}
RANGES = {"6m", "1y", "2y", "5y", "10y"}
STRATEGIES = {
    "sma": ("Moving-average crossover", ["fast", "slow"], {"fast": 20, "slow": 50}),
    "ema": ("EMA crossover", ["fast", "slow"], {"fast": 12, "slow": 26}),
    "rsi": ("RSI mean reversion", ["period", "low", "high"], {"period": 14, "low": 30, "high": 70}),
    "breakout": ("Channel breakout", ["entry", "exit"], {"entry": 55, "exit": 20}),
    "macd": ("MACD trend", [], {}),
    "buyhold": ("Buy and hold", [], {}),
}
_SYM = re.compile(r"^[A-Z0-9^][A-Z0-9.^=&_-]{0,31}$")


class FunctionError(ValueError):
    pass


def normalize_symbol(raw: str) -> str | None:
    s = str(raw or "").strip().upper().rstrip(",")
    if not s or not _SYM.match(s):
        return None
    if s in INDEX_NAMES:
        return INDEX_NAMES[s]
    if s.startswith("^") or "." in s or "=" in s or s.endswith("-USD"):
        return s
    return f"{s}.NS"


def parse_function(raw: str) -> tuple[str, list[str]] | None:
    parts = str(raw or "").split()
    if not parts:
        return None
    code = ALIASES.get(parts[0].upper())
    return (code, parts[1:]) if code else None


def parse_compare(args: list[str]) -> tuple[list[str], str]:
    rng, symbols = "1y", []
    for a in args:
        if a.lower() in RANGES:
            rng = a.lower()
            continue
        s = normalize_symbol(a)
        if not s:
            raise FunctionError(f"'{a}' is not a symbol")
        if s not in symbols:
            symbols.append(s)
    if len(symbols) < 2:
        raise FunctionError("Give at least two symbols, like COMP TCS INFY")
    if len(symbols) > 6:
        raise FunctionError("Compare at most six symbols")
    return symbols, rng


def parse_backtest(args: list[str]) -> dict:
    if not args:
        raise FunctionError("Give a symbol, like BT RELIANCE sma 20 50")
    symbol = normalize_symbol(args[0])
    if not symbol:
        raise FunctionError(f"'{args[0]}' is not a symbol")
    strategy, rng, cost, numbers = "sma", "5y", 0.1, []
    i = 1
    while i < len(args):
        a = args[i].lower()
        if a in STRATEGIES:
            strategy = a
        elif a in RANGES and a != "6m":
            rng = a
        elif a == "cost" and i + 1 < len(args):
            try:
                cost = float(args[i + 1])
            except ValueError as exc:
                raise FunctionError("Cost must be a number") from exc
            if not 0 <= cost <= 2:
                raise FunctionError("Cost must be between 0 and 2 percent per side")
            i += 1
        else:
            try:
                numbers.append(float(a))
            except ValueError as exc:
                raise FunctionError(f"Did not understand '{args[i]}'. Rules: {', '.join(STRATEGIES)}") from exc
        i += 1
    _, names, defaults = STRATEGIES[strategy]
    params = dict(defaults)
    for name, value in zip(names, numbers):
        params[name] = int(value) if name in ("fast", "slow", "period", "entry", "exit") else value
    if strategy in ("sma", "ema") and not params["fast"] < params["slow"]:
        raise FunctionError("The fast average must be shorter than the slow one")
    if strategy == "rsi" and not 0 < params["low"] < params["high"] < 100:
        raise FunctionError("RSI levels must satisfy 0 < low < high < 100")
    return {"symbol": symbol, "strategy": strategy, "params": params, "range": rng, "cost": cost}


def parse_holding(text: str) -> dict:
    bits = [b for b in re.split(r"[\s,:]+", str(text or "").strip()) if b]
    if len(bits) < 2:
        raise FunctionError("Write a symbol and quantity, optionally the average price: HDFCBANK 20 1650")
    symbol = normalize_symbol(bits[0])
    if not symbol:
        raise FunctionError(f"'{bits[0]}' is not a symbol")
    try:
        qty = float(bits[1])
        avg = float(bits[2]) if len(bits) > 2 else None
    except ValueError as exc:
        raise FunctionError("Quantity and price must be numbers") from exc
    if qty <= 0 or (avg is not None and avg <= 0):
        raise FunctionError("Quantity and price must be positive")
    return {"symbol": symbol, "qty": qty, "avg": avg}


def holdings_param(holdings: list[dict]) -> str:
    out = []
    for h in holdings:
        if h.get("symbol") and (h.get("qty") or 0) > 0:
            qty = f"{h['qty']:g}"
            out.append(f"{h['symbol']}:{qty}" + (f":{h['avg']:g}" if h.get("avg") else ""))
    return ",".join(out)


def parse_alert(args: list[str]) -> dict:
    if len(args) < 3:
        raise FunctionError("Write ALRT SYMBOL above|below PRICE, or ALRT SYMBOL move PERCENT")
    symbol = normalize_symbol(args[0])
    kind = args[1].lower()
    if not symbol:
        raise FunctionError(f"'{args[0]}' is not a symbol")
    if kind not in ("above", "below", "move"):
        raise FunctionError("Alert type must be above, below or move")
    try:
        value = float(args[2].replace(",", "").rstrip("%"))
    except ValueError as exc:
        raise FunctionError("The level must be a number") from exc
    if value <= 0:
        raise FunctionError("The level must be positive")
    return {"id": str(int(time.time() * 1000)), "symbol": symbol, "kind": kind, "value": value, "fired_at": None, "fired_price": None}


def evaluate_alerts(alerts: list[dict], quotes: dict[str, dict], now: float | None = None) -> tuple[list[dict], list[dict]]:
    now = now or time.time()
    fired, out = [], []
    for a in alerts:
        q = quotes.get(a["symbol"]) or {}
        ltp, change = q.get("ltp"), q.get("change_pct")
        if a.get("fired_at") or not isinstance(ltp, (int, float)):
            out.append(a)
            continue
        hit = (ltp >= a["value"] if a["kind"] == "above" else ltp <= a["value"] if a["kind"] == "below"
               else isinstance(change, (int, float)) and abs(change) >= a["value"])
        if hit:
            a = {**a, "fired_at": now, "fired_price": float(ltp), "fired_change": change if isinstance(change, (int, float)) else None}
            fired.append(a)
        out.append(a)
    return fired, out


def describe_alert(a: dict, display=lambda s: s) -> str:
    name = display(a["symbol"])
    if a["kind"] == "move":
        return f"{name} moves {a['value']:g}% or more in a day"
    return f"{name} {'at or above' if a['kind'] == 'above' else 'at or below'} {a['value']:,.2f}"
