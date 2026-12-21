import asyncio
import hashlib
import html
import json
import logging
import math
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlparse

import httpx

from app.config import get_settings
from app.services import linkguard

logger = logging.getLogger("tiberius.news")
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"}

FEEDS = [
    ("Mint", "livemint.com", "https://www.livemint.com/rss/markets"),
    ("Business Standard", "business-standard.com", "https://www.business-standard.com/rss/markets-106.rss"),
    ("Economic Times", "economictimes.indiatimes.com", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times", "economictimes.indiatimes.com", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
    ("BusinessLine", "thehindubusinessline.com", "https://www.thehindubusinessline.com/markets/feeder/default.rss"),
    ("CNBC-TV18", "cnbctv18.com", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
]
POOL_TTL = 300
KEEP_SECONDS = 7 * 24 * 3600
POOL_CAP = 5000

_pool: dict[str, dict] = {}
_state = {"at": 0.0, "feeds": {}, "tagger_at": 0.0}
_lock = asyncio.Lock()

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_WORD = re.compile(r"[a-z0-9]+")
STOP = set("""a an the and or of to in on for with by at from as is are was were be been it its this that these those
after before over under into amid about than then up down out off new says said will may can could would should
how why what who when where which while shares share stock stocks market markets today live news check price
target buy sell rs crore lakh per cent percent india indian nse bse sensex nifty points top key day week""".split())

POSITIVE = {"surge": 2, "surges": 2, "soar": 2, "soars": 2, "rally": 1.5, "rallies": 1.5, "jump": 1.5, "jumps": 1.5,
            "gain": 1, "gains": 1, "rise": 1, "rises": 1, "climb": 1, "climbs": 1, "advance": 1, "advances": 1,
            "upgrade": 2, "upgrades": 2, "upgraded": 2, "beat": 1.5, "beats": 1.5, "record": 1, "high": 0.5,
            "highs": 0.5, "bullish": 1.5, "outperform": 1.5, "wins": 1.5, "win": 1, "bags": 1.5, "order": 0.5,
            "approval": 1.5, "approves": 1, "buyback": 1, "dividend": 0.5, "profit": 0.5, "growth": 0.5, "strong": 1,
            "robust": 1, "expansion": 1, "recovers": 1, "rebound": 1.5, "rebounds": 1.5, "boost": 1, "boosts": 1}
NEGATIVE = {"plunge": 2, "plunges": 2, "crash": 2.5, "crashes": 2.5, "tank": 2, "tanks": 2, "slump": 2, "slumps": 2,
            "fall": 1, "falls": 1, "drop": 1, "drops": 1, "decline": 1, "declines": 1, "slide": 1.5, "slides": 1.5,
            "downgrade": 2, "downgrades": 2, "downgraded": 2, "miss": 1.5, "misses": 1.5, "loss": 1, "losses": 1,
            "weak": 1, "bearish": 1.5, "selloff": 2, "sell-off": 2, "probe": 1.5, "raid": 2, "raids": 2, "penalty": 1.5,
            "fine": 0.5, "fraud": 2.5, "default": 2, "resigns": 1.5, "resignation": 1.5, "lawsuit": 1.5, "ban": 1.5,
            "slashes": 1, "cut": 0.5, "cuts": 0.5, "low": 0.5, "lows": 0.5, "warning": 1, "concerns": 1, "fears": 1,
            "pressure": 0.5, "volatile": 0.5, "tumble": 2, "tumbles": 2, "sinks": 1.5, "sink": 1.5}

TOPICS = [
    ("RBI and interest rates", r"\b(RBI|repo rate|rate cut|rate hike|monetary policy|MPC)\b"),
    ("Foreign investors (FII/FPI)", r"\b(FIIs?|FPIs?|foreign (portfolio )?investors?)\b"),
    ("Crude oil", r"\b(crude|Brent|oil prices?|OPEC)\b"),
    ("Rupee and dollar", r"\b(rupee|USD/INR|dollar index)\b"),
    ("US Fed and Wall Street", r"\b(Fed|Federal Reserve|Wall Street|Nasdaq|Dow|S&P 500)\b"),
    ("IPOs and listings", r"\b(IPOs?|listing|GMP|grey market)\b"),
    ("Quarterly results", r"\b(Q[1-4] (results|earnings)|quarterly results|earnings|net profit)\b"),
    ("Gold and silver", r"\b(gold|silver|bullion)\b"),
    ("SEBI and regulation", r"\b(SEBI|regulator|circular)\b"),
    ("Tariffs and trade", r"\b(tariffs?|trade deal|trade war|exports?|imports?)\b"),
    ("Inflation and growth", r"\b(inflation|CPI|WPI|GDP)\b"),
    ("Derivatives and expiry", r"\b(F&O|expiry|options|derivatives)\b"),
]
_TOPIC_RE = [(label, re.compile(rx, re.IGNORECASE if label not in ("US Fed and Wall Street",) else 0)) for label, rx in TOPICS]

ALIASES = {
    "RELIANCE.NS": ["Reliance Industries", "RIL"], "TCS.NS": ["TCS", "Tata Consultancy Services"],
    "HDFCBANK.NS": ["HDFC Bank"], "ICICIBANK.NS": ["ICICI Bank"], "SBIN.NS": ["SBI", "State Bank of India"],
    "INFY.NS": ["Infosys"], "HINDUNILVR.NS": ["HUL", "Hindustan Unilever"], "ITC.NS": ["ITC"],
    "LT.NS": ["L&T", "Larsen & Toubro"], "BHARTIARTL.NS": ["Bharti Airtel", "Airtel"],
    "KOTAKBANK.NS": ["Kotak Mahindra Bank", "Kotak Bank"], "AXISBANK.NS": ["Axis Bank"],
    "BAJFINANCE.NS": ["Bajaj Finance"], "BAJAJFINSV.NS": ["Bajaj Finserv"], "MARUTI.NS": ["Maruti Suzuki", "Maruti"],
    "M&M.NS": ["M&M", "Mahindra & Mahindra"], "SUNPHARMA.NS": ["Sun Pharma"], "TITAN.NS": ["Titan"],
    "ULTRACEMCO.NS": ["UltraTech Cement", "UltraTech"], "ASIANPAINT.NS": ["Asian Paints"], "NESTLEIND.NS": ["Nestle India"],
    "WIPRO.NS": ["Wipro"], "HCLTECH.NS": ["HCLTech", "HCL Tech", "HCL Technologies"], "TECHM.NS": ["Tech Mahindra"],
    "ONGC.NS": ["ONGC"], "NTPC.NS": ["NTPC"], "POWERGRID.NS": ["Power Grid"], "COALINDIA.NS": ["Coal India"],
    "ADANIENT.NS": ["Adani Enterprises"], "ADANIPORTS.NS": ["Adani Ports"], "ETERNAL.NS": ["Eternal", "Zomato"],
    "PAYTM.NS": ["Paytm"], "NYKAA.NS": ["Nykaa"], "LICI.NS": ["LIC", "Life Insurance Corporation"],
    "DMART.NS": ["DMart", "Avenue Supermarts"], "IRCTC.NS": ["IRCTC"], "HAL.NS": ["HAL", "Hindustan Aeronautics"],
    "BEL.NS": ["BEL", "Bharat Electronics"], "JIOFIN.NS": ["Jio Financial"], "TATASTEEL.NS": ["Tata Steel"],
    "JSWSTEEL.NS": ["JSW Steel"], "HINDALCO.NS": ["Hindalco"], "VEDL.NS": ["Vedanta"], "DRREDDY.NS": ["Dr Reddy's", "Dr. Reddy's"],
    "CIPLA.NS": ["Cipla"], "BAJAJ-AUTO.NS": ["Bajaj Auto"], "HEROMOTOCO.NS": ["Hero MotoCorp"],
    "EICHERMOT.NS": ["Eicher Motors", "Royal Enfield"], "INDIGO.NS": ["IndiGo", "InterGlobe Aviation"],
    "SWIGGY.NS": ["Swiggy"], "TATAPOWER.NS": ["Tata Power"], "BPCL.NS": ["BPCL"], "IOC.NS": ["Indian Oil", "IOC"],
    "GAIL.NS": ["GAIL"], "BHEL.NS": ["BHEL"], "SAIL.NS": ["SAIL"], "IDEA.NS": ["Vodafone Idea", "Vi"],
    "YESBANK.NS": ["Yes Bank"], "PNB.NS": ["PNB", "Punjab National Bank"], "BANKBARODA.NS": ["Bank of Baroda"],
    "INDUSINDBK.NS": ["IndusInd Bank"], "TRENT.NS": ["Trent"], "DIXON.NS": ["Dixon Technologies", "Dixon"],
    "TMPV.NS": ["Tata Motors PV", "Tata Motors Passenger Vehicles"], "TMCV.NS": ["Tata Motors CV", "Tata Motors Commercial Vehicles"],
    "MOTILALOFS.NS": ["Motilal Oswal"], "NUVAMA.NS": ["Nuvama"], "ANANDRATHI.NS": ["Anand Rathi"],
}
AMBIGUOUS = {"Tata Motors"}
BROKERS = {"JMFINANCIL.NS", "IIFL.NS", "MOTILALOFS.NS", "NUVAMA.NS", "ANANDRATHI.NS", "ANGELONE.NS"}
_BROKER_AFTER = re.compile(r"^(\s*['’]s\b|\s+(has|have|is|sees|says|said|expects|estimates?|projects?|initiates?|upgrades?|"
                           r"downgrades?|downgraded|upgraded|maintains?|maintained|retains?|assigns?|flags?|highlights?|positive|bullish|bearish|"
                           r"recommends?|identif\w*|projected|projections?|picks?|prefers?|lists?|believes?|notes?|noted|"
                           r"initiated|values?|valued|"
                           r"analysts?|research|Securities|Institutional|Equities|Capital|Wealth|Broking|target|rates|likes)\b)")
_BROKER_BEFORE = re.compile(r"(\b(per|by|from|says|said|according to|An|an)\s+)$")
EXCLUDE_AFTER = {
    "SBIN.NS": re.compile(r"^\s*(Cards?|Life|Securities|Mutual|MF|Funds?|Caps?|General|Pension|Global)\b"),
    "MCX.NS": re.compile(r"^\s*(gold|silver|crude|copper|zinc|aluminium|nickel|natural gas|futures|rates?|prices?)\b", re.IGNORECASE),
    "HDFCBANK.NS": re.compile(r"^\s*(Securities|Mutual|MF|Life|Ergo)\b"),
    "ICICIBANK.NS": re.compile(r"^\s*(Securities|Prudential|Lombard|Direct)\b"),
    "KOTAKBANK.NS": re.compile(r"^\s*(Securities|Mutual|Institutional)\b"),
}
EXCLUDE_BEFORE = {"MCX.NS": re.compile(r"\b(on|in|at) (the )?$", re.IGNORECASE),
                  "BANKINDIA.NS": re.compile(r"\b(Reserve|Central|State|Exim|Export-Import|Development|Industrial|Small Industries Development)\s+$")}
SYMBOL_STOP = set("""IT IPO GST RBI USD INR CEO CFO NSE BSE EV AI FII DII FPI GDP CPI WPI SEBI US UK EU IMF FY PSU MF SIP ETF
AUM NAV EPS PAT YOY QOQ MD NIFTY SENSEX OFS NCD NBFC MSCI FTSE OMC LPG CNG GIFT ICE ESG ATM OTM ITM VIX PCR OI GMP SME
REIT INVIT FDI MPC NPA CASA EBITDA PE PB ROE ROCE CAGR LIVE NEWS""".split())
_SUFFIX = re.compile(r"\s*(Ltd\.?|Limited\.?)\s*$", re.IGNORECASE)


def clean_text(text: str | None, limit: int = 300) -> str:
    text = html.unescape(_TAG.sub(" ", html.unescape(text or "")))
    text = _WS.sub(" ", re.sub("\\s*\u2014\\s*", " - ", text)).strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "..."


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def item_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:14]


def host_ok(url: str, domain: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == domain or host.endswith("." + domain)


def parse_feed(xml_text: str, publisher: str, domain: str, now: float | None = None) -> list[dict]:
    if re.search(r"<!DOCTYPE|<!ENTITY", xml_text[:4000], re.IGNORECASE):
        raise ValueError("unexpected DTD in feed")
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    now = now or time.time()
    out = []
    for item in root.iter("item"):
        title = clean_text(item.findtext("title"), 300)
        link = (item.findtext("link") or "").strip()
        if not title or not linkguard.safe_http_url(link) or not host_ok(link, domain):
            continue
        try:
            dt = parsedate_to_datetime(item.findtext("pubDate") or "")
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
        except (TypeError, ValueError):
            continue
        ts = dt.timestamp()
        if ts > now + 900 or ts < now - KEEP_SECONDS:
            continue
        summary = clean_text(item.findtext("description"), 320)
        if summary.lower() == title.lower():
            summary = ""
        out.append({"id": item_id(link), "title": title, "url": link, "publisher": publisher, "ts": ts,
                    "published": _iso(dt), "summary": summary})
    return out


class Tagger:
    def __init__(self, members: dict[str, dict]):
        self.names: dict[str, str] = {}
        self.industry: dict[str, str] = {}
        phrases: list[tuple[str, str, bool]] = []
        for sym, info in members.items():
            name = (info or {}).get("name") or sym
            self.names[sym] = _SUFFIX.sub("", name).strip()
            self.industry[sym] = (info or {}).get("industry") or "Other"
            base = re.sub(r"\s*\(India\)$", "", self.names[sym]).strip()
            if len(base) >= 4 and base not in AMBIGUOUS:
                phrases.append((base, sym, False))
            for alias in ALIASES.get(sym, []):
                phrases.append((alias, sym, alias.isupper()))
            short = sym.split(".")[0]
            if len(short) >= 3 and short.isalpha() and short not in SYMBOL_STOP:
                phrases.append((short, sym, True))
        seen, uniq = set(), []
        for phrase, sym, exact in sorted(phrases, key=lambda p: -len(p[0])):
            if phrase in seen:
                continue
            seen.add(phrase)
            uniq.append((phrase, sym, exact))
        self.phrases = uniq
        parts = [rf"(?<![\w&]){re.escape(p)}(?![\w&])" for p, _, _ in uniq]
        self.lookup = {p: s for p, s, _ in uniq}
        self.regex = re.compile("|".join(parts)) if parts else None

    def tag(self, text: str) -> list[str]:
        if not self.regex or not text:
            return []
        found: list[str] = []
        for m in self.regex.finditer(text):
            sym = self.lookup.get(m.group(0))
            if not sym or sym in found:
                continue
            after, before = text[m.end():m.end() + 40], text[max(0, m.start() - 20):m.start()]
            if (rx := EXCLUDE_AFTER.get(sym)) and rx.search(after):
                continue
            if (rx := EXCLUDE_BEFORE.get(sym)) and rx.search(before):
                continue
            if sym in BROKERS and (_BROKER_AFTER.search(after) or _BROKER_BEFORE.search(before)):
                continue
            found.append(sym)
        return found


def tone(text: str) -> float:
    words = re.findall(r"[a-z][a-z\-]+", (text or "").lower())
    pos = sum(POSITIVE.get(w, 0) for w in words)
    neg = sum(NEGATIVE.get(w, 0) for w in words)
    if pos == neg == 0:
        return 0.0
    return round((pos - neg) / (pos + neg), 2)


def tone_label(score: float | None) -> str:
    if score is None:
        return "neutral"
    return "positive" if score >= 0.25 else "negative" if score <= -0.25 else "neutral"


def tokens(title: str) -> set[str]:
    return {w for w in _WORD.findall(title.lower()) if len(w) >= 3 and w not in STOP}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def cluster(items: list[dict]) -> list[list[dict]]:
    groups: list[tuple[set, set, list[dict]]] = []
    for it in sorted(items, key=lambda x: -x["ts"]):
        tk, tg = tokens(it["title"]), set(it.get("symbols") or [])
        for g_tokens, g_tags, members in groups:
            sim = jaccard(tk, g_tokens)
            if sim >= 0.5 or (tg and tg & g_tags and sim >= 0.3):
                members.append(it)
                g_tokens |= tk
                g_tags |= tg
                break
        else:
            groups.append((set(tk), set(tg), [it]))
    return [m for _, _, m in groups]


async def _members() -> dict[str, dict]:
    from app.services.advisor import market_state
    try:
        return await asyncio.wait_for(market_state.index_members(), 12)
    except Exception as exc:
        logger.info("index members unavailable for tagging: %s", type(exc).__name__)
        from app.services.market_board import constituents
        return {c["symbol"]: {"name": c.get("name"), "industry": c.get("industry")} for c in constituents()}


_tagger: dict = {"t": None}


async def tagger() -> Tagger:
    if _tagger["t"] is None or time.time() - _state["tagger_at"] > 6 * 3600:
        _tagger["t"] = Tagger(await _members())
        _state["tagger_at"] = time.time()
    return _tagger["t"]


def enrich(items: list[dict], tg: Tagger) -> list[dict]:
    for it in items:
        text = f"{it['title']}. {it.get('summary') or ''}"
        it["symbols"] = tg.tag(text)[:6]
        it["title_symbols"] = tg.tag(it["title"])[:4]
        it["tone"] = tone(it["title"] + " " + (it.get("summary") or ""))
        it["topics"] = [label for label, rx in _TOPIC_RE if rx.search(text)]
    return items


async def _fetch(client: httpx.AsyncClient, publisher: str, domain: str, url: str) -> list[dict]:
    started = time.time()
    try:
        response = await client.get(url)
        response.raise_for_status()
        items = await asyncio.to_thread(parse_feed, response.text, publisher, domain)
        _state["feeds"][url] = {"publisher": publisher, "ok": True, "items": len(items), "ms": int(1000 * (time.time() - started)), "at": time.time()}
        return items
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        _state["feeds"][url] = {"publisher": publisher, "ok": False, "error": type(exc).__name__, "at": time.time()}
        logger.info("feed %s failed: %s", publisher, type(exc).__name__)
        return []


async def refresh(force: bool = False) -> None:
    if not force and _pool and time.time() - _state["at"] < POOL_TTL:
        return
    async with _lock:
        if not force and _pool and time.time() - _state["at"] < POOL_TTL:
            return
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=UA) as client:
            batches = await asyncio.gather(*(_fetch(client, p, d, u) for p, d, u in FEEDS))
        tg = await tagger()
        fresh = enrich([it for batch in batches for it in batch], tg)
        for it in fresh:
            _pool.setdefault(it["id"], it).update({k: it[k] for k in ("symbols", "title_symbols", "tone", "topics")})
        cutoff = time.time() - KEEP_SECONDS
        for key in [k for k, v in _pool.items() if v["ts"] < cutoff]:
            _pool.pop(key, None)
        if len(_pool) > POOL_CAP:
            for key in sorted(_pool, key=lambda k: _pool[k]["ts"])[: len(_pool) - POOL_CAP]:
                _pool.pop(key, None)
        _state["at"] = time.time()


def ingest(items: list[dict], tg: Tagger) -> None:
    for it in enrich(items, tg):
        _pool[it["id"]] = it


def public_item(it: dict, names: dict[str, str] | None = None) -> dict:
    names = names or {}
    return {"id": it["id"], "title": it["title"], "url": it["url"], "publisher": it["publisher"], "published": it["published"],
            "summary": it.get("summary") or "", "symbols": [{"symbol": s, "name": names.get(s, s.split(".")[0])} for s in it.get("symbols") or []],
            "tone": tone_label(it.get("tone")), "topics": it.get("topics") or []}


def window(hours: float, now: float | None = None) -> list[dict]:
    now = now or time.time()
    return [it for it in _pool.values() if now - hours * 3600 <= it["ts"] <= now + 900]


def top_stories(hours: float = 24, limit: int = 20, now: float | None = None, names: dict | None = None) -> dict:
    now = now or time.time()
    items = window(hours, now)
    stories = []
    for group in cluster(items):
        outlets = sorted({g["publisher"] for g in group})
        newest = max(g["ts"] for g in group)
        age_h = max(0.0, (now - newest) / 3600)
        score = len(outlets) * 4 + min(len(group), 6) * 0.5 + 3 * math.exp(-age_h / 8)
        lead = sorted(group, key=lambda g: (-len(g.get("summary") or ""), -g["ts"]))[0]
        others = [{"publisher": g["publisher"], "title": g["title"], "url": g["url"]} for g in group if g is not lead][:5]
        stories.append({**public_item(lead, names), "outlets": outlets, "coverage": len(group), "also": others,
                        "latest": _iso(datetime.fromtimestamp(newest, timezone.utc)), "_score": score})
    stories.sort(key=lambda s: -s["_score"])
    for s in stories:
        s.pop("_score", None)
    return {"hours": hours, "stories": stories[:limit], "items_scanned": len(items),
            "outlets": sorted({i["publisher"] for i in items}), "as_of": _iso(datetime.fromtimestamp(now, timezone.utc))}


def trends(hours: float = 24, now: float | None = None, tg: Tagger | None = None, limit: int = 25) -> dict:
    now = now or time.time()
    names = tg.names if tg else {}
    industry = tg.industry if tg else {}
    current = window(hours, now)
    prior = [it for it in _pool.values() if now - 3 * hours * 3600 <= it["ts"] < now - hours * 3600]
    oldest = min((it["ts"] for it in _pool.values()), default=now)
    prior_span = max(0.0, min(2 * hours, (now - hours * 3600 - oldest) / 3600))
    counts: dict[str, dict] = {}
    for it in current:
        for sym in it.get("symbols") or []:
            c = counts.setdefault(sym, {"items": [], "outlets": set()})
            c["items"].append(it)
            c["outlets"].add(it["publisher"])
    prior_counts: dict[str, int] = {}
    for it in prior:
        for sym in it.get("symbols") or []:
            prior_counts[sym] = prior_counts.get(sym, 0) + 1
    rows = []
    for sym, c in counts.items():
        n = len(c["items"])
        base = prior_counts.get(sym, 0) / (prior_span / hours) if prior_span >= hours / 2 else None
        tones = [i["tone"] for i in c["items"]]
        avg = round(sum(tones) / len(tones), 2)
        latest = max(c["items"], key=lambda i: i["ts"])
        rows.append({"symbol": sym, "name": names.get(sym, sym.split(".")[0]), "industry": industry.get(sym),
                     "stories": n, "outlets": len(c["outlets"]),
                     "previous_rate": round(base, 1) if base is not None else None,
                     "change": (round(n / base, 1) if base else None) if base is not None else None,
                     "tone": avg, "tone_label": tone_label(avg),
                     "positive": sum(t >= 0.25 for t in tones), "negative": sum(t <= -0.25 for t in tones),
                     "latest": {"title": latest["title"], "url": latest["url"], "publisher": latest["publisher"], "published": latest["published"]}})
    rows.sort(key=lambda r: (-r["stories"], -r["outlets"], r["name"]))
    topic_rows = []
    for label, _ in TOPICS:
        hits = [it for it in current if label in (it.get("topics") or [])]
        if hits:
            avg = round(sum(i["tone"] for i in hits) / len(hits), 2)
            topic_rows.append({"topic": label, "stories": len(hits), "tone": avg, "tone_label": tone_label(avg),
                               "latest": max(hits, key=lambda i: i["ts"])["title"]})
    topic_rows.sort(key=lambda r: -r["stories"])
    rising = sorted((r for r in rows if r["change"] and r["stories"] >= 3), key=lambda r: -r["change"])[:8]
    return {"hours": hours, "companies": rows[:limit], "rising": rising, "topics": topic_rows,
            "items_scanned": len(current), "outlets": sorted({i["publisher"] for i in current}),
            "baseline_hours": round(prior_span, 1),
            "method": (f"Counts headlines and summaries from {len({i['publisher'] for i in current}) or 'the'} publishers in the last "
                       f"{int(hours)} hours that name a Nifty 500 company. 'vs before' compares with the average rate over the "
                       "previous period. Tone is a word-based score of each headline, not a judgement of the story."),
            "as_of": _iso(datetime.fromtimestamp(now, timezone.utc))}


def matches(symbol: str, now: float | None = None, days: int = 7) -> list[dict]:
    now = now or time.time()
    return sorted((it for it in _pool.values() if symbol in (it.get("symbols") or []) and it["ts"] >= now - days * 86400),
                  key=lambda it: -it["ts"])


def search_pool(query: str, days: int = 7) -> list[dict]:
    words = [w for w in _WORD.findall(query.lower()) if w not in STOP and len(w) >= 2]
    if not words:
        return []
    cutoff = time.time() - days * 86400
    hits = []
    for it in _pool.values():
        hay = (it["title"] + " " + (it.get("summary") or "")).lower()
        if it["ts"] >= cutoff and all(re.search(rf"\b{re.escape(w)}", hay) for w in words):
            hits.append(it)
    return sorted(hits, key=lambda it: -it["ts"])


def parse_wide_feed(xml_text: str, limit: int = 12) -> list[dict]:
    if re.search(r"<!DOCTYPE|<!ENTITY", xml_text[:4000], re.IGNORECASE):
        raise ValueError("unexpected DTD in feed")
    root = ET.fromstring(xml_text.encode())
    out = []
    for item in root.iter("item"):
        title = clean_text(item.findtext("title"), 300)
        link = (item.findtext("link") or "").strip()
        src = item.find("source")
        publisher = clean_text(src.text if src is not None else "", 80)
        home = (src.get("url") if src is not None else "") or ""
        if publisher and title.endswith(" - " + publisher):
            title = title[: -len(publisher) - 3]
        if not title or not publisher or not linkguard.safe_http_url(link) or not linkguard.safe_http_url(home):
            continue
        try:
            dt = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        out.append({"title": title, "publisher": publisher, "home": home, "link": link, "ts": dt.timestamp(), "published": _iso(dt)})
        if len(out) >= limit:
            break
    return out


def go_url(token: str) -> str:
    return f"{get_settings().public_site_url.rstrip('/')}/go/{token}"


async def wide_search(query: str, limit: int = 10) -> list[dict]:
    url = f"https://news.google.com/rss/search?q={quote(query)}+when:7d&hl=en-IN&gl=IN&ceid=IN:en"
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=UA) as client:
        response = await client.get(url)
        response.raise_for_status()
    rows = await asyncio.to_thread(parse_wide_feed, response.text, limit)
    return [{"id": item_id(r["link"]), "title": r["title"], "url": go_url(linkguard.sign(r["link"], r["home"])),
             "publisher": r["publisher"], "published": r["published"], "ts": r["ts"], "summary": ""} for r in rows]


