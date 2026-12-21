import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import linkguard, newsroom

FIX = Path(__file__).parent / "fixtures" / "news"
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 19, 12, 15, tzinfo=IST).timestamp()
FEEDS = {"et_markets.xml": ("Economic Times", "economictimes.indiatimes.com"),
         "et_stocks.xml": ("Economic Times", "economictimes.indiatimes.com"),
         "business_standard.xml": ("Business Standard", "business-standard.com"),
         "cnbctv18.xml": ("CNBC-TV18", "cnbctv18.com"), "mint.xml": ("Mint", "livemint.com"),
         "businessline.xml": ("BusinessLine", "thehindubusinessline.com")}
MEMBERS = {
    "RELIANCE.NS": {"name": "Reliance Industries Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    "SBIN.NS": {"name": "State Bank of India", "industry": "Financial Services"},
    "BANKINDIA.NS": {"name": "Bank of India", "industry": "Financial Services"},
    "HDFCBANK.NS": {"name": "HDFC Bank Ltd.", "industry": "Financial Services"},
    "LT.NS": {"name": "Larsen & Toubro Ltd.", "industry": "Construction"},
    "M&M.NS": {"name": "Mahindra & Mahindra Ltd.", "industry": "Automobile and Auto Components"},
    "MARUTI.NS": {"name": "Maruti Suzuki India Ltd.", "industry": "Automobile and Auto Components"},
    "INDIANB.NS": {"name": "Indian Bank", "industry": "Financial Services"},
    "BSE.NS": {"name": "BSE Ltd.", "industry": "Capital Markets"},
    "BRIGADE.NS": {"name": "Brigade Enterprises Ltd.", "industry": "Realty"},
    "PATANJALI.NS": {"name": "Patanjali Foods Ltd.", "industry": "Fast Moving Consumer Goods"},
}


@pytest.fixture(autouse=True)
def clean_pool():
    newsroom._pool.clear()
    yield
    newsroom._pool.clear()


def load_all():
    items = []
    for name, (publisher, domain) in FEEDS.items():
        items += newsroom.parse_feed((FIX / name).read_text(), publisher, domain, now=NOW)
    return items


def test_every_publisher_feed_parses_with_direct_links():
    for name, (publisher, domain) in FEEDS.items():
        items = newsroom.parse_feed((FIX / name).read_text(), publisher, domain, now=NOW)
        assert len(items) >= 20, name
        for it in items:
            assert it["url"].startswith("https://") and newsroom.host_ok(it["url"], domain)
            assert it["publisher"] == publisher and "<" not in it["title"] and it["ts"] <= NOW + 900
            assert it["published"].endswith("Z")


def test_feed_rejects_dtd_and_foreign_links():
    with pytest.raises(ValueError):
        newsroom.parse_feed('<!DOCTYPE x [<!ENTITY a "b">]><rss/>', "X", "x.com")
    xml = ("<rss><channel><item><title>Ok</title><link>https://evil.example/a</link>"
           "<pubDate>Fri, 18 Dec 2026 10:00:00 +0530</pubDate></item></channel></rss>")
    assert newsroom.parse_feed(xml, "Mint", "livemint.com", now=NOW) == []


def test_tagger_longest_match_and_case():
    tg = newsroom.Tagger(MEMBERS)
    assert tg.tag("State Bank of India Q3 profit jumps 20%") == ["SBIN.NS"]
    assert tg.tag("Bank of India raises lending rates") == ["BANKINDIA.NS"]
    assert tg.tag("Reserve Bank of India holds the repo rate") == []
    assert tg.tag("Central Bank of India and Bank of India report Q3") == ["BANKINDIA.NS"]
    assert tg.tag("L&T bags mega order; M&M sales rise") == ["LT.NS", "M&M.NS"]
    assert tg.tag("RIL and HDFC Bank lead Sensex gains") == ["RELIANCE.NS", "HDFCBANK.NS"]
    assert tg.tag("Indian banks rally as bond yields ease") == []
    assert tg.tag("BSE raises options transaction fees") == []
    assert tg.tag("Maruti Suzuki India hikes prices") == ["MARUTI.NS"]
    assert tg.names["MARUTI.NS"] == "Maruti Suzuki India"


def test_tagger_skips_subsidiaries_brokers_and_venues():
    members = {**MEMBERS, "JMFINANCIL.NS": {"name": "JM Financial Ltd.", "industry": "Financial Services"},
               "IIFL.NS": {"name": "IIFL Finance Ltd.", "industry": "Financial Services"},
               "MCX.NS": {"name": "Multi Commodity Exchange of India Ltd.", "industry": "Capital Markets"},
               "TMCV.NS": {"name": "Tata Motors Ltd.", "industry": "Capital Goods"},
               "TMPV.NS": {"name": "Tata Motors Passenger Vehicles Ltd.", "industry": "Automobile and Auto Components"}}
    tg = newsroom.Tagger(members)
    assert tg.tag("SBI Cards and SBI Securities rate the IPO neutral") == []
    assert tg.tag("SBI slipped below its 20-DMA") == ["SBIN.NS"]
    assert tg.tag("JM Financial has downgraded Premier Energies") == []
    assert tg.tag("An IIFL estimate puts the gain at 10%") == []
    assert tg.tag("JM Financial Q3 profit jumps 30%") == ["JMFINANCIL.NS"]
    assert tg.tag("JM Financial identifies five picks; a 25% CAGR, JM Financial projected.") == []
    assert tg.tag("Gold, silver rebound on MCX; MCX gold rose 1%") == []
    assert tg.tag("MCX shares hit record high") == ["MCX.NS"]
    assert tg.tag("Tata Motors cars to get costlier") == []
    assert tg.tag("Tata Motors PV signs MoU with Gujarat") == ["TMPV.NS"]


def test_tone_and_topics():
    assert newsroom.tone("Shares surge after strong results beat estimates") > 0.5
    assert newsroom.tone("Stock plunges after fraud probe") < -0.5
    assert newsroom.tone("Company holds AGM") == 0
    tg = newsroom.Tagger(MEMBERS)
    [it] = newsroom.enrich([{"title": "FIIs sell as crude jumps; RBI policy next week", "summary": "", "ts": NOW}], tg)
    assert {"Foreign investors (FII/FPI)", "Crude oil", "RBI and interest rates"} <= set(it["topics"])


def test_cluster_groups_same_story_across_outlets():
    a = {"title": "BSE raises options transaction fees to match NSE", "ts": NOW, "symbols": []}
    b = {"title": "BSE raises transaction fees on options to match NSE charges", "ts": NOW - 60, "symbols": []}
    c = {"title": "Gold prices fall as dollar strengthens", "ts": NOW - 120, "symbols": []}
    groups = newsroom.cluster([a, b, c])
    assert sorted(len(g) for g in groups) == [1, 2]


def test_real_feed_pool_trends_count_correctly():
    tg = newsroom.Tagger(MEMBERS)
    newsroom.ingest(load_all(), tg)
    out = newsroom.trends(24, now=NOW, tg=tg)
    window = [it for it in newsroom._pool.values() if NOW - 86400 <= it["ts"] <= NOW + 900]
    for row in out["companies"]:
        expected = [it for it in window if row["symbol"] in it["symbols"]]
        assert row["stories"] == len(expected)
        assert row["outlets"] == len({it["publisher"] for it in expected})
    assert out["items_scanned"] == len(window)
    top = newsroom.top_stories(24, 10, now=NOW, names=tg.names)
    assert top["stories"] and all(s["url"].startswith("https://") for s in top["stories"])
    assert [s["coverage"] for s in top["stories"]][:1][0] >= 1


def test_linkguard_signs_and_rejects_tampering():
    tok = linkguard.sign("https://www.livemint.com/a", "https://www.livemint.com")
    assert linkguard.verify(tok)["u"] == "https://www.livemint.com/a"
    raw, mac = tok.split(".")
    body = json.loads(linkguard._unb64(raw))
    body["u"] = "https://evil.example"
    forged = linkguard._b64(json.dumps(body, separators=(",", ":")).encode()) + "." + mac
    assert linkguard.verify(forged) is None
    assert linkguard.verify(linkguard.sign("https://x.com/a", ttl=-5)) is None
    assert linkguard.verify("garbage") is None
    assert not linkguard.safe_http_url("javascript:alert(1)") and not linkguard.safe_http_url("http://x.com")


WIDE = """<rss><channel>
<item><title>Brigade Enterprises gets GST relief - Moneycontrol</title>
<link>https://news.google.com/rss/articles/CBMiABC123?oc=5</link>
<pubDate>Fri, 18 Dec 2026 14:30:00 GMT</pubDate>
<source url="https://www.moneycontrol.com">Moneycontrol</source></item>
<item><title>No source item</title><link>https://news.google.com/rss/articles/CBMiXYZ</link>
<pubDate>Fri, 18 Dec 2026 14:30:00 GMT</pubDate></item>
</channel></rss>"""


def test_wide_feed_hides_aggregator_link(monkeypatch):
    rows = newsroom.parse_wide_feed(WIDE)
    assert rows == [{"title": "Brigade Enterprises gets GST relief", "publisher": "Moneycontrol",
                     "home": "https://www.moneycontrol.com", "link": "https://news.google.com/rss/articles/CBMiABC123?oc=5",
                     "ts": rows[0]["ts"], "published": "2026-12-18T14:30:00Z"}]
    token = linkguard.sign(rows[0]["link"], rows[0]["home"])
    url = newsroom.go_url(token)
    assert url.startswith("https://tiberius.vercel.app/go/") and "google" not in url


def test_parse_decoded_accepts_only_publisher_urls():
    good = ')]}\'\n\n' + json.dumps([["wrb.fr", "Fbv4je", json.dumps(["garturlres", "https://www.moneycontrol.com/news/x.html", 1]), None, None, None, "generic"], ["di", 1], ["af.httprm", 1]])
    assert newsroom.parse_decoded(good) == "https://www.moneycontrol.com/news/x.html"
    bad = ')]}\'\n\n' + json.dumps([["wrb.fr", "Fbv4je", json.dumps(["garturlres", "https://news.google.com/x", 1])], ["di"], ["af"]])
    assert newsroom.parse_decoded(bad) is None
    assert newsroom.parse_decoded("nonsense") is None


@pytest.mark.asyncio
async def test_resolve_falls_back_to_publisher_home(monkeypatch):
    async def boom(url, client):
        raise RuntimeError("blocked")
    monkeypatch.setattr(newsroom, "_decode_wide", boom)
    newsroom._resolved.clear()
    tok = linkguard.sign("https://news.google.com/rss/articles/CBMiQQ", "https://www.moneycontrol.com")
    assert await newsroom.resolve(tok) == "https://www.moneycontrol.com"
    direct = linkguard.sign("https://www.livemint.com/market/x.html")
    assert await newsroom.resolve(direct) == "https://www.livemint.com/market/x.html"
    assert await newsroom.resolve("bad.token") is None


@pytest.mark.asyncio
async def test_company_news_prefers_publisher_pool(monkeypatch):
    tg = newsroom.Tagger(MEMBERS)
    monkeypatch.setattr(newsroom, "_tagger", {"t": tg})
    newsroom._state["tagger_at"] = time.time()
    newsroom._state["at"] = time.time()
    newsroom.ingest(load_all(), tg)

    async def no_wide(query, limit=10):
        return []
    monkeypatch.setattr(newsroom, "wide_search", no_wide)
    out = await newsroom.company_news("HDFCBANK.NS")
    assert out["items"] and all("HDFC Bank" in (i["title"] + i["summary"]) for i in out["items"])
    assert all("google" not in i["url"] for i in out["items"])


def test_em_dashes_are_normalised():
    from app.services import branding
    assert newsroom.clean_text("Sensex jumps\u2014IT leads") == "Sensex jumps - IT leads"
    assert branding.scrub("Nifty \u2014 a record") == "Nifty - a record"
