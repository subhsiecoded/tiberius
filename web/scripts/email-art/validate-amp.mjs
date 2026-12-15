import amphtmlValidator from "amphtml-validator";

process.env.TERMINAL_SESSION_SECRET ||= "preview-only-secret-value-0123456789abcdef";
const ac = await import("../../lib/access-code.js");
const t = await import("../../lib/email/templates.js");

const now = Date.now();
const requester = { ip: "203.0.113.9", city: "Bengaluru", country: "IN", agent: "Mozilla/5.0 (iPhone) Version/18.0 Mobile Safari/604.1" };
const samples = {
    "access code": t.accessCodeEmail({ window: ac.windowAt(now), nowMs: now }).amp,
    "requested code": t.accessCodeEmail({ window: ac.windowAt(now), nowMs: now, reason: "request", requester }).amp,
    "sign-in alert": t.signInAlertEmail({ ...requester, nowMs: now }).amp,
    "lockout alert": t.lockoutAlertEmail({ ...requester, failures: 5, nowMs: now }).amp
};
const validator = await amphtmlValidator.getInstance();
let failed = 0;
for (const [name, doc] of Object.entries(samples)) {
    const result = validator.validateString(doc, "AMP4EMAIL");
    console.log(`${result.status === "PASS" ? "PASS" : "FAIL"}  ${name}  (${Buffer.byteLength(doc)} bytes)`);
    for (const e of result.errors)
        console.log(`      line ${e.line}:${e.col} ${e.severity} ${e.message}`);
    if (result.status !== "PASS") failed += 1;
}
process.exit(failed ? 1 : 0);
