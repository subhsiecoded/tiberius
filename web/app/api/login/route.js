import { NextResponse } from "next/server";
import { createSessionCookieValue, isSameOriginRequest, isStrongSecret, sessionCookie, verifyAccessPassword } from "@/lib/auth";
import { clientKey, lockedFor, recordFailure, recordSuccess } from "@/lib/login-throttle";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY_BYTES = 2048;
const NO_STORE = { "Cache-Control": "no-store" };

function audit(event, key) {
    // Structured, secret-free log line for the hosting platform's log sink.
    console.info(JSON.stringify({ event, client: key, ts: new Date().toISOString() }));
}

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403, headers: NO_STORE });

    const configuredPassword = process.env.TERMINAL_ACCESS_PASSWORD;
    if (!isStrongSecret(configuredPassword, 16) || !isStrongSecret(process.env.TERMINAL_SESSION_SECRET)) {
        return NextResponse.json({ detail: "Set a unique website password (16+ characters) and a random session secret (32+ characters) on the server." }, { status: 503, headers: NO_STORE });
    }

    const key = clientKey(request);
    const wait = lockedFor(key);
    if (wait > 0) {
        audit("login_throttled", key);
        const seconds = Math.ceil(wait / 1000);
        return NextResponse.json({ detail: `Too many attempts. Try again in ${seconds}s.` }, { status: 429, headers: { ...NO_STORE, "Retry-After": String(seconds) } });
    }

    let suppliedPassword = "";
    try {
        const raw = await request.text();
        if (raw.length > MAX_BODY_BYTES)
            return NextResponse.json({ detail: "Request too large." }, { status: 413, headers: NO_STORE });
        const body = JSON.parse(raw);
        suppliedPassword = typeof body?.password === "string" ? body.password : "";
    }
    catch {
        return NextResponse.json({ detail: "Invalid request." }, { status: 400, headers: NO_STORE });
    }

    if (!verifyAccessPassword(suppliedPassword)) {
        recordFailure(key);
        audit("login_failed", key);
        return NextResponse.json({ detail: "Incorrect access password." }, { status: 401, headers: NO_STORE });
    }

    recordSuccess(key);
    audit("login_ok", key);
    const response = NextResponse.json({ ok: true }, { headers: NO_STORE });
    response.cookies.set(sessionCookie(createSessionCookieValue()));
    return response;
}
