const SYMBOL = "[A-Za-z0-9.^=&_-]{1,32}";

export const ROUTES = [
    { pattern: /^health$/, ttl: 5000 },
    { pattern: /^market\/quotes$/, ttl: 400 },
    { pattern: /^market\/board$/, ttl: 400 },
    { pattern: /^market\/tape$/, ttl: 400, slow: true, cost: 1, owner: true },
    { pattern: /^market\/movers$/, ttl: 15000 },
    { pattern: /^market\/india\/screener$/, ttl: 30000, slow: true },
    { pattern: /^market\/ipos$/, ttl: 300000 },
    { pattern: new RegExp(`^market\\/quote\\/${SYMBOL}(\\/staleness)?$`), ttl: 400 },
    { pattern: new RegExp(`^market\\/(candles|indicators)\\/${SYMBOL}$`), ttl: 15000 },
    { pattern: new RegExp(`^market\\/news\\/${SYMBOL}$`), ttl: 120000 },
    { pattern: new RegExp(`^market\\/stock\\/${SYMBOL}$`), ttl: 30000 },
    { pattern: /^instruments\/search$/, ttl: 60000 },
    { pattern: /^instruments\/india$/, ttl: 3600000 },
    { pattern: /^ai\/(status|market-state)$/, ttl: 10000, slow: true },
    { pattern: /^ai\/(suggest|advisor)$/, ttl: 30000, slow: true },
    { pattern: /^research\/news\/(top|trends)$/, ttl: 60000 },
    { pattern: /^research\/news\/search$/, ttl: 120000 },
    { pattern: new RegExp(`^research\\/news\\/company\\/${SYMBOL}$`), ttl: 120000 },
    { pattern: /^research\/brief$/, ttl: 60000, slow: true },
    { pattern: /^research\/compare$/, ttl: 300000 },
    { pattern: new RegExp(`^research\\/backtest\\/${SYMBOL}$`), ttl: 300000 },
    { pattern: /^research\/portfolio$/, ttl: 30000 }
];

export const POST_PATHS = new Set(["ai/ask", "ai/ask/stream", "ai/briefing"]);
export const ALLOWED_PARAM = /^[a-z_]{1,32}$/;
export const MAX_QUERY_LENGTH = 2048;

export function matchRoute(parts) {
    if (!Array.isArray(parts) || parts.length === 0 || parts.length > 4)
        return null;
    if (parts.some((p) => typeof p !== "string" || !p || p === "." || p === ".." || p.includes("\\") || p.includes("/")))
        return null;
    const path = parts.join("/");
    const route = ROUTES.find((r) => r.pattern.test(path));
    return route ? { ...route, path } : null;
}

