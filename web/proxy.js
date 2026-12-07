import { NextResponse } from "next/server";

// Per-request Content-Security-Policy with a fresh nonce. Next.js reads the
// nonce from the request's CSP header and stamps it on its own scripts, so
// only scripts this server rendered for this response can execute - an
// injected <script> or inline handler is refused by the browser.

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
            // invalid value - the ws-ticket route reports it to the user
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
        // React needs eval only for dev-mode error overlays.
        `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${development ? " 'unsafe-eval'" : ""}`,
        // Inline style attributes are used by the chart; styles cannot run code.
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