async def company_news(symbol: str, limit: int = 15) -> dict:
    await refresh()
    tg = await tagger()
    own = matches(symbol)
    items = [public_item(i, tg.names) for i in own[:limit]]
    if len(items) < 5:
        name = tg.names.get(symbol) or symbol.split(".")[0]
        try:
            extra = await asyncio.wait_for(wide_search(f'"{name}"', 12), 9)
        except Exception as exc:
            logger.info("wide news search failed: %s", type(exc).__name__)
            extra = []
        seen = {i["title"].lower() for i in items}
        for e in extra:
            if e["title"].lower() not in seen:
                seen.add(e["title"].lower())
                items.append({**{k: e[k] for k in ("id", "title", "url", "publisher", "published", "summary")},
                              "symbols": [{"symbol": symbol, "name": name}], "tone": tone_label(tone(e["title"])), "topics": []})
        items.sort(key=lambda i: i["published"], reverse=True)
    return {"symbol": symbol, "name": tg.names.get(symbol), "items": items[:limit],
            "headline": items[0]["title"] if items else None}


async def search(query: str, limit: int = 8) -> list[dict]:
    await refresh()
    tg = await tagger()
    hits = [public_item(i, tg.names) for i in search_pool(query)[:limit]]
    if len(hits) < 3:
        try:
            extra = await asyncio.wait_for(wide_search(query, limit), 9)
        except Exception:
            extra = []
        seen = {h["title"].lower() for h in hits}
        hits += [{k: e[k] for k in ("id", "title", "url", "publisher", "published", "summary")}
                 for e in extra if e["title"].lower() not in seen][: limit - len(hits)]
    return hits


