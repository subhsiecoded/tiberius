import { createHash } from "node:crypto";
import { NextResponse } from "next/server";
import { TRIAL_COOKIE, TRIAL_SESSION_SECONDS, createSessionCookieValue, getSession, isSameOriginRequest, isStrongSecret, requestContext, sessionCookie, trialKey } from "@/lib/auth";
import { clientKey, lockedFor } from "@/lib/login-throttle";
import { TRIAL, TrialLimiter, checkSolution, deviceMark, deviceUsedTrial, makeChallenge, trialsEnabled } from "@/lib/trial";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const NO_STORE = { "Cache-Control": "no-store" };
const MAX_BODY_BYTES = 1024;
const limiter = new TrialLimiter();
const challengeLimiter = new TrialLimiter(30, 2000);

function refuse(detail, status, extra = {}) {
    return NextResponse.json({ detail }, { status, headers: { ...NO_STORE, ...extra } });
}

function audit(event, key, extra = {}) {
    const client = createHash("sha256").update(String(key)).digest("hex").slice(0, 16);
    console.info(JSON.stringify({ event, client, ts: new Date().toISOString(), ...extra }));
}

function ready() {
    if (!isStrongSecret(process.env.TERMINAL_SESSION_SECRET))
        return "Trials are not set up on this server yet.";
    if (!trialsEnabled())
        return "Free trials are paused right now. Ask the owner for an access code.";
    return "";
}

export async function GET(request) {
    if (!isSameOriginRequest(request))
        return refuse("Cross-site request refused.", 403);
    const problem = ready();
    if (problem)
        return refuse(problem, 503);
    const key = clientKey(request);
    const gate = challengeLimiter.check(key);
    if (!gate.ok)
        return refuse("Too many requests. Try again later.", 429, { "Retry-After": String(gate.retryAfter) });
    challengeLimiter.record(key);
    const challenge = makeChallenge(trialKey());
    return NextResponse.json({ ...challenge, minutes: TRIAL.minutes, ai_questions: TRIAL.aiQuestions }, { headers: NO_STORE });
}

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return refuse("Cross-site request refused.", 403);
    const problem = ready();
    if (problem)
        return refuse(problem, 503);
    const key = clientKey(request);
    if (lockedFor(key) > 0)
        return refuse("Too many attempts from this network. Try again later.", 429);
    const current = await getSession();
    if (current?.role === "owner")
        return refuse("You are already signed in.", 409);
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
    const proof = checkSolution(trialKey(), body?.token, typeof body?.solution === "string" ? body.solution : "");
    if (!proof.ok) {
        audit("trial_proof_failed", key, { reason: proof.reason });
        return refuse(proof.reason === "expired" ? "The check took too long. Press the button again." : "The browser check failed. Reload the page and try again.", 400);
    }
    if (deviceUsedTrial(trialKey(), request.cookies.get(TRIAL_COOKIE)?.value)) {
        audit("trial_device_repeat", key);
        return refuse("This device has already had a free trial today. Ask the owner for an access code to keep using tiberius.", 429);
    }
    const gate = limiter.check(key);
    if (!gate.ok) {
        audit("trial_limited", key, { reason: gate.reason });
        const hours = Math.max(1, Math.ceil(gate.retryAfter / 3600));
        return refuse(gate.reason === "busy" ? "A lot of people are trying tiberius right now. Try again in a little while."
            : `Free trials from this network are used up for today. Try again in about ${hours} h.`, 429, { "Retry-After": String(gate.retryAfter) });
    }
    limiter.record(key);
    const ctx = requestContext(request);
    audit("trial_started", key, { country: ctx.country || null, minutes: TRIAL.minutes });
    const response = NextResponse.json({ ok: true, minutes: TRIAL.minutes, ai_questions: TRIAL.aiQuestions }, { headers: NO_STORE });
    response.cookies.set(sessionCookie(createSessionCookieValue(ctx.agent, { trial: true }), TRIAL_SESSION_SECONDS));
    response.cookies.set({ name: TRIAL_COOKIE, value: deviceMark(trialKey()), httpOnly: true, secure: process.env.NODE_ENV === "production",
        sameSite: "strict", path: "/", maxAge: Math.round(TRIAL.deviceDayMs / 1000) });
    return response;
}
