import "server-only";
import { randomBytes } from "node:crypto";

const EMAIL = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;
const TOKEN = /^[A-Za-z0-9._-]{1,64}$/;

export function isEmail(value) {
    return typeof value === "string" && value.length <= 254 && EMAIL.test(value);
}

export function headerValue(value) {
    return String(value ?? "").replace(/[\r\n]+/g, " ").trim();
}

export function encodeHeader(value) {
    const clean = headerValue(value);
    return /^[\x20-\x7e]*$/.test(clean) ? clean : `=?UTF-8?B?${Buffer.from(clean, "utf8").toString("base64")}?=`;
}

function wrap64(base64) {
    return base64.replace(/.{1,76}/g, "$&\r\n").trimEnd();
}

function boundary(tag) {
    return `tb-${tag}-${randomBytes(10).toString("hex")}`;
}

function address(email, name) {
    return name ? `${encodeHeader(name)} <${email}>` : `<${email}>`;
}

export function validateMessage(message) {
    if (!isEmail(message.from) || !isEmail(message.to))
        throw new Error("Invalid sender or recipient address");
    if (!message.subject || !message.text)
        throw new Error("A message needs a subject and a text body");
    if (message.amp && Buffer.byteLength(message.amp) > 200_000)
        throw new Error("The AMP part is over Gmail's 200 KB limit");
    for (const part of message.inline || []) {
        if (!TOKEN.test(part.cid) || !/^image\/(gif|png|jpeg)$/.test(part.type) || !TOKEN.test(part.filename))
            throw new Error("Invalid inline image");
    }
    return message;
}

export function buildMime(message, date = new Date()) {
    const m = validateMessage(message);
    const domain = m.from.split("@")[1];
    const id = headerValue(m.messageId || `${randomBytes(16).toString("hex")}@${domain}`).replace(/[<>]/g, "");
    const alt = boundary("alt");
    const headers = [
        `From: ${address(m.from, m.fromName)}`,
        `To: ${address(m.to)}`,
        `Subject: ${encodeHeader(m.subject)}`,
        `Date: ${date.toUTCString().replace("GMT", "+0000")}`,
        `Message-ID: <${id}>`,
        "MIME-Version: 1.0",
        "Auto-Submitted: auto-generated",
        "X-Auto-Response-Suppress: All",
        ...Object.entries(m.headers || {}).filter(([k]) => /^X-[A-Za-z0-9-]{1,40}$/.test(k)).map(([k, v]) => `${k}: ${headerValue(v)}`)
    ];
    const alternative = [
        `--${alt}`,
        "Content-Type: text/plain; charset=UTF-8",
        "Content-Transfer-Encoding: base64",
        "",
        wrap64(Buffer.from(m.text, "utf8").toString("base64")),
        ...(m.amp ? [
            `--${alt}`,
            "Content-Type: text/x-amp-html; charset=UTF-8",
            "Content-Transfer-Encoding: base64",
            "",
            wrap64(Buffer.from(m.amp, "utf8").toString("base64"))
        ] : []),
        `--${alt}`,
        "Content-Type: text/html; charset=UTF-8",
        "Content-Transfer-Encoding: base64",
        "",
        wrap64(Buffer.from(m.html || m.text, "utf8").toString("base64")),
        `--${alt}--`
    ];
    const inline = m.inline || [];
    if (!inline.length)
        return [...headers, `Content-Type: multipart/alternative; boundary="${alt}"`, "", ...alternative, ""].join("\r\n");
    const rel = boundary("rel");
    const parts = [`--${rel}`, `Content-Type: multipart/alternative; boundary="${alt}"`, "", ...alternative];
    for (const img of inline) {
        parts.push(
            `--${rel}`,
            `Content-Type: ${img.type}; name="${img.filename}"`,
            "Content-Transfer-Encoding: base64",
            `Content-ID: <${img.cid}>`,
            `Content-Disposition: inline; filename="${img.filename}"`,
            "",
            wrap64(img.base64)
        );
    }
    parts.push(`--${rel}--`);
    return [...headers, `Content-Type: multipart/related; type="multipart/alternative"; boundary="${rel}"`, "", ...parts, ""].join("\r\n");
}
