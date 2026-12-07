import { NextResponse } from "next/server";
import { isSameOriginRequest, sessionCookie } from "@/lib/auth";

export const runtime = "nodejs";

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403 });
    const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store", "Clear-Site-Data": "\"cookies\"" } });
    response.cookies.set(sessionCookie("", 0));
    return response;
}
