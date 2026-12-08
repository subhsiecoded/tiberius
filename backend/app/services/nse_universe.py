import csv
import io
import logging
import time

import httpx

logger = logging.getLogger("tiberius.nse_universe")

EQUITY_LIST_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}

REFRESH_INTERVAL_SECONDS = 24 * 60 * 60


def parse_equity_csv(raw_csv: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(raw_csv))
    if reader.fieldnames is None:
        return []
    normalized_fields = {f: f.strip().upper() for f in reader.fieldnames}

    rows = []
    for raw_row in reader:
        row = {normalized_fields[k]: (v.strip() if v else v) for k, v in raw_row.items() if k in normalized_fields}
        symbol = row.get("SYMBOL")
        name = row.get("NAME OF COMPANY")
        if not symbol or not name:
            continue
        rows.append(
            {
                "symbol": symbol,
                "ticker": f"{symbol}.NS",
                "name": name,
                "series": row.get("SERIES"),
                "isin": row.get("ISIN NUMBER"),
            }
        )
    return rows


class NseUniverse:
    def __init__(self) -> None:
        self._rows: list[dict] = []
        self._fetched_at: float = 0.0

    def is_loaded(self) -> bool:
        return bool(self._rows)

    async def ensure_loaded(self) -> None:
        if self._rows and (time.time() - self._fetched_at) < REFRESH_INTERVAL_SECONDS:
            return
        async with httpx.AsyncClient(headers=_HEADERS, timeout=15.0) as client:
            resp = await client.get(EQUITY_LIST_URL)
            resp.raise_for_status()
        rows = parse_equity_csv(resp.text)
        if not rows:
            if self._rows:
                logger.warning("NSE equity list fetch returned no rows - keeping previous cache")
                return
            raise ValueError("NSE equity list parsed to zero rows - format may have changed")
        self._rows = rows
        self._fetched_at = time.time()
        logger.info("loaded %d NSE-listed equities", len(rows))

    def all(self, series: str | None = "EQ") -> list[dict]:
        if series is None:
            return list(self._rows)
        return [r for r in self._rows if r["series"] == series]

    def search(self, query: str, limit: int = 20, series: str | None = "EQ") -> list[dict]:
        q = query.strip().upper()
        if not q:
            return []
        candidates = self.all(series=series)
        starts = [r for r in candidates if r["symbol"].startswith(q)]
        contains = [
            r
            for r in candidates
            if r not in starts and (q in r["symbol"] or q in r["name"].upper())
        ]
        return (starts + contains)[:limit]

    def get(self, symbol: str) -> dict | None:
        symbol = symbol.upper()
        for row in self._rows:
            if row["symbol"] == symbol:
                return row
        return None


universe = NseUniverse()


if __name__ == "__main__":
    sample_csv = (
        "SYMBOL,NAME OF COMPANY,SERIES,DATE OF LISTING,PAID UP VALUE,MARKET LOT,ISIN NUMBER,FACE VALUE\n"
        "RELIANCE,Reliance Industries Limited,EQ,29-NOV-95,10,1,INE002A01018,10\n"
        "TCS,Tata Consultancy Services Limited,EQ,25-AUG-04,1,1,INE467B01029,1\n"
        "SUZLON,Suzlon Energy Limited,BE,19-OCT-05,2,1,INE040H01021,2\n"
    )
    rows = parse_equity_csv(sample_csv)
    assert len(rows) == 3, rows
    assert rows[0] == {
        "symbol": "RELIANCE",
        "ticker": "RELIANCE.NS",
        "name": "Reliance Industries Limited",
        "series": "EQ",
        "isin": "INE002A01018",
    }, rows[0]
    print("OK: parses NSE's documented column layout correctly")

    u = NseUniverse()
    u._rows = rows
    u._fetched_at = time.time()

    assert [r["symbol"] for r in u.all()] == ["RELIANCE", "TCS"], "EQ-series filter should exclude SUZLON (BE)"
    print("OK: series filter works (EQ-only by default)")

    assert [r["symbol"] for r in u.all(series=None)] == ["RELIANCE", "TCS", "SUZLON"]
    print("OK: series=None returns every series")

    results = u.search("TCS")
    assert results and results[0]["symbol"] == "TCS"
    print("OK: exact-prefix search finds TCS")

    results2 = u.search("reliance")
    assert any(r["symbol"] == "RELIANCE" for r in results2)
    print("OK: case-insensitive name search finds RELIANCE")

    assert u.search("nonexistentxyz") == []
    print("OK: no-match search returns empty, not an error")

    assert u.get("TCS")["ticker"] == "TCS.NS"
    assert u.get("NOPE") is None
    print("OK: get() resolves a known symbol and returns None for an unknown one")

    print("ALL NSE UNIVERSE CHECKS PASSED")
