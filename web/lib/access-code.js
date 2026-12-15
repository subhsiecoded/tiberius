import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";

export const WINDOW_SECONDS = 30 * 60;
export const GRACE_SECONDS = 10 * 60;
const ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const CODE_LENGTH = 12;
const WEAK_PREFIX = /^(replace-with-|change-this-|dev-only-)/i;

function rootSecret() {
    const value = process.env.TERMINAL_SESSION_SECRET;
    if (typeof value !== "string" || value.length < 32 || WEAK_PREFIX.test(value))
        throw new Error("TERMINAL_SESSION_SECRET must be a unique random value of at least 32 characters");
    return value;
}

function codeKey() {
    const version = process.env.TERMINAL_SESSION_VERSION || "1";
    return createHmac("sha256", rootSecret()).update(`tiberius:v2:access-code:${version}`).digest();
}

export function windowAt(nowMs = Date.now()) {
    return Math.floor(nowMs / 1000 / WINDOW_SECONDS);
}

export function windowBounds(window) {
    const start = window * WINDOW_SECONDS * 1000;
    const end = (window + 1) * WINDOW_SECONDS * 1000;
    return { start, end, graceEnd: end + GRACE_SECONDS * 1000 };
}

export function rawCodeFor(window) {
    const digest = createHmac("sha256", codeKey()).update(`window:${window}`).digest();
    let bits = 0n;
    for (let i = 0; i < 8; i += 1)
        bits = (bits << 8n) | BigInt(digest[i]);
    let out = "";
    for (let i = 0; i < CODE_LENGTH; i += 1) {
        out += ALPHABET[Number(bits & 31n)];
        bits >>= 5n;
    }
    return out;
}

export function formatCode(raw) {
    return raw.match(/.{1,4}/g).join("-");
}

export function codeFor(window) {
    return formatCode(rawCodeFor(window));
}

export function normalizeCode(input) {
    return String(input ?? "")
        .toUpperCase()
        .replace(/[O]/g, "0")
        .replace(/[IL]/g, "1")
        .replace(/[^0-9A-Z]/g, "")
        .slice(0, 64);
}

function same(a, b) {
    const left = Buffer.from(a);
    const right = Buffer.from(b);
    return left.length === right.length && timingSafeEqual(left, right);
}

export function verifyAccessCode(input, nowMs = Date.now()) {
    const supplied = normalizeCode(input);
    const current = windowAt(nowMs);
    const inGrace = nowMs < windowBounds(current - 1).graceEnd;
    const candidates = [current, current - 1];
    let matched = null;
    for (const window of candidates) {
        const ok = same(supplied.padEnd(CODE_LENGTH, "#"), rawCodeFor(window));
        if (ok && matched === null && (window === current || inGrace))
            matched = window;
    }
    return matched === null ? { ok: false } : { ok: true, window: matched };
}

export function describeWindow(window, timeZone = "Asia/Kolkata") {
    const { start, graceEnd } = windowBounds(window);
    const fmt = new Intl.DateTimeFormat("en-IN", { timeZone, hour: "2-digit", minute: "2-digit", hour12: false });
    const day = new Intl.DateTimeFormat("en-IN", { timeZone, day: "numeric", month: "short", year: "numeric" });
    return { from: fmt.format(new Date(start)), until: fmt.format(new Date(graceEnd)), day: day.format(new Date(start)) };
}
