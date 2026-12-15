import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import tls from "node:tls";
import { test } from "node:test";

process.env.TERMINAL_SESSION_SECRET = "s".repeat(20) + "unit-test-secret-value-1234";
process.env.TERMINAL_SESSION_VERSION = "1";

const ac = await import("../lib/access-code.js");
const totp = await import("../lib/totp.js");
const mime = await import("../lib/email/mime.js");
const smtp = await import("../lib/email/transports/smtp.js");
const templates = await import("../lib/email/templates.js");
const mailer = await import("../lib/mailer.js");
const throttle = await import("../lib/login-throttle.js");

const T0 = Date.UTC(2026, 11, 15, 9, 0, 0);

test("codes are 12 symbols, stable within a window and different across windows", () => {
    const w = ac.windowAt(T0);
    assert.match(ac.codeFor(w), /^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/);
    assert.equal(ac.windowAt(T0 + 29 * 60_000), w);
    assert.equal(ac.windowAt(T0 + 30 * 60_000), w + 1);
    const seen = new Set(Array.from({ length: 200 }, (_, i) => ac.rawCodeFor(w + i)));
    assert.equal(seen.size, 200);
});

test("verify accepts the current code in any format and rejects others", () => {
    const w = ac.windowAt(T0);
    const code = ac.codeFor(w);
    assert.deepEqual(ac.verifyAccessCode(code, T0 + 60_000), { ok: true, window: w });
    assert.equal(ac.verifyAccessCode(code.toLowerCase().replace(/-/g, " "), T0 + 60_000).ok, true);
    assert.equal(ac.verifyAccessCode(code.replace(/0/g, "O").replace(/1/g, "I"), T0 + 60_000).ok, true);
    assert.equal(ac.verifyAccessCode("", T0).ok, false);
    assert.equal(ac.verifyAccessCode(code.slice(0, -1) + (code.endsWith("Z") ? "Y" : "Z"), T0 + 60_000).ok, false);
    assert.equal(ac.verifyAccessCode(ac.codeFor(w + 1), T0 + 60_000).ok, false);
});

test("the previous code keeps working for 10 minutes after rotation, then expires", () => {
    const w = ac.windowAt(T0);
    const old = ac.codeFor(w - 1);
    assert.equal(ac.verifyAccessCode(old, T0 + 9 * 60_000).ok, true);
    assert.equal(ac.verifyAccessCode(old, T0 + 10 * 60_000 + 1).ok, false);
    assert.equal(ac.verifyAccessCode(ac.codeFor(w - 2), T0 + 60_000).ok, false);
});

test("bumping the session version changes every code", () => {
    const w = ac.windowAt(T0);
    const before = ac.codeFor(w);
    process.env.TERMINAL_SESSION_VERSION = "2";
    assert.notEqual(ac.codeFor(w), before);
    process.env.TERMINAL_SESSION_VERSION = "1";
    assert.equal(ac.codeFor(w), before);
});

test("windows show IST times", () => {
    const w = ac.windowAt(T0);
    assert.deepEqual(ac.describeWindow(w), { from: "14:30", until: "15:10", day: "15 Dec 2026" });
});

test("TOTP matches the RFC 6238 vectors and rejects replays outside the drift", () => {
    const secret = totp.base32Encode(Buffer.from("12345678901234567890"));
    assert.equal(totp.totpAt(secret, Math.floor(59 / 30)), "287082");
    assert.equal(totp.totpAt(secret, Math.floor(1111111109 / 30)), "081804");
    assert.equal(totp.totpAt(secret, Math.floor(2000000000 / 30)), "279037");
    const now = 1111111109 * 1000;
    assert.equal(totp.verifyTotp("081804", now, secret).ok, true);
    assert.equal(totp.verifyTotp("081 804", now + 30_000, secret).ok, true);
    assert.equal(totp.verifyTotp("081804", now + 120_000, secret).ok, false);
    assert.equal(totp.verifyTotp("12345", now, secret).ok, false);
    assert.equal(totp.base32Decode(totp.newTotpSecret()).length, 20);
});

test("messages refuse header injection and stay ASCII-safe", () => {
    assert.equal(mime.isEmail("subhasish5702@gmail.com"), true);
    assert.equal(mime.isEmail("a@b.com\r\nBcc: x@y.com"), false);
    const msg = mime.buildMime({ from: "a@b.com", to: "c@d.com", subject: "Hi\r\nBcc: evil@x.com · ₹", text: "line\n.dot", html: "<b>x</b>" });
    assert.doesNotMatch(msg, /\r\nBcc:/);
    assert.match(msg, /Subject: =\?UTF-8\?B\?/);
    assert.match(msg, /^[\x00-\x7f]*$/);
});

test("access code email keeps the code out of the subject and preview", () => {
    const w = ac.windowAt(T0);
    const mail = templates.accessCodeEmail({ window: w, nowMs: T0 + 7 * 60_000 });
    assert.doesNotMatch(mail.subject + mail.preheader, new RegExp(ac.codeFor(w).replace(/-/g, "")));
    assert.match(mail.text, new RegExp(`Access code: ${ac.codeFor(w).replace(/-/g, "")}`));
    assert.match(mail.subject, /valid until 15:10 IST/);
    assert.doesNotMatch(mail.html, /<script|href=/i);
    assert.equal(mailer.maskEmail("subhasish5702@gmail.com"), "su••••••••••2@gmail.com");
});

