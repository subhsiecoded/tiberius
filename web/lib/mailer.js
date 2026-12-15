import "server-only";
import { codeFor, describeWindow, windowAt } from "./access-code.js";
import { isEmail, sendMail } from "./smtp.js";

const DEFAULT_ADDRESS = "subhasish5702@gmail.com";

export function mailConfig() {
    const from = (process.env.ACCESS_CODE_FROM || DEFAULT_ADDRESS).trim();
    return {
        host: (process.env.SMTP_HOST || "smtp.gmail.com").trim(),
        port: Number(process.env.SMTP_PORT || 465),
        user: (process.env.SMTP_USER || from).trim(),
        pass: String(process.env.SMTP_APP_PASSWORD || "").replace(/\s+/g, ""),
        from,
        to: (process.env.ACCESS_CODE_TO || DEFAULT_ADDRESS).trim(),
        fromName: "tiberius"
    };
}

export function mailReady() {
    const c = mailConfig();
    return Boolean(c.host && c.pass && isEmail(c.from) && isEmail(c.to) && c.port === 465);
}

export function maskEmail(address) {
    const [name, domain] = String(address).split("@");
    if (!domain)
        return "your inbox";
    return `${name.slice(0, 2)}${"•".repeat(Math.max(2, name.length - 3))}${name.slice(-1)}@${domain}`;
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]));
}

function shell(title, inner) {
    return `<!doctype html><html><body style="margin:0;padding:24px;background:#efe8d8;font-family:Georgia,'Times New Roman',serif;color:#1d1a14">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="480" cellpadding="0" cellspacing="0" style="max-width:480px;background:#f8f3e7;border:1px solid #d8cfba">
<tr><td style="padding:22px 26px 6px;font-size:22px;font-weight:bold">tiberius</td></tr>
<tr><td style="padding:0 26px 6px;font-size:18px">${escapeHtml(title)}</td></tr>
<tr><td style="padding:6px 26px 24px;font-family:Helvetica,Arial,sans-serif;font-size:14px;line-height:1.55;color:#3b352a">${inner}</td></tr>
</table></td></tr></table></body></html>`;
}

const REQUEST_NOTE = "Someone pressed \"Email me a code now\" on the sign-in page. If that wasn't you, ignore this email - nobody can sign in without the code in it.";
const FOOTER = "tiberius never sends sign-in links and never asks for this code anywhere except its own sign-in page.";

export function accessCodeEmail(window, reason = "rotation") {
    const code = codeFor(window);
    const when = describeWindow(window);
    const why = reason === "request" ? "You asked for a sign-in code." : "Your access code has rotated.";
    const subject = `tiberius access code · valid until ${when.until} IST`;
    const text = `${why}\n\nAccess code: ${code}\nValid ${when.from}-${when.until} IST, ${when.day}.\n\nA new code is sent every 30 minutes and the old one stops working 10 minutes after the next one starts. Signing in with this code sends you an alert.\n\n${reason === "request" ? `${REQUEST_NOTE}\n\n` : ""}${FOOTER}`;
    const html = shell(why, `<p style="margin:0 0 14px">Your access code</p>
<p style="margin:0 0 16px;font-family:'Courier New',monospace;font-size:30px;letter-spacing:3px;font-weight:bold;color:#1d1a14">${escapeHtml(code)}</p>
<p style="margin:0 0 14px">Valid <b>${escapeHtml(when.from)}–${escapeHtml(when.until)} IST</b>, ${escapeHtml(when.day)}. A new code arrives every 30 minutes.</p>
${reason === "request" ? `<p style="margin:0 0 14px">${escapeHtml(REQUEST_NOTE)}</p>` : ""}
<p style="margin:0;color:#6b6252;font-size:12px">${escapeHtml(FOOTER)}</p>`);
    return { subject, text, html, messageId: `access-${window}-${reason}-${Date.now().toString(36)}@tiberius.app` };
}

export async function sendAccessCode(reason = "rotation", nowMs = Date.now()) {
    const c = mailConfig();
    const window = windowAt(nowMs);
    const mail = accessCodeEmail(window, reason);
    await sendMail({ ...c, ...mail });
    return { window, valid_until: describeWindow(window).until };
}

export function signInAlertEmail({ ip, city, country, agent, when = new Date() }) {
    const stamp = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" }).format(when);
    const place = [city, country].filter(Boolean).join(", ") || "unknown location";
    const device = String(agent || "unknown device").slice(0, 180);
    const subject = `New sign-in to tiberius · ${stamp} IST`;
    const text = `Someone signed in to tiberius.\n\nWhen: ${stamp} IST\nWhere: ${place} (IP ${ip || "unknown"})\nDevice: ${device}\n\nIf this wasn't you: in Vercel, raise TERMINAL_SESSION_VERSION by 1 and redeploy. That signs out every device and changes every future access code immediately.\n\n${FOOTER}`;
    const html = shell("New sign-in", `<p style="margin:0 0 10px"><b>When</b><br>${escapeHtml(stamp)} IST</p>
<p style="margin:0 0 10px"><b>Where</b><br>${escapeHtml(place)} · IP ${escapeHtml(ip || "unknown")}</p>
<p style="margin:0 0 14px"><b>Device</b><br>${escapeHtml(device)}</p>
<p style="margin:0 0 10px">If this wasn't you: in Vercel, raise <b>TERMINAL_SESSION_VERSION</b> by 1 and redeploy. That signs out every device and changes every future access code at once.</p>
<p style="margin:0;color:#6b6252;font-size:12px">${escapeHtml(FOOTER)}</p>`);
    return { subject, text, html };
}

export async function sendSignInAlert(info) {
    await sendMail({ ...mailConfig(), ...signInAlertEmail(info) });
}

export function lockoutAlertEmail({ ip, city, country, failures }) {
    const place = [city, country].filter(Boolean).join(", ") || "unknown location";
    const subject = "tiberius blocked repeated wrong access codes";
    const text = `tiberius blocked ${failures} wrong access codes from ${place} (IP ${ip || "unknown"}). The sender is locked out for a growing period. Your current code is still safe - each code is 60 random bits and changes every 30 minutes.\n\n${FOOTER}`;
    const html = shell("Repeated wrong codes blocked", `<p style="margin:0 0 10px">${escapeHtml(String(failures))} wrong access codes came from ${escapeHtml(place)} (IP ${escapeHtml(ip || "unknown")}). That sender is now locked out for a growing period.</p>
<p style="margin:0;color:#6b6252;font-size:12px">Your current code is still safe: each code is 60 random bits and changes every 30 minutes. ${escapeHtml(FOOTER)}</p>`);
    return { subject, text, html };
}

export async function sendLockoutAlert(info) {
    await sendMail({ ...mailConfig(), ...lockoutAlertEmail(info) });
}
