import "server-only";
import tls from "node:tls";
import { buildMime } from "../mime.js";

export class TransportError extends Error {
    constructor(message, { transient = false, code = null, step = null } = {}) {
        super(message);
        this.transient = transient;
        this.code = code;
        this.step = step;
    }
}

class Session {
    constructor(socket, timeoutMs) {
        this.socket = socket;
        this.buffer = "";
        this.waiters = [];
        this.failure = null;
        socket.setEncoding("utf8");
        socket.setTimeout(timeoutMs, () => this.fail(new TransportError("SMTP server timed out", { transient: true, step: "timeout" })));
        socket.on("data", (chunk) => {
            this.buffer += chunk;
            this.drain();
        });
        socket.on("error", (err) => this.fail(new TransportError(err.message, { transient: !/certificate|self.signed|altname/i.test(err.message), step: "socket" })));
        socket.on("close", () => this.fail(new TransportError("SMTP connection closed", { transient: true, step: "close" })));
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
            const end = lines.findIndex((line) => /^\d{3}( |$)/.test(line));
            if (end < 0)
                return;
            const reply = lines.slice(0, end + 1);
            this.buffer = lines.slice(end + 1).join("\r\n");
            this.waiters.shift().resolve({ code: Number(reply[end].slice(0, 3)), text: reply.map((l) => l.slice(4)).join("\n") });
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
        if (!codes.includes(reply.code))
            throw new TransportError(`SMTP ${step} failed with ${reply.code}`, { transient: reply.code >= 400 && reply.code < 500, code: reply.code, step });
        return reply;
    }

    async command(line, codes, step) {
        this.socket.write(`${line}\r\n`);
        return this.expect(codes, step);
    }
}

export async function sendRaw({ host, port = 465, user, pass, from, to, raw, timeoutMs = 15000, tlsOptions = {} }) {
    if (!host || !user || !pass)
        throw new TransportError("SMTP is not configured", { step: "config" });
    const socket = tls.connect({ host, port, servername: host, minVersion: "TLSv1.2", ...tlsOptions });
    const session = new Session(socket, timeoutMs);
    try {
        await new Promise((resolve, reject) => {
            socket.once("secureConnect", resolve);
            socket.once("error", reject);
        }).catch((err) => {
            throw new TransportError(err.message, { transient: !/certificate|self.signed|altname/i.test(err.message), step: "tls" });
        });
        await session.expect([220], "greeting");
        await session.command("EHLO tiberius.app", [250], "EHLO");
        const token = Buffer.from(`\0${user}\0${pass}`, "utf8").toString("base64");
        await session.command(`AUTH PLAIN ${token}`, [235], "AUTH");
        await session.command(`MAIL FROM:<${from}>`, [250], "MAIL FROM");
        await session.command(`RCPT TO:<${to}>`, [250, 251], "RCPT TO");
        await session.command("DATA", [354], "DATA");
        const body = raw.replace(/\r\n\./g, "\r\n..");
        const reply = await session.command(`${body}\r\n.`, [250], "message");
        socket.write("QUIT\r\n");
        return { id: (reply.text.match(/[A-Za-z0-9._-]{8,}/) || [null])[0], response: reply.text.slice(0, 200) };
    }
    finally {
        setTimeout(() => socket.destroy(), 200).unref?.();
    }
}

export function createSmtpTransport(config, connect = sendRaw) {
    return {
        name: "smtp",
        ready: Boolean(config.host && config.user && config.pass && config.port === 465),
        async send(message) {
            const raw = buildMime(message);
            return connect({ ...config, from: message.from, to: message.to, raw });
        }
    };
}
