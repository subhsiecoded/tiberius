import { NextResponse } from "next/server";
import { getSession, isSameOriginRequest, sessionCookie } from "@/lib/auth";

export const runtime = "nodejs";

export async function POST(request) {
    if (!isSameOriginRequest(request))
        return NextResponse.json({ detail: "Cross-site request refused." }, { status: 403 });
    const session = await getSession();
    const headers = session?.role === "trial" ? { "Cache-Control": "no-store" } : { "Cache-Control": "no-store", "Clear-Site-Data": "\"cookies\"" };
    const response = NextResponse.json({ ok: true }, { headers });
    response.cookies.set(sessionCookie("", 0));
    return response;
}
