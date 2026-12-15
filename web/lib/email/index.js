import "server-only";
import { windowAt } from "../access-code.js";
import { addressesValid, emailConfig, maskEmail } from "./config.js";
import { deliver } from "./delivery.js";
import { accessCodeEmail, lockoutAlertEmail, signInAlertEmail } from "./templates.js";
import { createResendTransport } from "./transports/resend.js";
import { createSmtpTransport } from "./transports/smtp.js";

export { maskEmail };

export function transports(config = emailConfig()) {
    return [createSmtpTransport(config.smtp), createResendTransport(config.resend)];
}

export function mailReady(config = emailConfig()) {
    return addressesValid(config) && transports(config).some((t) => t.ready);
}

export function mailConfig() {
    return emailConfig();
}

export function ampEnabled(config = emailConfig(), env = process.env) {
    return env.ACCESS_CODE_AMP !== "off" && config.from.toLowerCase() !== config.to.toLowerCase();
}

async function send(content, idempotencyKey, config = emailConfig()) {
    const message = { from: config.from, fromName: config.fromName, to: config.to, subject: content.subject, text: content.text, html: content.html,
        amp: ampEnabled(config) ? content.amp : undefined, inline: content.inline, headers: { "X-Tiberius-Kind": content.kind, "X-Entity-Ref-ID": idempotencyKey } };
    return deliver(message, transports(config), { idempotencyKey });
}

export async function sendAccessCode(reason = "rotation", requester = null, nowMs = Date.now()) {
    const config = emailConfig();
    const window = windowAt(nowMs);
    const content = accessCodeEmail({ window, reason, requester, nowMs, site: config.site });
    const key = reason === "rotation" ? `tb-rotation-${window}` : `tb-request-${window}-${nowMs}`;
    const result = await send(content, key, config);
    return { window, valid_until: content.subject.match(/(\d{2}:\d{2}) IST/)[1], transport: result.transport };
}

export async function sendSignInAlert(ctx, nowMs = Date.now()) {
    const config = emailConfig();
    const hours = Math.min(24, Math.max(1, Number(process.env.TERMINAL_SESSION_HOURS) || 12));
    return send(signInAlertEmail({ ...ctx, nowMs, sessionHours: hours, site: config.site }), `tb-signin-${nowMs}`, config);
}

export async function sendLockoutAlert(ctx, nowMs = Date.now()) {
    const config = emailConfig();
    return send(lockoutAlertEmail({ ...ctx, nowMs, site: config.site }), `tb-lockout-${nowMs}`, config);
}
