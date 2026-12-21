import test from "node:test";
import assert from "node:assert/strict";
import { Breaker, RateLimiter, SingleFlight, TtlCache, cacheKey, fetchWithRetry, isVendorUrl, matchRoute, scrub, scrubBody, scrubText, sseScrubber, validateQuery } from "../lib/gateway.js";

test("route table allows known endpoints only", () => {
    assert.equal(matchRoute(["market", "board"]).ttl, 400);
    assert.ok(matchRoute(["market", "quote", "RELIANCE.NS"]));
    assert.ok(matchRoute(["market", "stock", "M&M.NS"]));
    assert.ok(matchRoute(["research", "backtest", "^NSEI"]));
    assert.ok(matchRoute(["research", "news", "company", "TCS.NS"]));
    assert.equal(matchRoute(["health", "providers"]), null);
    assert.equal(matchRoute(["research", "news", "open"]), null);
    assert.equal(matchRoute(["orders"]), null);
    assert.equal(matchRoute(["market", ".."]), null);
    assert.equal(matchRoute(["market", "quote", "a/b"]), null);
    assert.equal(matchRoute(["a", "b", "c", "d", "e"]), null);
});

test("scrubbing removes vendor names, keys and links but keeps publishers", () => {
    const input = {
        provider: "upstox", constituents_source: "NSE", detail: "Yahoo Finance timed out; see https://query1.finance.yahoo.com/v7/x",
        items: [
            { headline: "HDFC Bank rallies", url: "https://www.livemint.com/market/x.html", source: "Mint" },
            { headline: "Old", url: "https://news.google.com/rss/articles/abc", source: "Google News" },
            { headline: "Note", url: "https://finnhub.io/api/news?id=1", source: "Finnhub" }
        ],
        feed: { label: "Live exchange stream", stream_error: "Upstox websocket closed" }
    };
    const out = scrub(input);
    assert.equal(out.provider, undefined);
    assert.equal(out.constituents_source, undefined);
    assert.equal(out.detail, "market data timed out; see ");
    assert.equal(out.items[0].url, "https://www.livemint.com/market/x.html");
    assert.equal(out.items[0].source, "Mint");
    assert.equal(out.items[1].url, null);
    assert.equal(out.items[1].source, "market data");
    assert.equal(out.items[2].url, null);
    assert.equal(out.feed.stream_error, "market data websocket closed");
    const text = JSON.stringify(out).toLowerCase();
    for (const word of ["yahoo", "upstox", "finnhub", "google news", "coingecko"])
        assert.ok(!text.includes(word), word);
});

test("scrubBody handles non JSON and bad JSON", () => {
    assert.equal(scrubBody("upstream yahoo error", "text/plain"), "upstream market data error");
    assert.match(scrubBody("{oops", "application/json"), /unreadable/);
    assert.equal(isVendorUrl("https://sub.upstox.com/x"), true);
    assert.equal(isVendorUrl("https://www.business-standard.com/x"), false);
    assert.equal(scrubText("Upstox and Yahoo"), "market data and market data");
});

test("SSE scrubber rewrites complete events across chunk boundaries", async () => {
    const enc = new TextEncoder();
    const parts = ["data: {\"text\":\"per Yah", "oo Finance\"}\n\n", "data: {\"text\":\"ok\"}\n\n"];
    const stream = new ReadableStream({ start(c) { parts.forEach((p) => c.enqueue(enc.encode(p))); c.close(); } }).pipeThrough(sseScrubber());
    const out = await new Response(stream).text();
    assert.equal(out, "data: {\"text\":\"per market data\"}\n\ndata: {\"text\":\"ok\"}\n\n");
});

test("cache serves fresh, then stale within window, then expires", () => {
    const cache = new TtlCache(2, 1000);
    cache.set("a", { body: "1", status: 200 }, 100, 0);
    assert.equal(cache.get("a", 50).fresh, true);
    assert.equal(cache.get("a", 500).fresh, false);
    assert.equal(cache.get("a", 1200), null);
    cache.set("x", { body: "x" }, 100, 0);
    cache.set("y", { body: "y" }, 100, 0);
    cache.set("z", { body: "z" }, 100, 0);
    assert.equal(cache.get("x", 1), null);
    assert.equal(cache.get("z", 1).body, "z");
});

test("single flight coalesces concurrent loads", async () => {
    const sf = new SingleFlight();
    let calls = 0;
    const load = () => new Promise((r) => setTimeout(() => r(++calls), 10));
    const results = await Promise.all([sf.run("k", load), sf.run("k", load), sf.run("k", load)]);
    assert.deepEqual(results, [1, 1, 1]);
    assert.equal(await sf.run("k", load), 2);
});

test("rate limiter refills over time", () => {
    const rl = new RateLimiter(2, 1);
    assert.ok(rl.take("u", 1, 0).ok);
    assert.ok(rl.take("u", 1, 0).ok);
    const blocked = rl.take("u", 1, 0);
    assert.equal(blocked.ok, false);
    assert.equal(blocked.retryAfter, 1);
    assert.ok(rl.take("u", 1, 1000).ok);
    assert.ok(rl.take("other", 1, 0).ok);
});

test("breaker opens after repeated failures and closes after cool down", () => {
    const b = new Breaker(2, 100);
    b.failure(0);
    assert.ok(b.allow(0));
    b.failure(0);
    assert.equal(b.allow(50), false);
    assert.ok(b.allow(100));
    b.success();
    assert.ok(b.allow(0));
});

test("cache keys ignore parameter order and query validation", () => {
    assert.equal(cacheKey("p", new URLSearchParams("b=2&a=1")), cacheKey("p", new URLSearchParams("a=1&b=2")));
    assert.equal(validateQuery(new URLSearchParams("symbols=A")), null);
    assert.equal(validateQuery(new URLSearchParams("Bad-Key=1")).status, 400);
    assert.equal(validateQuery(new URLSearchParams(), "x".repeat(3000)).status, 414);
});

test("fetchWithRetry retries once on 503 then returns", async () => {
    let n = 0;
    const fake = async () => ({ status: ++n === 1 ? 503 : 200 });
    const res = await fetchWithRetry("u", {}, { fetchImpl: fake, delay: () => 0 });
    assert.equal(res.status, 200);
    assert.equal(n, 2);
    let m = 0;
    const failing = async () => { m += 1; throw new TypeError("network"); };
    await assert.rejects(fetchWithRetry("u", {}, { fetchImpl: failing, delay: () => 0 }));
    assert.equal(m, 2);
});

test("em dashes from publishers and the AI become plain hyphens", () => {
    assert.equal(scrubText("Sensex jumps\u2014IT leads"), "Sensex jumps - IT leads");
    assert.equal(scrubText("Nifty \u2014 a record"), "Nifty - a record");
    assert.equal(JSON.stringify(scrub({ a: ["x\u2014y"] })).includes("\u2014"), false);
});
