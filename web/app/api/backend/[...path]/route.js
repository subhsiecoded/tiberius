import { NextResponse } from "next/server";
import { hasValidSession, isSameOriginRequest } from "@/lib/auth";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
// Query strings are forwarded verbatim to the backend, so bound them.
const MAX_QUERY_LENGTH = 2048;
const ALLOWED_PARAM = /^[a-z_]{1,32}$/;
function isAllowed(parts) {
    if (!Array.isArray(parts) || parts.length > 4)
        return false;
    if (parts.some((part) => !part || part === "." || part === ".." || part.includes("\\")))
        return false;
    const path = parts.join("/");
    if (path === "health" || path === "health/providers")
        return true;
    if (path === "market/quotes" || path === "market/movers" || path === "market/india/screener" || path === "market/ipos" || path === "market/board")
        return true;
    if (path === "instruments/search" || path === "instruments/india")
        return true;
    if (/^market\/(quote|candles|indicators|news)\/[A-Za-z0-9.^=_-]{1,32}(\/staleness)?$/.test(path))
        return true;
    if (path === "ai/suggest" || path === "ai/status")
        return true;
    return false;
}
export async function GET(request, context) {
    if (!(await hasValidSession()))
        return NextResponse.json({ detail: "Unauthorized" }, { status: 401 });
    const { path } = await context.params;
    if (!isAllowed(path))
        return NextResponse.json({ detail: "Endpoint is not available through the web terminal." }, { status: 403 });
    const backend = process.env.MARKET_TERMINAL_API_BASE_URL;
    if (!backend)
        return NextResponse.json({ detail: "MARKET_TERMINAL_API_BASE_URL is not configured." }, { status: 503 });
    let backendUrl;
    try {
        backendUrl = new URL(backend);
    }
    catch {
        return NextResponse.json({ detail: "MARKET_TERMINAL_API_BASE_URL must be a valid backend URL." }, { status: 503 });
    }
    if (!backendUrl.hostname || backendUrl.username || backendUrl.password || (process.env.NODE_ENV === "production" && backendUrl.protocol !== "https:")) {
        return NextResponse.json({ detail: "Production market-data API must use a valid HTTPS backend origin." }, { status: 503 });
    }
    const backendToken = process.env.TERMINAL_BACKEND_TOKEN || "";
    if (process.env.NODE_ENV === "production" && (backendToken.length < 32 || /^(replace-with-|change-this-|dev-only-)/i.test(backendToken))) {
        return NextResponse.json({ detail: "A unique TERMINAL_BACKEND_TOKEN of at least 32 characters is required in production." }, { status: 503 });
    }
    if (request.nextUrl.search.length > MAX_QUERY_LENGTH)
        return NextResponse.json({ detail: "Query string too long." }, { status: 414 });
    const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, backendUrl.origin);
    for (const [key, value] of request.nextUrl.searchParams) {
        if (!ALLOWED_PARAM.test(key))
            return NextResponse.json({ detail: `Unsupported query parameter '${key.slice(0, 32)}'.` }, { status: 400 });
        target.searchParams.append(key, value);
    }
    const slow = path[0] === "ai" || path.includes("screener");
    try {
        const upstream = await fetch(target, {
            method: "GET",
            headers: backendToken
                ? { "X-Terminal-Server-Token": backendToken }
                : undefined,
            cache: "no-store",
            signal: AbortSignal.timeout(slow ? 95000 : 12000)
        });
        const body = await upstream.text();
        return new NextResponse(body, {
            status: upstream.status,
            headers: {
                "Content-Type": upstream.headers.get("content-type") || "application/json",
                "Cache-Control": "no-store"
            }
        });
    }
    catch {
        return NextResponse.json({ detail: "Market-data backend is unreachable. Check that the backend is running." }, { status: 502 });
    }
}

// Only one write endpoint is reachable from the browser: the AI advisor.
const POST_PATHS = new Set(["ai/ask", "ai/ask/stream", "ai/briefing"]);
const MAX_POST_BYTES = 64 * 1024;

export async function POST(request, context) {
    if (!isSameOriginRequest(request))
        return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403 });
    if (!(await hasValidSession()))
        return NextResponse.json({ detail: "Unauthorized" }, { status: 401 });
    const { path } = await context.params;
    if (!Array.isArray(path) || !POST_PATHS.has(path.join("/")))
        return NextResponse.json({ detail: "Endpoint is not available through the web terminal." }, { status: 403 });
    if (!(request.headers.get("content-type") || "").toLowerCase().startsWith("application/json"))
        return NextResponse.json({ detail: "Send JSON." }, { status: 415 });
    const body = await request.text();
    if (body.length > MAX_POST_BYTES)
        return NextResponse.json({ detail: "Request too large." }, { status: 413 });
    const backend = process.env.MARKET_TERMINAL_API_BASE_URL;
    let backendUrl;
    try {
        backendUrl = new URL(backend || "");
    }
    catch {
        return NextResponse.json({ detail: "MARKET_TERMINAL_API_BASE_URL is not configured." }, { status: 503 });
    }
    if (process.env.NODE_ENV === "production" && backendUrl.protocol !== "https:")
        return NextResponse.json({ detail: "Production backend must use HTTPS." }, { status: 503 });
    const backendToken = process.env.TERMINAL_BACKEND_TOKEN || "";
    const streaming = path[path.length - 1] === "stream";
    try {
        const upstream = await fetch(new URL(`/api/${path.join("/")}`, backendUrl.origin), {
            method: "POST",
            headers: { "Content-Type": "application/json", ...(backendToken ? { "X-Terminal-Server-Token": backendToken } : {}) },
            body,
            cache: "no-store",
            // Research questions can involve several tool calls and web searches; stop
            // working upstream as soon as the browser goes away.
            signal: AbortSignal.any([request.signal, AbortSignal.timeout(170000)])
        });
        if (streaming && upstream.ok && upstream.body) {
            return new Response(upstream.body, {
                status: 200,
                headers: { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no" }
            });
        }
        return new NextResponse(await upstream.text(), {
            status: upstream.status,
            headers: { "Content-Type": upstream.headers.get("content-type") || "application/json", "Cache-Control": "no-store" }
        });
    }
    catch {
        return NextResponse.json({ detail: "The AI advisor did not respond in time. Try a narrower question." }, { status: 504 });
    }
}
