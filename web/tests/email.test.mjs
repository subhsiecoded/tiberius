import assert from "node:assert/strict";
import { test } from "node:test";

process.env.TERMINAL_SESSION_SECRET = "s".repeat(20) + "unit-test-secret-value-1234";
const ac = await import("../lib/access-code.js");
const mime = await import("../lib/email/mime.js");
const delivery = await import("../lib/email/delivery.js");
const resend = await import("../lib/email/transports/resend.js");
const { TransportError } = await import("../lib/email/transports/smtp.js");
const templates = await import("../lib/email/templates.js");
const ua = await import("../lib/email/ua.js");
const { ART } = await import("../lib/email/art.generated.js");

const T0 = Date.UTC(2026, 11, 15, 9, 7, 0);
const MESSAGE = { from: "a@b.com", to: "c@d.com", subject: "S", text: "t", html: "<p>h</p>", headers: { "X-Tiberius-Kind": "test" } };
const quiet = { wait: async () => {} };

function transport(name, plan) {
    const calls = [];
    return { name, ready: true, calls, async send(message, opts) {
        calls.push(opts);
        const step = plan.shift();
        if (step instanceof Error) throw step;
        return { id: `${name}-id` };
    } };
}

test("the art is real animated GIFs sized for the card", () => {
    for (const kind of ["code", "alert", "lockout"]) {
        const buf = Buffer.from(ART[kind].base64, "base64");
        assert.equal(buf.subarray(0, 6).toString(), "GIF89a");
        assert.equal(buf.readUInt16LE(6), 1120);
        assert.equal(buf.readUInt16LE(8), 320);
        assert.ok(buf.includes(Buffer.from("NETSCAPE2.0")));
        assert.ok(buf.length < 260_000);
    }
});

test("inline images go in a multipart/related body and bad parts are refused", () => {
    const raw = mime.buildMime({ ...MESSAGE, inline: [{ cid: "hero-code", filename: "x.gif", type: "image/gif", base64: "R0lG" }] });
    assert.match(raw, /multipart\/related; type="multipart\/alternative"/);
    assert.match(raw, /Content-ID: <hero-code>/);
    assert.match(raw, /X-Tiberius-Kind: test/);
    assert.throws(() => mime.buildMime({ ...MESSAGE, inline: [{ cid: "a b", filename: "x.gif", type: "image/gif", base64: "" }] }));
    assert.throws(() => mime.buildMime({ ...MESSAGE, inline: [{ cid: "ok", filename: "x.svg", type: "image/svg+xml", base64: "" }] }));
    assert.doesNotMatch(mime.buildMime({ ...MESSAGE, headers: { "Bcc": "x@y.com" } }), /Bcc/);
});

test("delivery retries transient failures then succeeds", async () => {
    delivery.resetBreakers();
    const smtp = transport("smtp", [new TransportError("busy", { transient: true }), { ok: 1 }]);
    const result = await delivery.deliver(MESSAGE, [smtp], { ...quiet, idempotencyKey: "k1" });
    assert.deepEqual(result, { transport: "smtp", attempts: 2, id: "smtp-id" });
    assert.equal(smtp.calls[0].idempotencyKey, "k1");
});

test("a permanent failure fails over to the next transport at once", async () => {
    delivery.resetBreakers();
    const smtp = transport("smtp", [new TransportError("bad login", { code: 535 })]);
    const backup = transport("resend", [{ ok: 1 }]);
    const result = await delivery.deliver(MESSAGE, [smtp, backup], quiet);
    assert.equal(result.transport, "resend");
    assert.equal(smtp.calls.length, 1);
});

test("the circuit breaker skips a failing transport for a while", async () => {
    delivery.resetBreakers();
    for (let i = 0; i < 3; i += 1)
        await delivery.deliver(MESSAGE, [transport("smtp", [new TransportError("down", { code: 554 })]), transport("resend", [{}])], quiet);
    assert.equal(delivery.breakerState("smtp").open, true);
    const smtp = transport("smtp", [{}]);
    const result = await delivery.deliver(MESSAGE, [smtp, transport("resend", [{}])], quiet);
    assert.equal(result.transport, "resend");
    assert.equal(smtp.calls.length, 0);
});

test("delivery reports every transport failing and needs at least one", async () => {
    delivery.resetBreakers();
    await assert.rejects(delivery.deliver(MESSAGE, [transport("smtp", [new TransportError("x"), new TransportError("x")])], quiet), /Email delivery failed/);
    await assert.rejects(delivery.deliver(MESSAGE, [{ name: "smtp", ready: false }], quiet), /No email transport/);
    assert.ok(delivery.backoff(0, () => 0.5) >= 300 && delivery.backoff(10, () => 1) <= 5000);
});

