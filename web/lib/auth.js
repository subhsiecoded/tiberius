import "server-only";
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { cookies } from "next/headers";

const PRODUCTION = process.env.NODE_ENV === "production";

// `__Host-` cookies are only accepted by browsers when Secure, Path=/ and
// host-only, so a sibling subdomain or a plain-HTTP response can never plant
// or overwrite the session. Local http://localhost development cannot use
// Secure cookies reliably, so it keeps a plain name.
export const SESSION_COOKIE = PRODUCTION ? "__Host-tiberius_session" : "tiberius_session";
const SESSION_SECONDS = 60 * 60 * 12;
const CLOCK_SKEW_SECONDS = 60;

const WEAK_PREFIX = /^(replace-with-|change-this-|dev-only-)/i;

export function isStrongSecret(value, minLength = 32) {
    return typeof value === "string" && value.length >= minLength && !WEAK_PREFIX.test(value);
}

function rootSecret() {
    const value = process.env.TERMINAL_SESSION_SECRET;
    if (!isStrongSecret(value)) {
        throw new Error("TERMINAL_SESSION_SECRET must be a unique random value of at least 32 characters");
    }
    return value;
}

// Independent sub-keys per purpose, so a signature made for one job can
// never be replayed as a valid value for another.
function subkey(purpose) {
    return createHmac("sha256", rootSecret()).update(`tiberius:v1:${purpose}`).digest();
}

function sign(payload) {
    return createHmac("sha256", subkey("session")).update(payload).digest("base64url");
}

// Every session is bound to the current access password and an optional
// version string: rotating TERMINAL_ACCESS_PASSWORD, or bumping
// TERMINAL_SESSION_VERSION, signs every existing browser out immediately.
function sessionBinding() {
    const password = process.env.TERMINAL_ACCESS_PASSWORD || "";
    const version = process.env.TERMINAL_SESSION_VERSION || "1";
    return createHmac("sha256", subkey("binding")).update(`${version}\0${password}`).digest("base64url").slice(0, 22);
}

function safeEqual(a, b) {
    const left = Buffer.from(String(a));
    const right = Buffer.from(String(b));
    return left.length === right.length && timingSafeEqual(left, right);
}

/**
 * Constant-time password check. Both sides are HMAC'd first so the
 * comparison is always 32 bytes vs 32 bytes - neither the password's
 * length nor its prefix leaks through response timing.
 */
export function verifyAccessPassword(supplied) {
    const configured = process.env.TERMINAL_ACCESS_PASSWORD || "";
    if (!configured)
        return false;
    const key = subkey("password-compare");
    const a = createHmac("sha256", key).update(String(supplied ?? ""), "utf8").digest();
    const b = createHmac("sha256", key).update(configured, "utf8").digest();
    return timingSafeEqual(a, b);
}

export function createSessionCookieValue() {
    const now = Math.floor(Date.now() / 1000);
    const claims = { v: 1, iat: now, exp: now + SESSION_SECONDS, jti: randomBytes(16).toString("base64url"), bnd: sessionBinding() };
    const payload = Buffer.from(JSON.stringify(claims), "utf8").toString("base64url");
    return `${payload}.${sign(payload)}`;
}

export function verifySessionValue(value) {
    if (!value || typeof value !== "string" || value.length > 1024)
        return false;
    const [payload, supplied, extra] = value.split(".");
    if (!payload || !supplied || extra !== undefined)
        return false;
    let expected;
    try {
        expected = sign(payload);
    }
    catch {
        return false;
    }
    if (!safeEqual(supplied, expected))
        return false;
    try {
        const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
        const now = Math.floor(Date.now() / 1000);
        return claims?.v === 1
            && typeof claims.exp === "number" && typeof claims.iat === "number"
            && claims.exp > now
            && claims.iat <= now + CLOCK_SKEW_SECONDS
            && claims.exp - claims.iat <= SESSION_SECONDS
            && typeof claims.bnd === "string" && safeEqual(claims.bnd, sessionBinding());
    }
    catch {
        return false;
    }
}

export async function hasValidSession() {
    const jar = await cookies();
    return verifySessionValue(jar.get(SESSION_COOKIE)?.value);
}

export function sessionCookie(value, maxAge = SESSION_SECONDS) {
    return {
        name: SESSION_COOKIE,
        value,
        httpOnly: true,
        secure: PRODUCTION,
        sameSite: "strict",
        path: "/",
        priority: "high",
        maxAge
    };
}

/**
 * CSRF defence for state-changing requests. Modern browsers attach
 * Sec-Fetch-Site and/or Origin to every POST; anything cross-site (or a
 * request that carries neither header) is refused.
 */
export function isSameOriginRequest(request) {
    const site = request.headers.get("sec-fetch-site");
    if (site && site !== "same-origin")
        return false;
    const origin = request.headers.get("origin");
    if (!origin)
        return site === "same-origin";
    const host = request.headers.get("x-forwarded-host") || request.headers.get("host");
    try {
        return Boolean(host) && new URL(origin).host === host;
    }
    catch {
        return false;
    }
}
