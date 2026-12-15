import { NextResponse } from "next/server";
import { createHmac, timingSafeEqual } from "node:crypto";
import { isStrongSecret } from "@/lib/auth";
import { mailReady, sendAccessCode } from "@/lib/mailer";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 30;

const NO_STORE = { "Cache-Control": "no-store" };

function authorised(request) {
    const secret = process.env.CRON_SECRET;
    if (!isStrongSecret(secret))
        return false;
    const header = request.headers.get("authorization") || "";
    const supplied = header.startsWith("Bearer ") ? header.slice(7) : "";
    const key = Buffer.from("tiberius-rotate");
    const a = createHmac("sha256", key).update(supplied).digest();
    const b = createHmac("sha256", key).update(secret).digest();
    return timingSafeEqual(a, b);
}

async function rotate(request) {
    if (!authorised(request))
        return NextResponse.json({ detail: "Not authorised." }, { status: 401, headers: NO_STORE });
    if (!mailReady())
        return NextResponse.json({ detail: "Email is not configured." }, { status: 503, headers: NO_STORE });
    try {
        const sent = await sendAccessCode("rotation");
        console.info(JSON.stringify({ event: "access_code_rotated", window: sent.window, transport: sent.transport, ts: new Date().toISOString() }));
        return NextResponse.json({ ok: true, window: sent.window, valid_until_ist: sent.valid_until }, { headers: NO_STORE });
    }
    catch (err) {
        console.error(JSON.stringify({ event: "access_code_email_failed", reason: err.message, step: err.step || null }));
        return NextResponse.json({ detail: "Sending the access code failed. Check SMTP settings." }, { status: 502, headers: NO_STORE });
    }
}

export const GET = rotate;
export const POST = rotate;