test("Resend gets inline images, an idempotency key and transient status mapping", async () => {
    const seen = [];
    const fetcher = async (url, init) => {
        seen.push({ url, init });
        return seen.length === 1 ? new Response("{}", { status: 503 }) : new Response(JSON.stringify({ id: "re_1" }), { status: 200 });
    };
    const t = resend.createResendTransport({ apiKey: "re_x", from: { email: "onboarding@resend.dev", name: "tiberius" } }, fetcher);
    const message = { ...MESSAGE, inline: [{ cid: "hero-code", filename: "x.gif", type: "image/gif", base64: "R0lG" }] };
    await assert.rejects(t.send(message, { idempotencyKey: "tb-1" }), (err) => err.transient === true && err.code === 503);
    assert.deepEqual(await t.send(message, { idempotencyKey: "tb-1" }), { id: "re_1", response: "accepted" });
    const body = JSON.parse(seen[1].init.body);
    assert.equal(seen[1].init.headers["Idempotency-Key"], "tb-1");
    assert.equal(body.from, "tiberius <onboarding@resend.dev>");
    assert.deepEqual(body.attachments[0], { filename: "x.gif", content: "R0lG", content_type: "image/gif", content_id: "hero-code" });
});

test("the access code email has motion, dark mode, a live meter and the hero", () => {
    const w = ac.windowAt(T0);
    const mail = templates.accessCodeEmail({ window: w, nowMs: T0 });
    assert.match(mail.html, /src="cid:hero-code"/);
    assert.match(mail.html, /@keyframes tb-rise/);
    assert.match(mail.html, /prefers-color-scheme:dark/);
    assert.match(mail.html, /prefers-reduced-motion/);
    assert.match(mail.html, new RegExp(`user-select:all">${ac.codeFor(w).replace(/-/g, "")}</span>`));
    assert.match(mail.html, /width:83%/);
    assert.match(mail.text, /Next code at 15:00 IST/);
    assert.equal(mail.inline[0].cid, "hero-code");
    assert.doesNotMatch(mail.html + mail.text + mail.subject, /\u2014/);
});

