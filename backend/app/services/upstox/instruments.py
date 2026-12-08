"""Map Tiberius symbols (Yahoo style: RELIANCE.NS, RELIANCE.BO, ^NSEI) to
Upstox instrument keys (NSE_EQ|INE002A01018, BSE_INDEX|SENSEX, ...).

Upstox publishes its instrument master every morning as gzipped JSON. The
NSE and BSE files include every futures and options contract, so they are
large: this streams them object by object and keeps only equities and
indices, then caches the small result on disk for the day.
"""

from __future__ import annotations

import gzip
import io
import json
import logging
import os
import tempfile
import time
from pathlib import Path

import httpx

logger = logging.getLogger("tiberius.upstox.instruments")

MASTER_URLS = {
    "NSE": "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz",
    "BSE": "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz",
}
KEEP_SEGMENTS = {"NSE_EQ", "BSE_EQ", "NSE_INDEX", "BSE_INDEX"}
CACHE_FILE = Path(__file__).resolve().parents[3] / "data" / "upstox_instruments.json"


def cache_file() -> Path:
    """backend/data when it's writable; otherwise the system temp folder.
    Serverless hosts (Vercel, Lambda) mount the code read-only and allow only /tmp."""
    for folder in (CACHE_FILE.parent, Path(tempfile.gettempdir()) / "tiberius"):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if os.access(folder, os.W_OK):
                return folder / CACHE_FILE.name
        except OSError:
            continue
    raise OSError("no writable folder for the Upstox instrument cache")
CACHE_HOURS = 20

# Yahoo index symbol -> (segment, names Upstox may use for it). Matched case-insensitively
# against the master's name and trading_symbol, so a renamed index degrades to "not streamed".
INDEX_SYMBOLS: dict[str, tuple[str, tuple[str, ...]]] = {
    "^NSEI": ("NSE_INDEX", ("Nifty 50", "NIFTY")),
    "^BSESN": ("BSE_INDEX", ("SENSEX", "S&P BSE SENSEX", "BSE SENSEX")),
    "^NSEBANK": ("NSE_INDEX", ("Nifty Bank", "BANKNIFTY")),
    "^CNXIT": ("NSE_INDEX", ("Nifty IT",)),
    "^CNXAUTO": ("NSE_INDEX", ("Nifty Auto",)),
    "^CNXPHARMA": ("NSE_INDEX", ("Nifty Pharma",)),
    "^CNXFMCG": ("NSE_INDEX", ("Nifty FMCG",)),
    "^CNXMETAL": ("NSE_INDEX", ("Nifty Metal",)),
    "^CNXREALTY": ("NSE_INDEX", ("Nifty Realty",)),
    "^CNXENERGY": ("NSE_INDEX", ("Nifty Energy",)),
    "^CNXPSUBANK": ("NSE_INDEX", ("Nifty PSU Bank",)),
    "^CNXMEDIA": ("NSE_INDEX", ("Nifty Media",)),
    "^CNXFIN": ("NSE_INDEX", ("Nifty Fin Service", "Nifty Financial Services", "FINNIFTY")),
    "^NSEMDCP50": ("NSE_INDEX", ("Nifty Midcap 50",)),
    "^INDIAVIX": ("NSE_INDEX", ("India VIX", "INDIA VIX")),
    "^BSEBANKEX": ("BSE_INDEX", ("BANKEX", "S&P BSE BANKEX", "BSE BANKEX")),
}


def iter_json_array(stream: io.BufferedIOBase, chunk_size: int = 1 << 16):
    """Yield the objects of a top-level JSON array without loading it whole."""
    decoder = json.JSONDecoder()
    buffer = ""
    started = False
    while True:
        chunk = stream.read(chunk_size)
        if chunk:
            buffer += chunk.decode("utf-8", "replace") if isinstance(chunk, bytes) else chunk
        while True:
            stripped = buffer.lstrip(" \t\r\n,")
            if not started:
                if not stripped:
                    break
                if stripped[0] != "[":
                    raise ValueError("instrument file is not a JSON array")
                stripped = stripped[1:]
                started = True
                buffer = stripped
                continue
            if stripped.startswith("]"):
                return
            if not stripped:
                buffer = ""
                break
            try:
                obj, end = decoder.raw_decode(stripped)
            except json.JSONDecodeError:
                buffer = stripped
                break  # need more data
            yield obj
            buffer = stripped[end:]
        if not chunk:
            return


def compact(records) -> dict:
    """Keep only what's needed to resolve keys: equities by symbol and ISIN, indices by name."""
    nse_eq, bse_eq, bse_isin, indices = {}, {}, {}, []
    for r in records:
        segment = r.get("segment")
        if segment not in KEEP_SEGMENTS:
            continue
        key = r.get("instrument_key")
        if not key:
            continue
        symbol = str(r.get("trading_symbol") or r.get("tradingsymbol") or "").upper()
        if segment == "NSE_EQ":
            if symbol:
                nse_eq[symbol] = {"key": key, "isin": r.get("isin"), "name": r.get("name")}
        elif segment == "BSE_EQ":
            if symbol:
                bse_eq[symbol] = {"key": key, "isin": r.get("isin"), "name": r.get("name")}
            if r.get("isin"):
                bse_isin[r["isin"]] = key
        else:
            indices.append({"segment": segment, "key": key, "name": r.get("name") or "", "symbol": symbol})
    return {"nse_eq": nse_eq, "bse_eq": bse_eq, "bse_isin": bse_isin, "indices": indices, "built_at": time.time()}


