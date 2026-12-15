import "server-only";
import { codeFor, windowBounds } from "../access-code.js";
import { ART } from "./art.generated.js";
import { ampAccordion, ampDocument, ampHero, ampMeter, ampRows, ampTips, ampTop, ampVault } from "./amp.js";
import { codeBlock, details, documentShell, esc, footer, heading, meter, panel } from "./render.js";
import { describeAgent } from "./ua.js";

const IST = "Asia/Kolkata";
const NEVER = "tiberius never emails sign-in links and never asks for a code anywhere except its own sign-in page.";

export function istTime(ms, withSeconds = false) {
    return new Intl.DateTimeFormat("en-IN", { timeZone: IST, hour: "2-digit", minute: "2-digit", ...(withSeconds ? { second: "2-digit" } : {}), hour12: false }).format(new Date(ms));
}

export function istDay(ms) {
    return new Intl.DateTimeFormat("en-IN", { timeZone: IST, weekday: "short", day: "numeric", month: "short", year: "numeric" }).format(new Date(ms));
}

function inline(kind) {
    const art = ART[kind];
    return art ? [{ cid: `hero-${kind}`, filename: art.filename, type: art.type, base64: art.base64 }] : [];
}

function place(ctx) {
    const where = [ctx?.city, ctx?.country].filter(Boolean).join(", ");
    return where || "Unknown location";
}

export function accessCodeEmail({ window, reason = "rotation", requester = null, nowMs = Date.now(), site = "tiberius.vercel.app" }) {
    const code = codeFor(window);
    const { start, end, graceEnd } = windowBounds(window);
    const from = istTime(start);
    const until = istTime(graceEnd);
    const minutesLeft = Math.max(1, Math.round((graceEnd - nowMs) / 60_000));
    const percent = (100 * (graceEnd - nowMs)) / (graceEnd - start);
    const requested = reason === "request";
    const subject = `tiberius access code · valid until ${until} IST`;
    const preheader = `Valid ${from} to ${until} IST. The next code arrives at ${istTime(end)}.`;
    const blocks = [
        heading(requested ? "Here's the code you asked for" : "Your new access code", requested
            ? "Someone pressed “Email me a code now” on the sign-in page. Use this code to sign in."
            : "Your access code has rotated. Use this one to sign in for the next half hour."),
        codeBlock(code),
        meter({ fromLabel: `${from} IST`, untilLabel: `${until} IST`, percent, caption: `Valid now · about ${minutesLeft} min left · next code at ${istTime(end)} IST` })
    ];
    if (requested && requester)
        blocks.push(details([["Requested from", place(requester)], ["Device", describeAgent(requester.agent)], ["IP address", requester.ip || "Unknown"]], "Who asked for it"));
    blocks.push(panel(requested ? "Didn't ask for this?" : "Keep it to yourself", requested
        ? ["Ignore this email. Nobody can sign in without the code in it, and it stops working at " + `${until} IST.`, "Every sign-in sends you an alert, so you'll know if it's used."]
        : ["Each code is 60 random bits and works for one half-hour window plus 10 minutes.", "Every sign-in sends you an alert with the place and device."]));
    blocks.push(footer([NEVER, `${istDay(start)} · window ${window} · sent ${istTime(nowMs, true)} IST from ${site}`]));
    const html = documentShell({ title: subject, preheader, hero: `hero-code`, heroAlt: "A rising market chart drawing itself", eyebrow: requested ? "Requested code" : "Access code", body: blocks.join("\n") });
    const text = [
        requested ? "Here's the code you asked for." : "Your access code has rotated.",
        "",
        `Access code: ${code.replace(/-/g, "")}`,
        `Valid ${from} to ${until} IST (${istDay(start)}). Next code at ${istTime(end)} IST.`,
        ...(requested && requester ? ["", `Requested from ${place(requester)}, ${describeAgent(requester.agent)}, IP ${requester.ip || "unknown"}.`, "If that wasn't you, ignore this email - nobody can sign in without this code."] : []),
        "",
        "Every sign-in sends you an alert with the place and device.",
        NEVER
    ].join("\n");
    const amp = ampDocument({
        extensions: ["amp-bind", "amp-anim", "amp-accordion", "amp-carousel", "amp-timeago"],
        state: { open: false, big: false },
        body: [
            ampHero(site, "code", "A rising market chart drawing itself"),
            ampTop(requested ? "Requested code" : "Access code"),
            `<div class="pad"><h1>${requested ? "Here's the code you asked for" : "Your new access code"}</h1>`,
            `<p class="lead">${requested ? "Someone pressed “Email me a code now” on the sign-in page." : "Your access code has rotated."} Tap below to reveal it.</p>`,
            ampVault(code),
            ampMeter({ fromLabel: `${from} IST`, untilLabel: `${until} IST`, percent, untilIso: new Date(graceEnd).toISOString(), nextIso: new Date(end).toISOString() }),
            ampTips([
                ["A new code every 30 minutes", "The old one keeps working for 10 minutes after the next arrives."],
                ["Every sign-in is reported", "You get an alert with the place, IP address and device."],
                ["No links, ever", "tiberius never emails sign-in links. Type the code on the sign-in page yourself."]
            ]),
            ampAccordion([
                ...(requested && requester ? [["Who asked for this code", ampRows([["From", place(requester)], ["Device", describeAgent(requester.agent)], ["IP address", requester.ip || "Unknown"]]), true]] : []),
                ["How the code is made", `<p>Each code is 60 random bits derived for one half-hour window (window ${window}). Guessing it isn't realistic, and repeated wrong guesses lock the sender out.</p>`, false],
                ["If you didn't expect this", `<p>Ignore it - nobody can sign in without this email. To change every future code at once, raise TERMINAL_SESSION_VERSION in Vercel and redeploy.</p>`, false]
            ]),
            `<div class="foot">${esc(NEVER)}<br>${esc(istDay(start))} · sent ${esc(istTime(nowMs, true))} IST from ${esc(site)}</div></div>`
        ].join("\n")
    });
    return { subject, preheader, text, html, amp, inline: inline("code"), kind: requested ? "access_code_request" : "access_code_rotation" };
}