const VENDOR_WORDS = /\b(yahoo\s*!?\s*finance|yahoo|upstox|finnhub|coingecko|google\s+news|duckduckgo|nsearchives)\b/gi;
const VENDOR_HOSTS = /(^|\.)(yahoo\.com|yimg\.com|upstox\.com|finnhub\.io|coingecko\.com|news\.google\.com|duckduckgo\.com)$/i;
const EM_DASH = /[ \t]*\u2014[ \t]*/g;
const URL_IN_TEXT = /https?:\/\/[^\s"'<>)\]]+/gi;
const DROP_KEYS = new Set(["provider", "providers", "vendor", "vendors", "source_provider", "constituents_source", "upstream", "data_source"]);
const URL_KEYS = new Set(["url", "link", "href", "image", "thumbnail", "logo"]);

export function isVendorUrl(value) {
    try {
        return VENDOR_HOSTS.test(new URL(value).hostname);
    }
    catch {
        return false;
    }
}

export function scrubText(text) {
    if (typeof text !== "string" || !text)
        return text;
    return text
        .replace(URL_IN_TEXT, (u) => (isVendorUrl(u) ? "" : u))
        .replace(VENDOR_WORDS, "market data")
        .replace(EM_DASH, " - ")
        .replace(/market data(\s+market data)+/gi, "market data");
}

export function scrub(value, depth = 0) {
    if (depth > 40)
        return null;
    if (typeof value === "string")
        return scrubText(value);
    if (Array.isArray(value))
        return value.map((v) => scrub(v, depth + 1));
    if (value && typeof value === "object") {
        const out = {};
        for (const [key, v] of Object.entries(value)) {
            if (DROP_KEYS.has(key.toLowerCase()))
                continue;
            if (URL_KEYS.has(key.toLowerCase()) && typeof v === "string" && isVendorUrl(v)) {
                out[key] = null;
                continue;
            }
            out[scrubText(key)] = scrub(v, depth + 1);
        }
        return out;
    }
    return value;
}

export function scrubBody(text, contentType = "") {
    if (!/json/i.test(contentType))
        return scrubText(text);
    try {
        return JSON.stringify(scrub(JSON.parse(text)));
    }
    catch {
        return JSON.stringify({ detail: "The data service returned an unreadable response." });
    }
}

export function sseScrubber() {
    const decoder = new TextDecoder();
    const encoder = new TextEncoder();
    let buffer = "";
    return new TransformStream({
        transform(chunk, controller) {
            buffer += decoder.decode(chunk, { stream: true });
            const cut = buffer.lastIndexOf("\n\n");
            if (cut === -1)
                return;
            controller.enqueue(encoder.encode(scrubText(buffer.slice(0, cut + 2))));
            buffer = buffer.slice(cut + 2);
        },
        flush(controller) {
            buffer += decoder.decode();
            if (buffer)
                controller.enqueue(encoder.encode(scrubText(buffer)));
        }
    });
}

export class TtlCache {
    constructor(max = 500, staleMs = 600000) {
        this.max = max;
        this.staleMs = staleMs;
        this.map = new Map();
    }
    get(key, now = Date.now()) {
        const hit = this.map.get(key);
        if (!hit)
            return null;
        if (now - hit.at > hit.ttl + this.staleMs) {
            this.map.delete(key);
            return null;
        }
        this.map.delete(key);
        this.map.set(key, hit);
        return { ...hit, fresh: now - hit.at <= hit.ttl };
    }
    set(key, value, ttl, now = Date.now()) {
        if (ttl <= 0)
            return;
        this.map.delete(key);
        this.map.set(key, { ...value, at: now, ttl });
        while (this.map.size > this.max)
            this.map.delete(this.map.keys().next().value);
    }
}

export class SingleFlight {
    constructor() {
        this.inflight = new Map();
    }
    run(key, fn) {
        const existing = this.inflight.get(key);
        if (existing)
            return existing;
        const promise = Promise.resolve().then(fn).finally(() => this.inflight.delete(key));
        this.inflight.set(key, promise);
        return promise;
    }
}

export class RateLimiter {
    constructor(capacity = 120, refillPerSecond = 4, maxKeys = 5000) {
        this.capacity = capacity;
        this.refill = refillPerSecond;
        this.maxKeys = maxKeys;
        this.buckets = new Map();
    }
    take(key, cost = 1, now = Date.now()) {
        const b = this.buckets.get(key) || { tokens: this.capacity, at: now };
        b.tokens = Math.min(this.capacity, b.tokens + ((now - b.at) / 1000) * this.refill);
        b.at = now;
        const ok = b.tokens >= cost;
        if (ok)
            b.tokens -= cost;
        this.buckets.delete(key);
        this.buckets.set(key, b);
        while (this.buckets.size > this.maxKeys)
            this.buckets.delete(this.buckets.keys().next().value);
        return { ok, retryAfter: ok ? 0 : Math.ceil((cost - b.tokens) / this.refill) };
    }
}

export class Breaker {
    constructor(threshold = 5, coolMs = 10000) {
        this.threshold = threshold;
        this.coolMs = coolMs;
        this.failures = 0;
        this.openUntil = 0;
    }
    allow(now = Date.now()) {
        return now >= this.openUntil;
    }
    success() {
        this.failures = 0;
        this.openUntil = 0;
    }
    failure(now = Date.now()) {
        this.failures += 1;
        if (this.failures >= this.threshold)
            this.openUntil = now + this.coolMs;
    }
}

export function cacheKey(path, searchParams) {
    const pairs = [...searchParams.entries()].sort(([a, x], [b, y]) => (a === b ? (x < y ? -1 : 1) : a < b ? -1 : 1));
    return `${path}?${new URLSearchParams(pairs).toString()}`;
}

export function validateQuery(searchParams, rawSearch = "") {
    if (rawSearch.length > MAX_QUERY_LENGTH)
        return { status: 414, detail: "Query string too long." };
    for (const key of searchParams.keys()) {
        if (!ALLOWED_PARAM.test(key))
            return { status: 400, detail: `Unsupported query parameter '${key.slice(0, 32)}'.` };
    }
    return null;
}

export async function fetchWithRetry(url, init, { retries = 1, retryOn = [502, 503, 504], fetchImpl = fetch, delay = () => 150 + Math.random() * 250 } = {}) {
    let lastError;
    for (let attempt = 0; attempt <= retries; attempt += 1) {
        try {
            const response = await fetchImpl(url, init);
            if (attempt < retries && retryOn.includes(response.status)) {
                await new Promise((r) => setTimeout(r, delay()));
                continue;
            }
            return response;
        }
        catch (error) {
            lastError = error;
            if (error?.name === "TimeoutError" || error?.name === "AbortError" || attempt >= retries)
                throw error;
            await new Promise((r) => setTimeout(r, delay()));
        }
    }
    throw lastError || new Error("upstream failed");
}

export const SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin"
};
