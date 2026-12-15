import "server-only";
import { randomBytes } from "node:crypto";
import tls from "node:tls";

const EMAIL = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;

export function isEmail(value) {
    return typeof value === "string" && value.length <= 254 && EMAIL.test(value);
}

function headerValue(value) {
    return String(value ?? "").replace(/[\r\n]+/g, " ").trim();
}

function encodeHeader(value) {
    const clean = headerValue(value);
    return /^[\x20-\x7e]*$/.test(clean) ? clean : `=?UTF-8?B?${Buffer.from(clean, "utf8").toString("base64")}?=`;
}

function wrap64(text) {
    return Buffer.from(text, "utf8").toString("base64").replace(/.{1,76}/g, "$&\r\n").trimEnd();
}

export function buildMessage({ from, fromName, to, subject, text, html, messageId, date = new Date() }) {
    const boundary = `tb-${randomBytes(12).toString("hex")}`;
    const domain = from.split("@")[1];
    const id = messageId || `${randomBytes(16).toString("hex")}@${domain}`;
    const lines = [
        `From: ${fromName ? `${encodeHeader(fromName)} ` : ""}<${from}>`,
        `To: <${to}>`,
        `Subject: ${encodeHeader(subject)}`,
        `Date: ${date.toUTCString().replace("GMT", "+0000")}`,
        `Message-ID: <${headerValue(id).replace(/[<>]/g, "")}>`,
        "MIME-Version: 1.0",
        "Auto-Submitted: auto-generated",
        "X-Auto-Response-Suppress: All",
        `Content-Type: multipart/alternative; boundary="${boundary}"`,
        "",
        `--${boundary}`,
        "Content-Type: text/plain; charset=UTF-8",
        "Content-Transfer-Encoding: base64",
        "",
        wrap64(text),
        `--${boundary}`,
        "Content-Type: text/html; charset=UTF-8",
        "Content-Transfer-Encoding: base64",
        "",
        wrap64(html || text),
        `--${boundary}--`,
        ""
    ];
    return lines.join("\r\n");
}

class Session {
    constructor(socket, timeoutMs) {
        this.socket = socket;
        this.buffer = "";
        this.waiters = [];
        this.failure = null;
        socket.setEncoding("utf8");
        socket.setTimeout(timeoutMs, () => this.fail(new Error("SMTP server timed out")));
        socket.on("data", (chunk) => {
            this.buffer += chunk;
            this.drain();
        });
        socket.on("error", (err) => this.fail(err));
        socket.on("close", () => this.fail(new Error("SMTP connection closed")));
    }

    fail(err) {
        if (!this.failure)
            this.failure = err;
        for (const w of this.waiters.splice(0))
            w.reject(this.failure);
    }

    drain() {
        while (this.waiters.length) {
            const lines = this.buffer.split("\r\n");
            const end = lines.findIndex((line) => /^\d{3} /.test(line) || /^\d{3}$/.test(line));
            if (end < 0)
                return;
            const reply = lines.slice(0, end + 1);
            this.buffer = lines.slice(end + 1).join("\r\n");
            const code = Number(reply[end].slice(0, 3));
            this.waiters.shift().resolve({ code, text: reply.map((l) => l.slice(4)).join("\n") });
        }
    }

    read() {
        if (this.failure)
            return Promise.reject(this.failure);
        return new Promise((resolve, reject) => {
            this.waiters.push({ resolve, reject });
            this.drain();
        });
    }

    async expect(codes, step) {
        const reply = await this.read();
        if (!codes.includes(reply.code)) {
            const err = new Error(`SMTP ${step} failed with ${reply.code}`);
            err.code = reply.code;
            err.step = step;
            throw err;
        }
        return reply;
    }

    async command(line, codes, step) {
        this.socket.write(`${line}\r\n`);
        return this.expect(codes, step);
    }
}

export async function sendMail({ host, port = 465, user, pass, from, fromName, to, subject, text, html, messageId, timeoutMs = 15000, tlsOptions = {} }) {
    if (!isEmail(from) || !isEmail(to))
        throw new Error("Invalid sender or recipient address");
    if (!host || !user || !pass)
        throw new Error("SMTP is not configured");
    const message = buildMessage({ from, fromName, to, subject, text, html, messageId });
    const socket = tls.connect({ host, port, servername: host, minVersion: "TLSv1.2", ...tlsOptions });
    const session = new Session(socket, timeoutMs);
    try {
        await new Promise((resolve, reject) => {
            socket.once("secureConnect", resolve);
            socket.once("error", reject);
        });
        await session.expect([220], "greeting");
        await session.command("EHLO tiberius.app", [250], "EHLO");
        const token = Buffer.from(`\0${user}\0${pass}`, "utf8").toString("base64");
        await session.command(`AUTH PLAIN ${token}`, [235], "AUTH");
        await session.command(`MAIL FROM:<${from}>`, [250], "MAIL FROM");
        await session.command(`RCPT TO:<${to}>`, [250, 251], "RCPT TO");
        await session.command("DATA", [354], "DATA");
        const body = message.replace(/\r\n\./g, "\r\n..");
        const reply = await session.command(`${body}\r\n.`, [250], "message");
        socket.write("QUIT\r\n");
        return { accepted: true, response: reply.text.slice(0, 200) };
    }
    finally {
        setTimeout(() => socket.destroy(), 200).unref?.();
    }
}