test("a requested code says who asked for it", () => {
    const w = ac.windowAt(T0);
    const mail = templates.accessCodeEmail({ window: w, reason: "request", nowMs: T0, requester: { ip: "203.0.113.9", city: "Pune", country: "IN", agent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile Safari/604.1" } });
    assert.match(mail.html, /Who asked for it/);
    assert.match(mail.text, /Pune, IN, Safari 18 on iPhone, IP 203\.0\.113\.9/);
    assert.equal(mail.kind, "access_code_request");
});

test("sign-in and lockout alerts read clearly", () => {
    const alert = templates.signInAlertEmail({ ip: "1.2.3.4", city: "Bengaluru", country: "IN", agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36", nowMs: T0 });
    assert.match(alert.subject, /New sign-in to tiberius · Bengaluru, IN · 14:37 IST/);
    assert.match(alert.html, /Chrome 131 on Windows/);
    assert.match(alert.html, /cid:hero-alert/);
    const lock = templates.lockoutAlertEmail({ ip: "1.2.3.4", failures: 5, agent: "curl/8.4.0", nowMs: T0 });
    assert.match(lock.html, /Script or command-line tool/);
    assert.match(lock.html, /cid:hero-lockout/);
});

test("user agents become plain device names", () => {
    assert.equal(ua.describeAgent("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 Version/17.5 Safari/605.1.15"), "Safari 17 on macOS");
    assert.equal(ua.describeAgent("Mozilla/5.0 (Linux; Android 14) Chrome/130.0 Mobile Safari/537.36"), "Chrome 130 on Android");
    assert.equal(ua.describeAgent("Mozilla/5.0 (Windows NT 10.0) Chrome/131 Edg/131.0"), "Edge 131 on Windows");
    assert.equal(ua.describeAgent(""), "Unknown device");
    assert.equal(ua.describeAgent("tiberius-terminal/2.0.0 (Windows; Python 3.13)"), "tiberius terminal app 2.0.0 on Windows");
});

const ALLOWED_TAGS = new Set(["html", "head", "meta", "script", "style", "body", "div", "span", "p", "b", "br", "h1", "h4", "button", "section",
    "amp-state", "amp-anim", "amp-img", "amp-accordion", "amp-carousel", "amp-timeago"]);
const AMP_COMPONENTS = ["amp-bind", "amp-anim", "amp-accordion", "amp-carousel", "amp-timeago"];

function checkAmp(doc) {
    assert.match(doc, /^<!doctype html>\n<html ⚡4email data-css-strict>\n<head>\n<meta charset="utf-8">\n<script async src="https:\/\/cdn\.ampproject\.org\/v0\.js"><\/script>/);
    assert.match(doc, /<style amp4email-boilerplate>body\{visibility:hidden\}<\/style>/);
    const tags = new Set([...doc.matchAll(/<([a-z][a-z0-9-]*)/g)].map((m) => m[1]));
    for (const tag of tags) assert.ok(ALLOWED_TAGS.has(tag), `tag <${tag}> is not allowed in AMP email`);
    for (const name of AMP_COMPONENTS) {
        const used = name === "amp-bind" ? /\[(class|text)\]=|<amp-state/.test(doc) : doc.includes(`<${name}`);
        const loaded = doc.includes(`custom-element="${name}"`);
        assert.equal(loaded, used, `${name} script must be loaded exactly when it is used`);
    }
    const css = doc.match(/<style amp-custom>([\s\S]*?)<\/style>/)[1];
    assert.ok(Buffer.byteLength(css) < 75_000);
    assert.doesNotMatch(css, /!important|@keyframes|@font-face|prefers-color-scheme|i-amphtml/);
    for (const t of css.matchAll(/transition:([^;}]+)/g))
        for (const part of t[1].split(/,(?![^(]*\))/))
            assert.match(part.trim(), /^(opacity|transform|visibility)\b/, `transition on ${part.trim()} is not allowed`);
    assert.doesNotMatch(doc, /\[(src|href)\]=|<img |<a |javascript:|on="tap:AMP\.(navigateTo|print|goBack)/);
    for (const m of doc.matchAll(/<amp-(anim|img)([^>]*)>/g)) {
        assert.match(m[2], /width="\d+"/);
        assert.match(m[2], /height="\d+"/);
        assert.match(m[2], /src="https:\/\//);
    }
    const scripts = [...doc.matchAll(/<script([^>]*)>/g)].map((m) => m[1]);
    for (const attrs of scripts) assert.match(attrs, /src="https:\/\/cdn\.ampproject\.org\/v0(\/amp-[a-z-]+-0\.1)?\.js"|type="application\/json"/);
    assert.ok(Buffer.byteLength(doc) < 200_000);
}

test("every email has a valid-shaped interactive AMP version", () => {
    const w = ac.windowAt(T0);
    const req = { ip: "203.0.113.9", city: "Pune", country: "IN", agent: "Mozilla/5.0 (iPhone) Version/18.0 Mobile Safari/604.1" };
    const mails = [
        templates.accessCodeEmail({ window: w, nowMs: T0 }),
        templates.accessCodeEmail({ window: w, nowMs: T0, reason: "request", requester: req }),
        templates.signInAlertEmail({ ...req, nowMs: T0 }),
        templates.lockoutAlertEmail({ ...req, failures: 5, nowMs: T0 })
    ];
    for (const mail of mails) checkAmp(mail.amp);
    const code = mails[0].amp;
    assert.match(code, /on="tap:AMP\.setState\(\{ui: \{open: true/);
    assert.match(code, /src="https:\/\/tiberius\.vercel\.app\/email\/code\.gif"/);
    assert.match(code, /datetime="2026-12-15T09:40:00\.000Z"/);
    assert.match(code, new RegExp(`<span class="code">${ac.codeFor(w).replace(/-/g, "")}</span>`));
    assert.match(mails[1].amp, /Who asked for this code/);
});

test("the AMP part is sent only when Gmail can show it", async () => {
    const { ampEnabled } = await import("../lib/email/index.js");
    const same = { from: "subhasish5702@gmail.com", to: "subhasish5702@gmail.com" };
    const other = { from: "tiberius.codes@gmail.com", to: "subhasish5702@gmail.com" };
    assert.equal(ampEnabled(same, {}), false);
    assert.equal(ampEnabled(other, {}), true);
    assert.equal(ampEnabled(other, { ACCESS_CODE_AMP: "off" }), false);
    const raw = mime.buildMime({ ...MESSAGE, amp: "<!doctype html><html ⚡4email></html>" });
    const textAt = raw.indexOf("text/plain"), ampAt = raw.indexOf("text/x-amp-html"), htmlAt = raw.indexOf("text/html");
    assert.ok(textAt < ampAt && ampAt < htmlAt);
    assert.throws(() => mime.buildMime({ ...MESSAGE, amp: "x".repeat(200_001) }), /200 KB/);
});