class Resolver:
    def __init__(self, data: dict) -> None:
        self.data = data
        self._index_keys: dict[str, str] = {}
        by_name = {}
        for row in data.get("indices", []):
            for label in (row["name"], row["symbol"]):
                if label:
                    by_name[(row["segment"], label.strip().lower())] = row["key"]
        for symbol, (segment, names) in INDEX_SYMBOLS.items():
            for name in names:
                key = by_name.get((segment, name.lower()))
                if key:
                    self._index_keys[symbol] = key
                    break
        self._reverse: dict[str, str] = {}

    def key_for(self, symbol: str) -> str | None:
        symbol = symbol.upper()
        key = None
        if symbol in self._index_keys:
            key = self._index_keys[symbol]
        elif symbol.endswith(".NS"):
            row = self.data["nse_eq"].get(symbol[:-3])
            key = row["key"] if row else None
        elif symbol.endswith(".BO"):
            base = symbol[:-3]
            row = self.data["bse_eq"].get(base)
            if row:
                key = row["key"]
            else:  # BSE trading symbols can differ - fall back to the same company's ISIN
                nse = self.data["nse_eq"].get(base)
                key = self.data["bse_isin"].get(nse["isin"]) if nse and nse.get("isin") else None
        if key:
            self._reverse[key] = symbol
        return key

    def symbol_for(self, key: str) -> str | None:
        return self._reverse.get(key)

    @property
    def size(self) -> int:
        return len(self.data.get("nse_eq", {})) + len(self.data.get("bse_eq", {})) + len(self.data.get("indices", []))


_resolver: Resolver | None = None


async def _download(client: httpx.AsyncClient, exchanges: tuple[str, ...] = ("NSE", "BSE")) -> dict:
    records: list[dict] = []
    for exchange, url in MASTER_URLS.items():
        if exchange not in exchanges:
            continue
        tmp = cache_file().with_name(f"upstox_{exchange}.json.gz.part")
        async with client.stream("GET", url, timeout=120.0) as response:
            response.raise_for_status()
            with tmp.open("wb") as handle:
                async for chunk in response.aiter_bytes():
                    handle.write(chunk)
        with gzip.open(tmp, "rb") as raw:
            part = compact(iter_json_array(raw))
        tmp.unlink(missing_ok=True)
        records.append(part)
        logger.info("Upstox %s instruments: %d equities, %d indices", exchange,
                    len(part["nse_eq"]) + len(part["bse_eq"]), len(part["indices"]))
    merged = {"nse_eq": {}, "bse_eq": {}, "bse_isin": {}, "indices": [], "built_at": time.time()}
    for part in records:
        merged["nse_eq"].update(part["nse_eq"])
        merged["bse_eq"].update(part["bse_eq"])
        merged["bse_isin"].update(part["bse_isin"])
        merged["indices"].extend(part["indices"])
    return merged


_nse_only: Resolver | None = None


def _cache_path(exchanges: tuple[str, ...]) -> Path:
    path = cache_file()
    return path if set(exchanges) >= set(MASTER_URLS) else path.with_name(f"upstox_instruments_{'_'.join(exchanges).lower()}.json")


def current() -> Resolver | None:
    """Whatever resolver is already in memory (never downloads)."""
    return _resolver or _nse_only


async def load_nse(client: httpx.AsyncClient | None = None) -> Resolver:
    """NSE equities and indices only - a much smaller download, enough for live NSE quotes on serverless hosts."""
    global _nse_only
    if _resolver and time.time() - _resolver.data.get("built_at", 0) < CACHE_HOURS * 3600:
        return _resolver
    if _nse_only and time.time() - _nse_only.data.get("built_at", 0) < CACHE_HOURS * 3600:
        return _nse_only
    path = _cache_path(("NSE",))
    try:
        data = json.loads(path.read_text())
        if time.time() - data.get("built_at", 0) < CACHE_HOURS * 3600:
            _nse_only = Resolver(data)
            return _nse_only
    except (OSError, ValueError):
        pass
    owns = client is None
    client = client or httpx.AsyncClient()
    try:
        data = await _download(client, ("NSE",))
    finally:
        if owns:
            await client.aclose()
    try:
        path.write_text(json.dumps(data, separators=(",", ":")))
    except OSError as exc:
        logger.warning("could not cache NSE instruments (%s)", exc)
    _nse_only = Resolver(data)
    return _nse_only


async def load(client: httpx.AsyncClient | None = None, *, force: bool = False) -> Resolver:
    """The resolver, from today's disk cache when fresh, else downloaded once."""
    global _resolver
    if _resolver and not force and time.time() - _resolver.data.get("built_at", 0) < CACHE_HOURS * 3600:
        return _resolver
    if not force:
        try:
            data = json.loads(cache_file().read_text())
            if time.time() - data.get("built_at", 0) < CACHE_HOURS * 3600:
                _resolver = Resolver(data)
                return _resolver
        except (OSError, ValueError):
            pass
    owns = client is None
    client = client or httpx.AsyncClient()
    try:
        data = await _download(client)
    finally:
        if owns:
            await client.aclose()
    try:
        cache_file().write_text(json.dumps(data, separators=(",", ":")))
    except OSError as exc:   # a cache is an optimisation - never a reason to stop the feed
        logger.warning("could not cache Upstox instruments (%s); they stay in memory", exc)
    _resolver = Resolver(data)
    return _resolver


def set_resolver(resolver: Resolver | None) -> None:
    """For tests and for reuse after a download elsewhere."""
    global _resolver
    _resolver = resolver