export function signInAlertEmail({ ip, city, country, agent, nowMs = Date.now(), sessionHours = 12, site = "tiberius.vercel.app" }) {
    const when = `${istDay(nowMs)}, ${istTime(nowMs, true)} IST`;
    const device = describeAgent(agent);
    const where = place({ city, country });
    const expires = `${istTime(nowMs + sessionHours * 3600_000)} IST${sessionHours >= 12 ? ` (${istDay(nowMs + sessionHours * 3600_000)})` : ""}`;
    const subject = `New sign-in to tiberius · ${where} · ${istTime(nowMs)} IST`;
    const preheader = `${device} in ${where} just signed in. If this wasn't you, sign everyone out now.`;
    const blocks = [
        heading("New sign-in", `${device} signed in to your tiberius dashboard.`),
        details([["When", when], ["Where", where], ["IP address", ip || "Unknown"], ["Device", device], ["Session ends", expires]]),
        panel("If this wasn't you", [
            "1. In Vercel, open Settings, then Environment Variables.",
            "2. Raise TERMINAL_SESSION_VERSION by 1 and redeploy.",
            "That signs out every device and changes every future access code at once."
        ], "down"),
        footer([NEVER, `Alert sent ${istTime(nowMs, true)} IST from ${site} · full device string: ${String(agent || "unknown").slice(0, 160)}`])
    ];
    const html = documentShell({ title: subject, preheader, hero: "hero-alert", heroAlt: "A location pin with a signal travelling from a laptop", eyebrow: "Security alert", body: blocks.join("\n") });
    const text = [`New sign-in to tiberius.`, "", `When: ${when}`, `Where: ${where} (IP ${ip || "unknown"})`, `Device: ${device}`, `Session ends: ${expires}`, "",
        "If this wasn't you: in Vercel, raise TERMINAL_SESSION_VERSION by 1 and redeploy. That signs out every device and changes every future access code.", "", NEVER].join("\n");
    const amp = ampDocument({
        extensions: ["amp-anim", "amp-accordion", "amp-timeago"],
        state: null,
        body: [
            ampHero(site, "alert", "A location pin with a signal travelling from a laptop"),
            ampTop("Security alert"),
            `<div class="pad"><h1>New sign-in</h1>`,
            `<p class="lead">${esc(device)} signed in <amp-timeago layout="fixed-height" height="22" width="auto" datetime="${new Date(nowMs).toISOString()}" locale="en">just now</amp-timeago>.</p>`,
            `<div style="margin-top:18px">${ampRows([["When", when], ["Where", where], ["IP address", ip || "Unknown"], ["Device", device], ["Session ends", expires]])}</div>`,
            ampAccordion([
                ["This wasn't me", "<p>1. In Vercel, open Settings, then Environment Variables.<br>2. Raise TERMINAL_SESSION_VERSION by 1 and redeploy.<br>That signs out every device and changes every future access code at once.</p>", true],
                ["Full device string", `<p>${esc(String(agent || "unknown").slice(0, 300))}</p>`, false]
            ]),
            `<div class="foot">${esc(NEVER)}</div></div>`
        ].join("\n")
    });
    return { subject, preheader, text, html, amp, inline: inline("alert"), kind: "sign_in_alert" };
}

