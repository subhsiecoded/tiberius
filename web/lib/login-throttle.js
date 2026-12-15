import "server-only";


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
    return { failures: entry.failures, justLocked: entry.failures === FREE_ATTEMPTS || globalFailures.length === GLOBAL_MAX_FAILURES + 1 };
}

const ALERT_GAP_MS = 15 * 60_000;
let lastAlertAt = 0;

export function shouldSendAlert(now = Date.now()) {
    if (now - lastAlertAt < ALERT_GAP_MS)
        return false;
    lastAlertAt = now;
    return true;
}

const CODE_REQUEST_LIMIT = 3;
const CODE_REQUEST_WINDOW_MS = 15 * 60_000;
const CODE_REQUEST_GLOBAL_LIMIT = 8;
const CODE_REQUEST_GLOBAL_WINDOW_MS = 60 * 60_000;
const codeRequests = new Map();
let globalCodeRequests = [];

export function codeRequestWait(key, now = Date.now()) {
    globalCodeRequests = globalCodeRequests.filter((ts) => now - ts < CODE_REQUEST_GLOBAL_WINDOW_MS);
    const mine = (codeRequests.get(key) || []).filter((ts) => now - ts < CODE_REQUEST_WINDOW_MS);
    codeRequests.set(key, mine);
    if (codeRequests.size > MAX_TRACKED_CLIENTS)
        codeRequests.clear();
    const waits = [0];
    if (mine.length >= CODE_REQUEST_LIMIT)
        waits.push(mine[0] + CODE_REQUEST_WINDOW_MS - now);
    if (globalCodeRequests.length >= CODE_REQUEST_GLOBAL_LIMIT)
        waits.push(globalCodeRequests[0] + CODE_REQUEST_GLOBAL_WINDOW_MS - now);
    return Math.max(...waits);
}

export function recordCodeRequest(key, now = Date.now()) {
    codeRequests.set(key, [...(codeRequests.get(key) || []), now]);
    globalCodeRequests.push(now);
}

export function recordSuccess(key) {
    clients.delete(key);
}
