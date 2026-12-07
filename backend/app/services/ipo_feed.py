"""Indian IPO calendar - open and upcoming mainboard and SME issues.

Sources, in order:
1. **Upstox IPO API** (official, documented; set UPSTOX_ACCESS_TOKEN):
   `GET https://api.upstox.com/v2/ipos?status=open|upcoming|closed|listed`.
2. **NSE's public IPO data** (no key): the JSON behind nseindia.com's
   "all upcoming issues" pages. Unofficial and protected by cookies, so it
   is warmed up like a browser, parsed defensively, and may be blocked from
   some cloud IPs - which is why the Upstox route comes first.

Everything is normalised into one shape and cached for 30 minutes.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime

import httpx

from app.config import get_settings
from app.services.memory_store import store

logger = logging.getLogger("tiberius.ipo")

CACHE_KEY = "ipo:calendar:v1"
CACHE_TTL_S = 30 * 60
UPSTOX_URL = "https://api.upstox.com/v2/ipos"
NSE_HOME = "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"
NSE_ENDPOINTS = ("https://www.nseindia.com/api/ipo-current-issue",
                 "https://www.nseindia.com/api/all-upcoming-issues?category=ipo")
_BROWSER = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
}
_STATUS_ORDER = {"open": 0, "upcoming": 1, "closed": 2, "listed": 3}


class IpoUnavailable(Exception):
    pass


# ── normalisation ─────────────────────────────────────────────────────────

def _num(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(value))
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def _date(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d %b %Y", "%d-%B-%Y", "%b %d, %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:20].strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _status(open_date: str | None, close_date: str | None, today: date) -> str:
    if open_date and close_date:
        start, end = date.fromisoformat(open_date), date.fromisoformat(close_date)
        if today < start:
            return "upcoming"
        if today <= end:
            return "open"
        return "closed"
    return "upcoming"


def _price_band(row: dict) -> tuple[float | None, float | None]:
    low, high = _num(row.get("minimum_price")), _num(row.get("maximum_price"))
    if low or high:
        return (low or high or None), (high or low or None)
    band = str(row.get("issuePrice") or row.get("priceBand") or row.get("price_band") or row.get("issuePriceBand") or "")
    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", band)]
    if not numbers:
        return None, None
    return min(numbers), max(numbers)


def normalise_upstox(row: dict) -> dict:
    low, high = _price_band(row)
    return {
        "name": re.sub(r"\s+IPO$", "", str(row.get("name") or "").strip()),
        "symbol": (row.get("symbol") or "").strip() or None,
        "status": str(row.get("status") or "upcoming").lower(),
        "segment": "sme" if str(row.get("issue_type") or "").lower() == "sme" else "mainboard",
        "industry": row.get("industry") or None,
        "price_min": low or None,
        "price_max": high or None,
        "issue_size_cr": _num(row.get("issue_size")),
        "open_date": _date(row.get("bidding_start_date")),
        "close_date": _date(row.get("bidding_end_date")),
        "subscription_x": _num(row.get("total_subscription")),
        "source": "upstox",
    }


def normalise_nse(row: dict, today: date | None = None) -> dict | None:
    today = today or date.today()
    name = row.get("companyName") or row.get("company") or row.get("name") or row.get("companyname")
    if not name:
        return None
    open_date = _date(row.get("issueStartDate") or row.get("issueStartdate") or row.get("openDate") or row.get("bidOpenDate"))
    close_date = _date(row.get("issueEndDate") or row.get("issueEnddate") or row.get("closeDate") or row.get("bidCloseDate"))
    low, high = _price_band(row)
    series = str(row.get("series") or row.get("issueType") or "").upper()
    size = _num(row.get("issueSize") or row.get("issue_size"))
    return {
        "name": str(name).strip(),
        "symbol": (row.get("symbol") or "").strip() or None,
        "status": _status(open_date, close_date, today),
        "segment": "sme" if "SME" in series or series == "ST" else "mainboard",
        "industry": row.get("industry") or None,
        "price_min": low,
        "price_max": high,
        # NSE reports issue size in rupees or shares depending on the page; only trust it when it looks like rupees.
        "issue_size_cr": round(size / 1e7, 2) if size and size > 1e7 else None,
        "open_date": open_date,
        "close_date": close_date,
        "subscription_x": _num(row.get("noOfTime") or row.get("subscription") or row.get("totalSubscription")),
        "source": "nse",
    }


def _sort(rows: list[dict]) -> list[dict]:
    dedup: dict[str, dict] = {}
    for row in rows:
        key = (row.get("symbol") or row["name"]).upper()
        if key not in dedup or _STATUS_ORDER.get(row["status"], 9) < _STATUS_ORDER.get(dedup[key]["status"], 9):
            dedup[key] = row
    return sorted(dedup.values(), key=lambda r: (_STATUS_ORDER.get(r["status"], 9), r.get("close_date") or r.get("open_date") or "9999"))


# ── fetching ──────────────────────────────────────────────────────────────

async def _from_upstox(token: str) -> list[dict]:
    rows: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0, headers={"Accept": "application/json", "Authorization": f"Bearer {token}"}) as client:
        for status in ("open", "upcoming"):
            for page in range(1, 4):
                response = await client.get(UPSTOX_URL, params={"status": status, "page_number": page, "records": 30})
                response.raise_for_status()
                payload = response.json()
                rows.extend(normalise_upstox(r) for r in payload.get("data") or [] if isinstance(r, dict))
                pages = ((payload.get("meta_data") or {}).get("page") or {}).get("total_pages") or 1
                if page >= pages:
                    break
    return rows


async def _from_nse() -> list[dict]:
    rows: list[dict] = []
    async with httpx.AsyncClient(timeout=10.0, headers=_BROWSER, follow_redirects=True) as client:
        await client.get(NSE_HOME, headers={**_BROWSER, "Accept": "text/html"})  # sets the session cookies
        for url in NSE_ENDPOINTS:
            response = await client.get(url, headers={**_BROWSER, "Referer": NSE_HOME})
            response.raise_for_status()
            payload = response.json()
            items = payload if isinstance(payload, list) else (payload.get("data") or [])
            for item in items:
                if isinstance(item, dict):
                    row = normalise_nse(item)
                    if row:
                        rows.append(row)
    return rows


async def calendar(force: bool = False) -> dict:
    """{"ipos": [...], "source": ..., "as_of": ...} - cached for 30 minutes."""
    if not force:
        cached = store.get(CACHE_KEY)
        if cached:
            return json.loads(cached)
    token = get_settings().upstox_access_token
    rows, source, errors = [], None, []
    if token:
        try:
            rows, source = await _from_upstox(token), "Upstox"
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"upstox:{type(exc).__name__}")
    if not rows:
        try:
            rows, source = await _from_nse(), "NSE"
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"nse:{type(exc).__name__}")
    if not rows and errors:
        logger.warning(json.dumps({"event": "ipo_feed_unavailable", "errors": errors}))
        raise IpoUnavailable("IPO data is unavailable right now")
    payload = {"ipos": _sort(rows), "source": source, "as_of": datetime.now().isoformat(timespec="minutes")}
    store.set(CACHE_KEY, json.dumps(payload), CACHE_TTL_S)
    return payload


def filter_ipos(rows: list[dict], status: str = "all", segment: str = "all") -> list[dict]:
    return [r for r in rows
            if (status == "all" or r["status"] == status) and (segment == "all" or r["segment"] == segment)]
