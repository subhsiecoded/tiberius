import "server-only";

// Brute-force protection for the shared access password.
//
// Per client: 5 free attempts, then an exponential lockout (30 s, 60 s,
// 2 min ... capped at 1 h). Globally: if more than 30 failures arrive within
// a minute from anywhere, every login is paused for a minute - this caps
// distributed guessing even when an attacker rotates IPs or spoofs
// forwarding headers. State is in-memory per server instance, which is a
// best-effort layer on serverless hosts; the long random password is the
// primary defence.

const FREE_ATTEMPTS = 5;
const BASE_LOCK_MS = 30_000;
const MAX_LOCK_MS = 60 * 60_000;
const GLOBAL_WINDOW_MS = 60_000;
const GLOBAL_MAX_FAILURES = 30;
const MAX_TRACKED_CLIENTS = 5_000;
const FORGET_AFTER_MS = 24 * 60 * 60_000;

const clients = new Map();
let globalFailures = [];
let globalLockedUntil = 0;

export function clientKey(request) {
    const real = request.headers.get("x-real-ip");
    const forwarded = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
    return String(real || forwarded || "unknown").slice(0, 64);
}

function prune(now) {
    globalFailures = globalFailures.filter((ts) => now - ts < GLOBAL_WINDOW_MS);
    if (clients.size <= MAX_TRACKED_CLIENTS)
        return;
    for (const [key, entry] of clients) {
        if (now - entry.lastSeen > FORGET_AFTER_MS || clients.size > MAX_TRACKED_CLIENTS)
            clients.delete(key);
        if (clients.size <= MAX_TRACKED_CLIENTS / 2)
            break;
    }
}

/** Returns 0 when a login attempt may proceed, else milliseconds to wait. */
export function lockedFor(key) {
    const now = Date.now();
    prune(now);
    const entry = clients.get(key);
    const clientWait = entry ? Math.max(0, entry.lockedUntil - now) : 0;
    return Math.max(clientWait, Math.max(0, globalLockedUntil - now));
}

export function recordFailure(key) {
    const now = Date.now();
    const entry = clients.get(key) || { failures: 0, lockedUntil: 0, lastSeen: now };
    entry.failures += 1;
    entry.lastSeen = now;
    if (entry.failures >= FREE_ATTEMPTS) {
        const exponent = entry.failures - FREE_ATTEMPTS;
        entry.lockedUntil = now + Math.min(BASE_LOCK_MS * 2 ** exponent, MAX_LOCK_MS);
    }
    clients.set(key, entry);

    globalFailures.push(now);
    prune(now);
    if (globalFailures.length > GLOBAL_MAX_FAILURES)
        globalLockedUntil = now + GLOBAL_WINDOW_MS;
}

export function recordSuccess(key) {
    clients.delete(key);
}
