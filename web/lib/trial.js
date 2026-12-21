import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";

function clampEnv(name, low, high, fallback) {
    const n = Number(process.env[name]);
    return Number.isFinite(n) && n > 0 ? Math.min(high, Math.max(low, n)) : fallback;
}

export const TRIAL = {
    minutes: clampEnv("TERMINAL_TRIAL_MINUTES", 5, 120, 30),
    aiQuestions: Math.round(clampEnv("TERMINAL_TRIAL_AI_QUESTIONS", 1, 20, 5)),
    bits: Math.round(clampEnv("TERMINAL_TRIAL_POW_BITS", 12, 24, 16)),
    perAddressPerDay: Math.round(clampEnv("TERMINAL_TRIALS_PER_ADDRESS", 1, 20, 2)),
    perHour: Math.round(clampEnv("TERMINAL_TRIALS_PER_HOUR", 1, 1000, 40)),
    challengeMs: 2 * 60_000,
    deviceDayMs: 24 * 3600_000
};

export function trialsEnabled() {
    return String(process.env.TERMINAL_TRIALS || "on").trim().toLowerCase() !== "off";
}

function b64(buf) {
    return Buffer.from(buf).toString("base64url");
}

function mac(key, raw) {
    return createHmac("sha256", key).update(raw).digest("base64url").slice(0, 32);
}

function equal(a, b) {
    const x = Buffer.from(String(a));
    const y = Buffer.from(String(b));
    return x.length === y.length && timingSafeEqual(x, y);
}

function readSigned(key, token, maxLength = 600) {
    if (typeof token !== "string" || token.length > maxLength)
        return null;
    const [raw, sig, extra] = token.split(".");
    if (!raw || !sig || extra !== undefined || !equal(sig, mac(key, raw)))
        return null;
    try {
        const body = JSON.parse(Buffer.from(raw, "base64url").toString("utf8"));
        return body && typeof body === "object" ? body : null;
    }
    catch {
        return null;
    }
}

function writeSigned(key, body) {
    const raw = b64(JSON.stringify(body));
    return `${raw}.${mac(key, raw)}`;
}

export function leadingZeroBits(buffer) {
    let bits = 0;
    for (const byte of buffer) {
        if (byte === 0) {
            bits += 8;
            continue;
        }
        bits += Math.clz32(byte) - 24;
        break;
    }
    return bits;
}

export function powDigest(nonce, solution) {
    return createHash("sha256").update(`tiberius-trial:${nonce}:${solution}`).digest();
}

export function makeChallenge(key, now = Date.now(), bits = TRIAL.bits) {
    const body = { k: "pow", n: b64(randomBytes(16)), b: bits, x: now + TRIAL.challengeMs };
    return { token: writeSigned(key, body), nonce: body.n, bits, expires: body.x };
}

const spent = new Map();

export function checkSolution(key, token, solution, now = Date.now()) {
    const body = readSigned(key, token);
    if (!body || body.k !== "pow" || typeof body.n !== "string" || !Number.isInteger(body.b))
        return { ok: false, reason: "invalid" };
    if (body.x < now)
        return { ok: false, reason: "expired" };
    if (typeof solution !== "string" || !/^\d{1,12}$/.test(solution))
        return { ok: false, reason: "invalid" };
    if (leadingZeroBits(powDigest(body.n, solution)) < body.b)
        return { ok: false, reason: "wrong" };
    for (const [n, x] of spent)
        if (x < now)
            spent.delete(n);
    if (spent.has(body.n))
        return { ok: false, reason: "reused" };
    spent.set(body.n, body.x);
    return { ok: true, nonce: body.n };
}

export function deviceMark(key, now = Date.now()) {
    return writeSigned(key, { k: "dev", x: now + TRIAL.deviceDayMs });
}

export function deviceUsedTrial(key, value, now = Date.now()) {
    const body = readSigned(key, value);
    return Boolean(body && body.k === "dev" && typeof body.x === "number" && body.x > now);
}

export class TrialLimiter {
    constructor(perAddress = TRIAL.perAddressPerDay, perHour = TRIAL.perHour, maxKeys = 20000) {
        this.perAddress = perAddress;
        this.perHour = perHour;
        this.maxKeys = maxKeys;
        this.addresses = new Map();
        this.recent = [];
    }
    check(address, now = Date.now()) {
        this.recent = this.recent.filter((t) => now - t < 3600_000);
        if (this.recent.length >= this.perHour)
            return { ok: false, reason: "busy", retryAfter: Math.ceil((this.recent[0] + 3600_000 - now) / 1000) };
        const list = (this.addresses.get(address) || []).filter((t) => now - t < TRIAL.deviceDayMs);
        if (list.length >= this.perAddress)
            return { ok: false, reason: "address", retryAfter: Math.ceil((list[0] + TRIAL.deviceDayMs - now) / 1000) };
        return { ok: true };
    }
    record(address, now = Date.now()) {
        const list = (this.addresses.get(address) || []).filter((t) => now - t < TRIAL.deviceDayMs);
        list.push(now);
        this.addresses.delete(address);
        this.addresses.set(address, list);
        this.recent.push(now);
        while (this.addresses.size > this.maxKeys)
            this.addresses.delete(this.addresses.keys().next().value);
    }
}

export class AiQuota {
    constructor(limit = TRIAL.aiQuestions, maxKeys = 20000) {
        this.limit = limit;
        this.maxKeys = maxKeys;
        this.used = new Map();
    }
    take(id, expiresAt) {
        const now = Date.now();
        const entry = this.used.get(id) || { n: 0, x: expiresAt };
        if (entry.n >= this.limit)
            return { ok: false, left: 0 };
        entry.n += 1;
        this.used.set(id, entry);
        if (this.used.size > this.maxKeys)
            for (const [k, v] of this.used)
                if (v.x < now)
                    this.used.delete(k);
        return { ok: true, left: this.limit - entry.n };
    }
}