async def _decode_wide(url: str, client: httpx.AsyncClient) -> str | None:
    m = re.search(r"/articles/([A-Za-z0-9_-]+)", url)
    if not m:
        return None
    gid = m.group(1)
    page = await client.get(f"https://news.google.com/rss/articles/{gid}")
    sig = re.search(r'data-n-a-sg="([^"]+)"', page.text)
    stamp = re.search(r'data-n-a-ts="([^"]+)"', page.text)
    if not sig or not stamp:
        return None
    inner = (f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,'
             f'[1,1,1],1,1,null,0,0,null,0],"{gid}",{stamp.group(1)},"{sig.group(1)}"]')
    resp = await client.post("https://news.google.com/_/DotsSplashUi/data/batchexecute",
                             data={"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])},
                             headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
    return parse_decoded(resp.text)


def parse_decoded(body: str) -> str | None:
    try:
        payload = body.split("\n\n", 1)[1]
        outer = json.loads(payload)[:-2]
        target = json.loads(outer[0][2])[1]
    except (IndexError, ValueError, TypeError, KeyError):
        return None
    if linkguard.safe_http_url(target) and "google." not in (urlparse(target).hostname or ""):
        return target
    return None


_resolved: dict[str, tuple[float, str]] = {}


async def resolve(token: str) -> str | None:
    body = linkguard.verify(token)
    if not body:
        return None
    url, home = body["u"], body.get("h")
    host = (urlparse(url).hostname or "").lower()
    if not host.endswith("news.google.com"):
        return url if linkguard.safe_http_url(url) else None
    if (hit := _resolved.get(url)) and time.time() - hit[0] < 86400:
        return hit[1]
    final = None
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=UA) as client:
            final = await asyncio.wait_for(_decode_wide(url, client), 9)
    except Exception as exc:
        logger.info("link resolve failed: %s", type(exc).__name__)
    final = final or (home if linkguard.safe_http_url(home) else None)
    if final:
        _resolved[url] = (time.time(), final)
        if len(_resolved) > 5000:
            for k in sorted(_resolved, key=lambda k: _resolved[k][0])[:1000]:
                _resolved.pop(k, None)
    return final


def status() -> dict:
    feeds = list(_state["feeds"].values())
    return {"pool": len(_pool), "refreshed_at": _state["at"], "publishers_ok": sorted({f["publisher"] for f in feeds if f.get("ok")}),
            "publishers_failing": sorted({f["publisher"] for f in feeds if not f.get("ok")})}
