import "server-only";

const BREAKER_THRESHOLD = 3;
const BREAKER_COOLDOWN_MS = 5 * 60_000;
const breakers = new Map();

function log(event, fields) {
    console.info(JSON.stringify({ event, ts: new Date().toISOString(), ...fields }));
}

export function breakerState(name, now = Date.now()) {
    const b = breakers.get(name) || { failures: 0, openUntil: 0 };
    return { ...b, open: b.openUntil > now };
}

function noteFailure(name, now) {
    const b = breakers.get(name) || { failures: 0, openUntil: 0 };
    b.failures += 1;
    if (b.failures >= BREAKER_THRESHOLD)
        b.openUntil = now + BREAKER_COOLDOWN_MS;
    breakers.set(name, b);
}

function noteSuccess(name) {
    breakers.set(name, { failures: 0, openUntil: 0 });
}

export function resetBreakers() {
    breakers.clear();
}

export function backoff(attempt, random = Math.random) {
    return Math.round(Math.min(4000, 400 * 2 ** attempt) * (0.75 + 0.5 * random()));
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function deliver(message, transports, { idempotencyKey, deadlineMs = 25_000, maxAttempts = 3, wait = sleep, now = Date.now } = {}) {
    const started = now();
    const usable = transports.filter((t) => t.ready);
    if (!usable.length)
        throw new Error("No email transport is configured");
    const ordered = [...usable.filter((t) => !breakerState(t.name, now()).open), ...usable.filter((t) => breakerState(t.name, now()).open)];
    const errors = [];
    for (const transport of ordered) {
        for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
            const remaining = deadlineMs - (now() - started);
            if (remaining <= 500)
                break;
            try {
                const result = await transport.send(message, { idempotencyKey, timeoutMs: Math.min(15_000, remaining) });
                noteSuccess(transport.name);
                log("email_sent", { kind: message.headers?.["X-Tiberius-Kind"] || "email", transport: transport.name, attempts: attempt + 1, ms: now() - started, id: result?.id || null });
                return { transport: transport.name, attempts: attempt + 1, id: result?.id || null };
            }
            catch (err) {
                errors.push(`${transport.name}: ${err.message}`);
                log("email_attempt_failed", { transport: transport.name, attempt: attempt + 1, transient: Boolean(err.transient), code: err.code || null, step: err.step || null });
                if (!err.transient)
                    break;
                if (attempt + 1 < maxAttempts)
                    await wait(Math.min(backoff(attempt), Math.max(0, deadlineMs - (now() - started) - 500)));
            }
        }
        noteFailure(transport.name, now());
    }
    const error = new Error(`Email delivery failed (${errors.slice(-3).join("; ")})`);
    error.attempts = errors.length;
    throw error;
}
