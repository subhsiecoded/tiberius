import "server-only";
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { cookies, headers } from "next/headers";
import { TRIAL, trialsEnabled } from "./trial.js";

const PRODUCTION = process.env.NODE_ENV === "production";

export const SESSION_COOKIE = PRODUCTION ? "__Host-tiberius_session" : "tiberius_session";
const SESSION_SECONDS = Math.round(Math.min(24, Math.max(1, Number(process.env.TERMINAL_SESSION_HOURS) || 12)) * 3600);
const TRIAL_SECONDS = Math.round(TRIAL.minutes * 60);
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

function subkey(purpose) {
    return createHmac("sha256", rootSecret()).update(`tiberius:v1:${purpose}`).digest();
}

export function trialKey() {
    return subkey("trial");
}

function sign(payload) {
    return createHmac("sha256", subkey("session")).update(payload).digest("base64url");
}

function sessionBinding() {
    const version = process.env.TERMINAL_SESSION_VERSION || "1";
    return createHmac("sha256", subkey("binding")).update(`v2\0${version}`).digest("base64url").slice(0, 22);
}

export function deviceBinding(userAgent) {
    return createHmac("sha256", subkey("device")).update(String(userAgent || "").slice(0, 512)).digest("base64url").slice(0, 22);
}

function safeEqual(a, b) {
    const left = Buffer.from(String(a));
    const right = Buffer.from(String(b));
    return left.length === right.length && timingSafeEqual(left, right);
}

export function createSessionCookieValue(userAgent = "", { trial = false } = {}) {
    const now = Math.floor(Date.now() / 1000);
    const claims = { v: 2, iat: now, exp: now + (trial ? TRIAL_SECONDS : SESSION_SECONDS), jti: randomBytes(16).toString("base64url"), bnd: sessionBinding(), dev: deviceBinding(userAgent) };
    if (trial)
        claims.r = "t";
    const payload = Buffer.from(JSON.stringify(claims), "utf8").toString("base64url");
    return `${payload}.${sign(payload)}`;
}

export function readSession(value, userAgent = "") {
    if (!value || typeof value !== "string" || value.length > 1024)
        return null;
    const [payload, supplied, extra] = value.split(".");
    if (!payload || !supplied || extra !== undefined)
        return null;
    let expected;
    try {
        expected = sign(payload);
    }
    catch {
        return null;
    }
    if (!safeEqual(supplied, expected))
        return null;
    try {
        const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
        const now = Math.floor(Date.now() / 1000);
        const trial = claims?.r === "t";
        if (claims?.r !== undefined && !trial)
            return null;
        const ok = claims?.v === 2
            && typeof claims.exp === "number" && typeof claims.iat === "number"
            && claims.exp > now
            && claims.iat <= now + CLOCK_SKEW_SECONDS
            && claims.exp - claims.iat <= (trial ? TRIAL_SECONDS : SESSION_SECONDS)
            && (!trial || trialsEnabled())
            && typeof claims.jti === "string"
            && typeof claims.bnd === "string" && safeEqual(claims.bnd, sessionBinding())
            && typeof claims.dev === "string" && safeEqual(claims.dev, deviceBinding(userAgent));
        return ok ? { role: trial ? "trial" : "owner", exp: claims.exp, iat: claims.iat, jti: claims.jti } : null;
    }
    catch {
        return null;
    }
}

export function verifySessionValue(value, userAgent = "") {
    return readSession(value, userAgent) !== null;
}

export async function getSession() {
    const [jar, head] = await Promise.all([cookies(), headers()]);
    return readSession(jar.get(SESSION_COOKIE)?.value, head.get("user-agent") || "");
}

export async function hasValidSession() {
    const [jar, head] = await Promise.all([cookies(), headers()]);
    return verifySessionValue(jar.get(SESSION_COOKIE)?.value, head.get("user-agent") || "");
}

export const TRIAL_COOKIE = PRODUCTION ? "__Host-tiberius_trial" : "tiberius_trial";
export const TRIAL_SESSION_SECONDS = TRIAL_SECONDS;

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

export function requestContext(request) {
    const h = request.headers;
    const decode = (v) => {
        try {
            return v ? decodeURIComponent(v).slice(0, 80) : "";
        }
        catch {
            return "";
        }
    };
    return {
        ip: (h.get("x-real-ip") || h.get("x-forwarded-for")?.split(",")[0] || "").trim().slice(0, 64),
        city: decode(h.get("x-vercel-ip-city")),
        country: decode(h.get("x-vercel-ip-country")),
        agent: (h.get("user-agent") || "").slice(0, 512)
    };
}
