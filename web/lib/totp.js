import "server-only";
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const STEP_SECONDS = 30;
const DIGITS = 6;

export function base32Decode(text) {
    const clean = String(text || "").toUpperCase().replace(/[\s=-]/g, "");
    let bits = 0;
    let value = 0;
    const out = [];
    for (const ch of clean) {
        const index = BASE32.indexOf(ch);
        if (index < 0)
            throw new Error("Invalid base32 secret");
        value = (value << 5) | index;
        bits += 5;
        if (bits >= 8) {
            out.push((value >>> (bits - 8)) & 255);
            bits -= 8;
        }
    }
    return Buffer.from(out);
}

export function base32Encode(buffer) {
    let bits = 0;
    let value = 0;
    let out = "";
    for (const byte of buffer) {
        value = (value << 8) | byte;
        bits += 8;
        while (bits >= 5) {
            out += BASE32[(value >>> (bits - 5)) & 31];
            bits -= 5;
        }
    }
    if (bits > 0)
        out += BASE32[(value << (5 - bits)) & 31];
    return out;
}

export function newTotpSecret() {
    return base32Encode(randomBytes(20));
}

export function totpAt(secret, counter) {
    const key = base32Decode(secret);
    const message = Buffer.alloc(8);
    message.writeBigUInt64BE(BigInt(counter));
    const digest = createHmac("sha1", key).update(message).digest();
    const offset = digest[digest.length - 1] & 15;
    const code = ((digest[offset] & 127) << 24) | (digest[offset + 1] << 16) | (digest[offset + 2] << 8) | digest[offset + 3];
    return String(code % 10 ** DIGITS).padStart(DIGITS, "0");
}

export function totpEnabled() {
    const secret = process.env.TERMINAL_TOTP_SECRET;
    if (!secret)
        return false;
    try {
        return base32Decode(secret).length >= 16;
    }
    catch {
        return false;
    }
}

export function verifyTotp(input, nowMs = Date.now(), secret = process.env.TERMINAL_TOTP_SECRET) {
    const supplied = String(input ?? "").replace(/\D/g, "");
    if (supplied.length !== DIGITS || !secret)
        return { ok: false };
    const counter = Math.floor(nowMs / 1000 / STEP_SECONDS);
    let matched = null;
    for (const drift of [0, -1, 1]) {
        const ok = timingSafeEqual(Buffer.from(supplied), Buffer.from(totpAt(secret, counter + drift)));
        if (ok && matched === null)
            matched = counter + drift;
    }
    return matched === null ? { ok: false } : { ok: true, counter: matched };
}

export function otpauthUri(secret, account = "subhasish5702@gmail.com", issuer = "tiberius") {
    const label = encodeURIComponent(`${issuer}:${account}`);
    return `otpauth://totp/${label}?secret=${secret}&issuer=${encodeURIComponent(issuer)}&algorithm=SHA1&digits=${DIGITS}&period=${STEP_SECONDS}`;
}
