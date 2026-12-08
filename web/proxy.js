import { NextResponse } from "next/server";


function webSocketSources() {
    const sources = new Set();
    const raw = process.env.MARKET_TERMINAL_WS_BASE_URL;
    if (raw) {
        try {
            const url = new URL(raw);
            if (["ws:", "wss:"].includes(url.protocol))
                sources.add(`${url.protocol}//${url.host}`);
        }
        catch {
        }
    }
    if (process.env.NODE_ENV !== "production") {
        sources.add("ws://localhost:8000");
        sources.add("ws://127.0.0.1:8000");
    }
    return [...sources].join(" ");
}

export function proxy(request) {
    const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
    const development = process.env.NODE_ENV === "development";
    const csp = [
        "default-src 'self'",
        `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${development ? " 'unsafe-eval'" : ""}`,
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        `connect-src 'self' ${webSocketSources()}`.trim(),
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        ...(development ? [] : ["upgrade-insecure-requests"])
    ].join("; ");

    const requestHeaders = new Headers(request.headers);
    requestHeaders.set("x-nonce", nonce);
    requestHeaders.set("Content-Security-Policy", csp);
    const response = NextResponse.next({ request: { headers: requestHeaders } });
    response.headers.set("Content-Security-Policy", csp);
    return response;
}

export const config = {
    matcher: [
        {
            source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
            missing: [
                { type: "header", key: "next-router-prefetch" },
                { type: "header", key: "purpose", value: "prefetch" }
            ]
        }
    ]
};
