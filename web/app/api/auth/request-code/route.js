import { NextResponse } from "next/server";
import { isSameOriginRequest, isStrongSecret, requestContext } from "@/lib/auth";
import { mailConfig, mailReady, maskEmail, sendAccessCode } from "@/lib/mailer";
import { clientKey, codeRequestWait, lockedFor, recordCodeRequest } from "@/lib/login-throttle";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 30;

const NO_STORE = { "Cache-Control": "no-store" };

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403, headers: NO_STORE });
    if (!isStrongSecret(process.env.TERMINAL_SESSION_SECRET) || !mailReady())
        return NextResponse.json({ detail: "Access-code email isn't set up on the server yet." }, { status: 503, headers: NO_STORE });
    const key = clientKey(request);
    const wait = Math.max(lockedFor(key), codeRequestWait(key));
    if (wait > 0) {
        const seconds = Math.ceil(wait / 1000);
        return NextResponse.json({ detail: `A code was sent recently. Check your inbox, or try again in ${Math.ceil(seconds / 60)} min.` },
            { status: 429, headers: { ...NO_STORE, "Retry-After": String(seconds) } });
    }
    recordCodeRequest(key);
    try {
        const sent = await sendAccessCode("request", requestContext(request));
        console.info(JSON.stringify({ event: "access_code_requested", client: key, window: sent.window, ts: new Date().toISOString() }));
        return NextResponse.json({ ok: true, detail: `Sent to ${maskEmail(mailConfig().to)}. It's valid until ${sent.valid_until} IST.` }, { headers: NO_STORE });
    }
    catch (err) {
        console.error(JSON.stringify({ event: "access_code_email_failed", reason: err.message, step: err.step || null }));
        return NextResponse.json({ detail: "The email couldn't be sent. Try again in a minute." }, { status: 502, headers: NO_STORE });
    }
}
