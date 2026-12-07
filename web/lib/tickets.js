import "server-only";
import { createHmac, randomBytes } from "node:crypto";

// Short-lived, single-use ticket for the backend's live-tick WebSocket.
// The backend checks signature, scope, audience, issuer, expiry - and
// remembers each `jti`, so a ticket leaked from a URL or log cannot be
// replayed to open a second connection.
export const WS_TICKET_AUDIENCE = "tiberius-ws";
export const WS_TICKET_ISSUER = "tiberius-web";
const TICKET_SECONDS = 60;

function base64url(input) {
    return Buffer.from(input, "utf8").toString("base64url");
}

export function createWebSocketTicket() {
    const secret = process.env.TERMINAL_WS_SECRET;
    if (!secret)
        return null;
    const now = Math.floor(Date.now() / 1000);
    const header = base64url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
    const payload = base64url(JSON.stringify({
        scope: "market_ticks",
        sub: "web-terminal",
        aud: WS_TICKET_AUDIENCE,
        iss: WS_TICKET_ISSUER,
        jti: randomBytes(16).toString("base64url"),
        iat: now,
        nbf: now - 5,
        exp: now + TICKET_SECONDS
    }));
    const input = `${header}.${payload}`;
    const sig = createHmac("sha256", secret).update(input).digest("base64url");
    return `${input}.${sig}`;
}