export function lockoutAlertEmail({ ip, city, country, agent, failures, nowMs = Date.now(), site = "tiberius.vercel.app" }) {
    const where = place({ city, country });
    const subject = `tiberius blocked ${failures} wrong access codes`;
    const preheader = `Wrong codes from ${where} were blocked. Your current code is still safe.`;
    const blocks = [
        heading("Wrong codes blocked", `${failures} wrong access codes came in, so tiberius locked that sender out for a growing period.`),
        details([["When", `${istDay(nowMs)}, ${istTime(nowMs, true)} IST`], ["Where", where], ["IP address", ip || "Unknown"], ["Device", describeAgent(agent)]]),
        panel("You don't need to do anything", [
            "Each code is 60 random bits and changes every 30 minutes, so guessing it isn't realistic.",
            "If these alerts keep coming, raise TERMINAL_SESSION_VERSION in Vercel to change every code at once."
        ], "down"),
        footer([NEVER, `Alert sent ${istTime(nowMs, true)} IST from ${site}`])
    ];
    const html = documentShell({ title: subject, preheader, hero: "hero-lockout", heroAlt: "A padlock snapping shut", eyebrow: "Security alert", body: blocks.join("\n") });
    const text = [`tiberius blocked ${failures} wrong access codes from ${where} (IP ${ip || "unknown"}).`, "The sender is locked out for a growing period. Your current code is still safe - each code is 60 random bits and changes every 30 minutes.", "", NEVER].join("\n");
    const amp = ampDocument({
        extensions: ["amp-anim", "amp-accordion"],
        state: null,
        body: [
            ampHero(site, "lockout", "A padlock snapping shut"),
            ampTop("Security alert"),
            `<div class="pad"><h1>Wrong codes blocked</h1>`,
            `<p class="lead">${esc(String(failures))} wrong access codes came in, so tiberius locked that sender out for a growing period.</p>`,
            `<div style="margin-top:18px">${ampRows([["When", `${istDay(nowMs)}, ${istTime(nowMs, true)} IST`], ["Where", where], ["IP address", ip || "Unknown"], ["Device", describeAgent(agent)]])}</div>`,
            `<div class="warn">Each code is 60 random bits and changes every 30 minutes, so guessing it isn't realistic. You don't need to do anything.</div>`,
            ampAccordion([["If these keep coming", "<p>Raise TERMINAL_SESSION_VERSION in Vercel and redeploy to change every code at once.</p>", false]]),
            `<div class="foot">${esc(NEVER)}</div></div>`
        ].join("\n")
    });
    return { subject, preheader, text, html, amp, inline: inline("lockout"), kind: "lockout_alert" };
}
