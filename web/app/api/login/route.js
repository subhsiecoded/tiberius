import { after, NextResponse } from "next/server";
import { createSessionCookieValue, isSameOriginRequest, isStrongSecret, requestContext, sessionCookie } from "@/lib/auth";
import { verifyAccessCode } from "@/lib/access-code";
import { totpEnabled, verifyTotp } from "@/lib/totp";
import { mailReady, sendLockoutAlert, sendSignInAlert } from "@/lib/mailer";
import { clientKey, lockedFor, recordFailure, recordSuccess, shouldSendAlert } from "@/lib/login-throttle";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BODY_BYTES = 2048;
const NO_STORE = { "Cache-Control": "no-store" };
const usedTotp = new Map();

function audit(event, key, extra = {}) {
    console.info(JSON.stringify({ event, client: key, ts: new Date().toISOString(), ...extra }));
}

function refuse(detail, status, headers = {}) {
    return NextResponse.json({ detail }, { status, headers: { ...NO_STORE, ...headers } });
}

function totpReplayed(counter) {
    const now = Date.now();
    for (const [c, at] of usedTotp)
        if (now - at > 5 * 60_000)
            usedTotp.delete(c);
    if (usedTotp.has(counter))
        return true;
    usedTotp.set(counter, now);
    return false;
}

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return refuse("Cross-site request refused.", 403);
    if (!isStrongSecret(process.env.TERMINAL_SESSION_SECRET))
        return refuse("The server needs a random session secret (32+ characters) before anyone can sign in.", 503);
    if (!mailReady())
        return refuse("Access-code email isn't set up on the server yet (SMTP_APP_PASSWORD is missing).", 503);

    const key = clientKey(request);
    const wait = lockedFor(key);
    if (wait > 0) {
        audit("login_throttled", key);
        const seconds = Math.ceil(wait / 1000);
        return refuse(`Too many attempts. Try again in ${seconds}s.`, 429, { "Retry-After": String(seconds) });
    }

    let body;
    try {
        const raw = await request.text();
        if (raw.length > MAX_BODY_BYTES)
            return refuse("Request too large.", 413);
        body = JSON.parse(raw);
    }
    catch {
        return refuse("Invalid request.", 400);
    }
    const code = typeof body?.code === "string" ? body.code : "";
    const otp = typeof body?.otp === "string" ? body.otp : "";
    const needTotp = totpEnabled();

    const codeCheck = verifyAccessCode(code);
    const otpCheck = needTotp ? verifyTotp(otp) : { ok: true };
    if (!codeCheck.ok || !otpCheck.ok || (needTotp && totpReplayed(otpCheck.counter))) {
        const { failures, justLocked } = recordFailure(key);
        audit("login_failed", key, { code_ok: codeCheck.ok, otp_ok: otpCheck.ok });
        if (justLocked && shouldSendAlert()) {
            const ctx = requestContext(request);
            after(() => sendLockoutAlert({ ...ctx, failures }).catch((err) => audit("alert_failed", key, { reason: err.message })));
        }
        const detail = needTotp ? "That access code or authenticator code is wrong or has expired." : "That access code is wrong or has expired. Check the latest email.";
        return refuse(detail, 401);
    }

    recordSuccess(key);
    const ctx = requestContext(request);
    audit("login_ok", key, { window: codeCheck.window, mfa: needTotp });
    after(() => sendSignInAlert(ctx).catch((err) => audit("alert_failed", key, { reason: err.message })));
    const response = NextResponse.json({ ok: true }, { headers: NO_STORE });
    response.cookies.set(sessionCookie(createSessionCookieValue(ctx.agent)));
    return response;
}
