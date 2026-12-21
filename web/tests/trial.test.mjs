import test from "node:test";
import assert from "node:assert/strict";
import { AiQuota, TrialLimiter, checkSolution, deviceMark, deviceUsedTrial, leadingZeroBits, makeChallenge, powDigest } from "../lib/trial.js";

const KEY = Buffer.from("k".repeat(32));

function solve(nonce, bits) {
    for (let i = 0; ; i += 1)
        if (leadingZeroBits(powDigest(nonce, String(i))) >= bits)
            return String(i);
}

test("leading zero bits", () => {
    assert.equal(leadingZeroBits(Buffer.from([0, 0, 0x80])), 16);
    assert.equal(leadingZeroBits(Buffer.from([0, 0x0f])), 12);
    assert.equal(leadingZeroBits(Buffer.from([0xff])), 0);
});

test("a solved challenge works once and only before it expires", () => {
    const c = makeChallenge(KEY, 1000, 10);
    const answer = solve(c.nonce, 10);
    assert.deepEqual(checkSolution(KEY, c.token, answer, 2000), { ok: true, nonce: c.nonce });
    assert.equal(checkSolution(KEY, c.token, answer, 2000).reason, "reused");
    const late = makeChallenge(KEY, 1000, 10);
    assert.equal(checkSolution(KEY, late.token, solve(late.nonce, 10), 1000 + 3 * 60_000).reason, "expired");
});

test("wrong answers, forged tokens and junk are refused", () => {
    const c = makeChallenge(KEY, Date.now(), 20);
    let wrong = 0;
    while (leadingZeroBits(powDigest(c.nonce, String(wrong))) >= 20)
        wrong += 1;
    assert.equal(checkSolution(KEY, c.token, String(wrong)).reason, "wrong");
    const [raw] = c.token.split(".");
    const body = JSON.parse(Buffer.from(raw, "base64url").toString());
    body.b = 1;
    const forged = `${Buffer.from(JSON.stringify(body)).toString("base64url")}.${c.token.split(".")[1]}`;
    assert.equal(checkSolution(KEY, forged, "0").reason, "invalid");
    assert.equal(checkSolution(Buffer.from("other-key-other-key-other-key-xx"), c.token, "0").reason, "invalid");
    for (const junk of [undefined, "", "a.b.c", "x".repeat(700)])
        assert.equal(checkSolution(KEY, junk, "0").ok, false);
    const ok = makeChallenge(KEY, Date.now(), 4);
    assert.equal(checkSolution(KEY, ok.token, "12a").reason, "invalid");
    assert.equal(checkSolution(KEY, ok.token, "9".repeat(13)).reason, "invalid");
});

test("device mark lasts a day and cannot be forged", () => {
    const mark = deviceMark(KEY, 0);
    assert.equal(deviceUsedTrial(KEY, mark, 1000), true);
    assert.equal(deviceUsedTrial(KEY, mark, 25 * 3600_000), false);
    assert.equal(deviceUsedTrial(KEY, mark.slice(0, -2) + "xx", 1000), false);
    assert.equal(deviceUsedTrial(KEY, undefined), false);
    const challenge = makeChallenge(KEY, 0, 4).token;
    assert.equal(deviceUsedTrial(KEY, challenge, 1000), false);
});

test("limiter caps trials per address per day and per hour overall", () => {
    const rl = new TrialLimiter(2, 3);
    assert.ok(rl.check("a", 0).ok);
    rl.record("a", 0);
    rl.record("a", 10);
    assert.equal(rl.check("a", 20).reason, "address");
    rl.record("b", 30);
    assert.equal(rl.check("c", 40).reason, "busy");
    assert.ok(rl.check("c", 3600_000 + 40).ok);
    assert.equal(rl.check("a", 3600_000 + 40).reason, "address");
    assert.ok(rl.check("a", 24 * 3600_000 + 20).ok);
});

test("AI quota stops at the limit per trial", () => {
    const q = new AiQuota(2);
    assert.deepEqual(q.take("t1", Date.now() + 1000), { ok: true, left: 1 });
    assert.deepEqual(q.take("t1", Date.now() + 1000), { ok: true, left: 0 });
    assert.deepEqual(q.take("t1", Date.now() + 1000), { ok: false, left: 0 });
    assert.equal(q.take("t2", Date.now() + 1000).ok, true);
});
