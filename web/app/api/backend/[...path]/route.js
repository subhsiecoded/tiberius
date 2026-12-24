import { createHash, randomUUID } from "node:crypto";
import { NextResponse } from "next/server";
import { getSession, isSameOriginRequest, SESSION_COOKIE } from "@/lib/auth";
import { AiQuota, TRIAL } from "@/lib/trial";
import { Breaker, POST_PATHS, RateLimiter, SECURITY_HEADERS, SingleFlight, TtlCache, cacheKey, fetchWithRetry, matchRoute, scrubBody, sseScrubber, validateQuery } from "@/lib/gateway";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 120;
const MAX_POST_BYTES = 64 * 1024;
const cache = new TtlCache(800, 10 * 60 * 1000);
const flights = new SingleFlight();
const limiter = new RateLimiter(240, 6);
const aiLimiter = new RateLimiter(12, 0.1);
const breaker = new Breaker(5, 10000);
const trialLimiter = new RateLimiter(120, 2);
const trialQuota = new AiQuota(TRIAL.aiQuestions);

function reply(body, status, extra = {}) {
    return new NextResponse(typeof body === "string" ? body : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json", ...SECURITY_HEADERS, ...extra }
    });
}

function backendConfig() {
    const raw = process.env.MARKET_TERMINAL_API_BASE_URL;
    if (!raw)
        return { error: "The data service is not configured." };
    let url;
    try {
        url = new URL(raw);
    }
    catch {
        return { error: "The data service address is not valid." };
    }
    if (!url.hostname || url.username || url.password || (process.env.NODE_ENV === "production" && url.protocol !== "https:"))
        return { error: "The data service must use HTTPS." };
    const token = process.env.TERMINAL_BACKEND_TOKEN || "";
    if (process.env.NODE_ENV === "production" && (token.length < 32 || /^(replace-with-|change-this-|dev-only-)/i.test(token)))
        return { error: "The data service token is not set up." };
    return { origin: url.origin, token };
}

function clientKey(request) {
    const session = request.cookies.get(SESSION_COOKIE)?.value || "";
    const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "local";
    return createHash("sha256").update(session || ip).digest("hex").slice(0, 24);
}

async function load(target, token, slow) {
    const upstream = await fetchWithRetry(target, {
        method: "GET",
        headers: token ? { "X-Terminal-Server-Token": token } : undefined,
        cache: "no-store",
        signal: AbortSignal.timeout(slow ? 95000 : 12000)
    }, { retries: slow ? 0 : 1 });
    const type = upstream.headers.get("content-type") || "application/json";
    return { status: upstream.status, body: scrubBody(await upstream.text(), type) };
}

export async function GET(request, context) {
    const requestId = randomUUID().slice(0, 8);
    const session = await getSession();
    if (!session)
        return reply({ detail: "Unauthorized" }, 401);
    const { path } = await context.params;
    const route = matchRoute(path);
    if (!route)
        return reply({ detail: "Endpoint is not available through the web terminal." }, 403);
    const invalid = validateQuery(request.nextUrl.searchParams, request.nextUrl.search);
    if (invalid)
        return reply({ detail: invalid.detail }, invalid.status);
    if (route.owner && session.role === "trial")
        return reply({ detail: "Whole-market live prices are not part of the free trial." }, 403);
    const who = clientKey(request);
    const allowed = (session.role === "trial" ? trialLimiter : limiter).take(who, route.cost ?? (route.slow ? 4 : 1));
    if (!allowed.ok)
        return reply({ detail: "Too many requests. Slow down for a moment." }, 429, { "Retry-After": String(allowed.retryAfter) });
    const key = cacheKey(route.path, request.nextUrl.searchParams);
    const hit = cache.get(key);
    if (hit?.fresh)
        return reply(hit.body, hit.status, { "X-Request-Id": requestId, "X-Cache": "hit" });
    const config = backendConfig();
    if (config.error)
        return reply({ detail: config.error }, 503);
    if (!breaker.allow()) {
        if (hit)
            return reply(hit.body, hit.status, { "X-Request-Id": requestId, "X-Cache": "stale" });
        return reply({ detail: "The data service is recovering. Try again in a few seconds." }, 503, { "Retry-After": "10" });
    }
    const target = new URL(`/api/${route.path.split("/").map(encodeURIComponent).join("/")}`, config.origin);
    for (const [k, v] of request.nextUrl.searchParams)
        target.searchParams.append(k, v);
    try {
        const result = await flights.run(key, () => load(target, config.token, route.slow));
        if (result.status >= 500) {
            breaker.failure();
            if (hit)
                return reply(hit.body, hit.status, { "X-Request-Id": requestId, "X-Cache": "stale" });
        }
        else {
            breaker.success();
            if (result.status === 200)
                cache.set(key, result, route.ttl);
        }
        return reply(result.body, result.status, { "X-Request-Id": requestId, "X-Cache": "miss" });
    }
    catch {
        breaker.failure();
        if (hit)
            return reply(hit.body, hit.status, { "X-Request-Id": requestId, "X-Cache": "stale" });
        return reply({ detail: "The data service is unreachable right now. Try again shortly." }, 502);
    }
}

export async function POST(request, context) {
    if (!isSameOriginRequest(request))
        return reply({ detail: "Cross-site request refused." }, 403);
    const session = await getSession();
    if (!session)
        return reply({ detail: "Unauthorized" }, 401);
    const { path } = await context.params;
    if (!Array.isArray(path) || !POST_PATHS.has(path.join("/")))
        return reply({ detail: "Endpoint is not available through the web terminal." }, 403);
    if (!(request.headers.get("content-type") || "").toLowerCase().startsWith("application/json"))
        return reply({ detail: "Send JSON." }, 415);
    const allowed = aiLimiter.take(clientKey(request));
    if (!allowed.ok)
        return reply({ detail: "You have asked a lot of questions in a short time. Try again in a minute." }, 429, { "Retry-After": String(allowed.retryAfter) });
    const body = await request.text();
    if (body.length > MAX_POST_BYTES)
        return reply({ detail: "Request too large." }, 413);
    if (session.role === "trial") {
        if (path.join("/") === "ai/briefing")
            return reply({ detail: "Daily briefings are not part of the free trial." }, 403);
        const quota = trialQuota.take(session.jti, session.exp * 1000);
        if (!quota.ok)
            return reply({ detail: `The free trial includes ${TRIAL.aiQuestions} AI questions and they are used up. Sign in with an access code for unlimited questions.` }, 429);
    }
    const config = backendConfig();
    if (config.error)
        return reply({ detail: config.error }, 503);
    const streaming = path[path.length - 1] === "stream";
    try {
        const upstream = await fetch(new URL(`/api/${path.join("/")}`, config.origin), {
            method: "POST",
            headers: { "Content-Type": "application/json", ...(config.token ? { "X-Terminal-Server-Token": config.token } : {}) },
            body,
            cache: "no-store",
            signal: AbortSignal.any([request.signal, AbortSignal.timeout(170000)])
        });
        if (streaming && upstream.ok && upstream.body) {
            return new Response(upstream.body.pipeThrough(sseScrubber()), {
                status: 200,
                headers: { ...SECURITY_HEADERS, "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no" }
            });
        }
        const type = upstream.headers.get("content-type") || "application/json";
        return reply(scrubBody(await upstream.text(), type), upstream.status);
    }
    catch {
        return reply({ detail: "The AI advisor did not respond in time. Try a narrower question." }, 504);
    }
}
