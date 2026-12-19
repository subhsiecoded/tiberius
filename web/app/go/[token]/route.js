import { createHash } from "node:crypto";
import { NextResponse } from "next/server";
import { RateLimiter, SECURITY_HEADERS, isVendorUrl } from "@/lib/gateway";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const limiter = new RateLimiter(60, 1);
const TOKEN = /^[A-Za-z0-9_-]{16,3000}\.[A-Za-z0-9_-]{16,40}$/;

function page(message, status) {
    const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>tiberius</title><style>body{font:16px/1.5 system-ui,sans-serif;background:#f4f0e6;color:#1f1b16;display:grid;place-items:center;min-height:100vh;margin:0}main{max-width:28rem;padding:2rem}a{color:inherit}</style></head><body><main><p>${message}</p><p><a href="/">Back to tiberius</a></p></main></body></html>`;
    return new NextResponse(html, { status, headers: { ...SECURITY_HEADERS, "Content-Type": "text/html; charset=utf-8", "X-Robots-Tag": "noindex" } });
}

export async function GET(request, context) {
    const { token } = await context.params;
    if (typeof token !== "string" || !TOKEN.test(token))
        return page("This link is not valid.", 404);
    const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "local";
    if (!limiter.take(createHash("sha256").update(ip).digest("hex")).ok)
        return page("Too many links opened at once. Try again in a minute.", 429);
    const raw = process.env.MARKET_TERMINAL_API_BASE_URL;
    let origin;
    try {
        origin = new URL(raw || "").origin;
    }
    catch {
        return page("Links are unavailable right now.", 503);
    }
    const target = new URL("/api/research/news/open", origin);
    target.searchParams.set("t", token);
    const backendToken = process.env.TERMINAL_BACKEND_TOKEN || "";
    try {
        const upstream = await fetch(target, {
            headers: backendToken ? { "X-Terminal-Server-Token": backendToken } : undefined,
            cache: "no-store",
            signal: AbortSignal.timeout(12000)
        });
        if (!upstream.ok)
            return page("This link has expired. Search for the headline on the publisher's site.", 410);
        const { url } = await upstream.json();
        const parsed = new URL(url);
        if (parsed.protocol !== "https:" || isVendorUrl(url))
            return page("This link could not be opened.", 404);
        return new NextResponse(null, { status: 302, headers: { ...SECURITY_HEADERS, Location: parsed.toString() } });
    }
    catch {
        return page("The story could not be opened right now. Try again shortly.", 502);
    }
}
