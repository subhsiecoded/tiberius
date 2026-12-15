import { NextResponse } from "next/server";
import { mailConfig, mailReady, maskEmail } from "@/lib/mailer";
import { totpEnabled } from "@/lib/totp";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
    const hours = Math.min(24, Math.max(1, Number(process.env.TERMINAL_SESSION_HOURS) || 12));
    return NextResponse.json({
        totp: totpEnabled(),
        inbox: maskEmail(mailConfig().to),
        email_ready: mailReady(),
        session_hours: hours,
        code_length: 12,
        rotation_minutes: 30
    }, { headers: { "Cache-Control": "no-store" } });
}