test("alerts escape untrusted request details", () => {
    const mail = templates.signInAlertEmail({ ip: "1.2.3.4", city: "Pune", country: "IN", agent: "<img src=x onerror=alert(1)>" });
    assert.doesNotMatch(mail.html, /<img src=x/);
    assert.match(mail.html, /&lt;img/);
});

test("mail needs an app password and the implicit-TLS port", () => {
    delete process.env.SMTP_APP_PASSWORD;
    assert.equal(mailer.mailReady(), false);
    process.env.SMTP_APP_PASSWORD = "abcd efgh ijkl mnop";
    assert.equal(mailer.mailReady(), true);
    assert.equal(mailer.mailConfig().smtp.pass, "abcdefghijklmnop");
    process.env.SMTP_PORT = "587";
    assert.equal(mailer.mailReady(), false);
    process.env.RESEND_API_KEY = "re_test_key";
    assert.equal(mailer.mailReady(), true);
    delete process.env.RESEND_API_KEY;
    delete process.env.SMTP_PORT;
});

test("code requests are limited per client and globally", () => {
    const now = Date.now();
    for (let i = 0; i < 3; i += 1) {
        assert.equal(throttle.codeRequestWait("ip-a", now), 0);
        throttle.recordCodeRequest("ip-a", now);
    }
    assert.ok(throttle.codeRequestWait("ip-a", now) > 0);
    assert.equal(throttle.codeRequestWait("ip-a", now + 16 * 60_000), 0);
    for (let i = 0; i < 5; i += 1)
        throttle.recordCodeRequest(`ip-${i}`, now);
    assert.ok(throttle.codeRequestWait("ip-new", now) > 0);
});

test("lockout is reported once when it starts", () => {
    let flagged = 0;
    for (let i = 0; i < 7; i += 1)
        flagged += throttle.recordFailure("bad-actor").justLocked ? 1 : 0;
    assert.equal(flagged, 1);
    assert.ok(throttle.lockedFor("bad-actor") > 0);
    assert.equal(throttle.shouldSendAlert(1e15), true);
    assert.equal(throttle.shouldSendAlert(1e15 + 1000), false);
});

test("sends through a real TLS SMTP conversation with AUTH PLAIN and dot-stuffing", async () => {
    const dir = mkdtempSync(join(tmpdir(), "tb-smtp-"));
    execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", join(dir, "k.pem"), "-out", join(dir, "c.pem"),
        "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], { stdio: "ignore" });
    const cert = readFileSync(join(dir, "c.pem"));
    const log = [];
    let data = "";
    const server = tls.createServer({ key: readFileSync(join(dir, "k.pem")), cert }, (sock) => {
        let inData = false;
        let buf = "";
        sock.write("220 fake ESMTP\r\n");
        sock.on("data", (chunk) => {
            buf += chunk.toString("utf8");
            if (inData) {
                const end = buf.indexOf("\r\n.\r\n");
                if (end < 0)
                    return;
                data = buf.slice(0, end);
                buf = buf.slice(end + 5);
                inData = false;
                sock.write("250 2.0.0 queued\r\n");
            }
            let i;
            while (!inData && (i = buf.indexOf("\r\n")) >= 0) {
                const line = buf.slice(0, i);
                buf = buf.slice(i + 2);
                log.push(line);
                if (line.startsWith("EHLO")) sock.write("250-fake\r\n250-AUTH PLAIN LOGIN\r\n250 SIZE 1000\r\n");
                else if (line.startsWith("AUTH PLAIN")) sock.write(Buffer.from(line.slice(11), "base64").toString() === "\0me@gmail.com\0apppass" ? "235 ok\r\n" : "535 bad\r\n");
                else if (line.startsWith("MAIL FROM") || line.startsWith("RCPT TO")) sock.write("250 ok\r\n");
                else if (line === "DATA") { inData = true; sock.write("354 go\r\n"); }
                else if (line === "QUIT") { sock.write("221 bye\r\n"); sock.end(); }
            }
        });
    });
    await new Promise((r) => server.listen(0, "127.0.0.1", r));
    const port = server.address().port;
    const conf = { host: "localhost", port, user: "me@gmail.com", pass: "apppass", tlsOptions: { ca: cert, host: "127.0.0.1" } };
    const message = { from: "me@gmail.com", to: "me@gmail.com", subject: "S", text: "hello\r\n.secret line", html: "<p>x</p>",
        inline: [{ cid: "hero-code", filename: "a.gif", type: "image/gif", base64: Buffer.from("GIF89a").toString("base64") }] };
    const transport = smtp.createSmtpTransport(conf);
    assert.equal(transport.ready, false);
    const ok = await smtp.createSmtpTransport(conf, (args) => smtp.sendRaw({ ...args, port })).send(message);
    assert.match(ok.response, /queued/);
    assert.ok(log.includes("MAIL FROM:<me@gmail.com>") && log.includes("RCPT TO:<me@gmail.com>"));
    assert.match(data, /multipart\/related/);
    assert.match(data, /Content-ID: <hero-code>/);
    const raw = mime.buildMime(message);
    await assert.rejects(smtp.sendRaw({ ...conf, pass: "wrong", from: message.from, to: message.to, raw }), (err) => err.code === 535 && err.transient === false);
    await assert.rejects(smtp.sendRaw({ ...conf, tlsOptions: { host: "127.0.0.1" }, from: message.from, to: message.to, raw }), (err) => err.transient === false);
    server.close();
});
