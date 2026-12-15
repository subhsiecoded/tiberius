import assert from "node:assert/strict";
import { test } from "node:test";

process.env.TERMINAL_SESSION_SECRET = "s".repeat(20) + "unit-test-secret-value-1234";
process.env.TERMINAL_SESSION_VERSION = "1";
const auth = await import("../lib/auth.js");

const CHROME = "Mozilla/5.0 (Windows NT 10.0) Chrome/131";

test("sessions are bound to the browser that signed in", () => {
    const value = auth.createSessionCookieValue(CHROME);
    assert.equal(auth.verifySessionValue(value, CHROME), true);
    assert.equal(auth.verifySessionValue(value, "curl/8.0"), false);
    assert.equal(auth.verifySessionValue(value, ""), false);
});

test("tampered or version-bumped sessions are refused", () => {
    const value = auth.createSessionCookieValue(CHROME);
    const [payload, sig] = value.split(".");
    const claims = JSON.parse(Buffer.from(payload, "base64url").toString());
    claims.exp += 86400;
    const forged = `${Buffer.from(JSON.stringify(claims)).toString("base64url")}.${sig}`;
    assert.equal(auth.verifySessionValue(forged, CHROME), false);
    process.env.TERMINAL_SESSION_VERSION = "2";
    assert.equal(auth.verifySessionValue(value, CHROME), false);
    process.env.TERMINAL_SESSION_VERSION = "1";
    assert.equal(auth.verifySessionValue(value, CHROME), true);
});

test("request context reads Vercel's location headers safely", () => {
    const request = new Request("https://x.test", { headers: { "x-real-ip": "203.0.113.9", "x-vercel-ip-city": "Bengaluru", "x-vercel-ip-country": "IN", "user-agent": CHROME } });
    assert.deepEqual(auth.requestContext(request), { ip: "203.0.113.9", city: "Bengaluru", country: "IN", agent: CHROME });
});
