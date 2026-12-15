import "server-only";
import { validateMessage } from "../mime.js";
import { TransportError } from "./smtp.js";

const ENDPOINT = "https://api.resend.com/emails";

export function resendPayload(message, from) {
    const m = validateMessage({ ...message, from: from.email });
    return {
        from: from.name ? `${from.name} <${from.email}>` : from.email,
        to: [m.to],
        subject: m.subject,
        text: m.text,
        html: m.html,
        headers: Object.fromEntries(Object.entries(m.headers || {}).filter(([k]) => /^X-[A-Za-z0-9-]{1,40}$/.test(k))),
        attachments: (m.inline || []).map((img) => ({ filename: img.filename, content: img.base64, content_type: img.type, content_id: img.cid }))
    };
}

export function createResendTransport(config, fetcher = globalThis.fetch) {
    return {
        name: "resend",
        ready: Boolean(config.apiKey && config.from?.email),
        async send(message, { idempotencyKey, timeoutMs = 12000 } = {}) {
            let response;
            try {
                response = await fetcher(ENDPOINT, {
                    method: "POST",
                    headers: {
                        Authorization: `Bearer ${config.apiKey}`,
                        "Content-Type": "application/json",
                        ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {})
                    },
                    body: JSON.stringify(resendPayload(message, config.from)),
                    signal: AbortSignal.timeout(timeoutMs)
                });
            }
            catch (err) {
                throw new TransportError(`Resend request failed: ${err.name}`, { transient: true, step: "request" });
            }
            let data = {};
            try {
                data = await response.json();
            }
            catch {
                data = {};
            }
            if (!response.ok)
                throw new TransportError(`Resend rejected the email with ${response.status}`, { transient: response.status === 429 || response.status >= 500, code: response.status, step: "api" });
            return { id: data.id || null, response: "accepted" };
        }
    };
}
