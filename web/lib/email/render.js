import "server-only";

export const C = {
    page: "#ece5d4", card: "#fbf8f0", ink: "#1d1a14", body: "#3b352a", muted: "#6b6252", rule: "#ddd3bd",
    track: "#e9e1cd", gold: "#b87d1c", goldBright: "#e0a33a", up: "#3f7d57", down: "#b4472f", hero: "#15130e"
};
const SERIF = "Georgia,'Times New Roman',serif";
const SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif";
const MONO = "'SFMono-Regular',Menlo,Consolas,'Liberation Mono','Courier New',monospace";

export function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]));
}

const MOTION = `@keyframes tb-rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
@keyframes tb-fill{from{width:0}}
@keyframes tb-fade{from{opacity:0}to{opacity:1}}
@keyframes tb-pulse{0%{box-shadow:0 0 0 0 rgba(224,163,58,.55)}100%{box-shadow:0 0 0 9px rgba(224,163,58,0)}}
.tb-ch{display:inline-block;animation:tb-rise .6s cubic-bezier(.2,.8,.2,1) both}
.tb-fill{animation:tb-fill 1.6s cubic-bezier(.2,.8,.2,1) .5s both}
.tb-in{animation:tb-fade .9s ease .15s both}
.tb-in2{animation:tb-fade .9s ease .6s both}
.tb-dot{animation:tb-pulse 1.8s ease-out infinite}
@media (prefers-reduced-motion:reduce){.tb-ch,.tb-fill,.tb-in,.tb-in2,.tb-dot{animation:none!important}}`;

const THEME = `:root{color-scheme:light dark;supported-color-schemes:light dark}
body{margin:0!important;padding:0!important;-webkit-text-size-adjust:100%}
@media (max-width:620px){.tb-card{width:100%!important}.tb-pad{padding-left:22px!important;padding-right:22px!important}.tb-big{font-size:24px!important;letter-spacing:2px!important}.tb-hero img{width:100%!important;height:auto!important}}
@media (prefers-color-scheme:dark){
.tb-page{background:#0f0d0a!important}.tb-card{background:#1b1813!important;border-color:#3a342a!important}
.tb-ink{color:#ece3cc!important}.tb-body{color:#d6ccb6!important}.tb-muted{color:#a39882!important}
.tb-rule{border-color:#3a342a!important}.tb-cell{background:#221f18!important;border-color:#4a4234!important;color:#f3ead3!important}
.tb-track{background:#2c2820!important}.tb-gold{color:#e0a33a!important}.tb-panel{background:#221f18!important;border-color:#3a342a!important}}
[data-ogsc] .tb-ink{color:#ece3cc!important}[data-ogsc] .tb-body{color:#d6ccb6!important}[data-ogsc] .tb-muted{color:#a39882!important}`;

export function documentShell({ title, preheader, hero, heroAlt, eyebrow, body }) {
    const pre = `${esc(preheader)}${"&#847;&zwnj;&nbsp;".repeat(40)}`;
    return `<!doctype html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="x-apple-disable-message-reformatting">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">
<title>${esc(title)}</title>
<style>${THEME}</style>
<style>${MOTION}</style>
</head>
<body class="tb-page" style="margin:0;padding:0;background:${C.page}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all">${pre}</div>
<table role="presentation" class="tb-page" width="100%" cellpadding="0" cellspacing="0" style="background:${C.page}"><tr><td align="center" style="padding:28px 12px">
<table role="presentation" class="tb-card" width="560" cellpadding="0" cellspacing="0" style="width:560px;max-width:560px;background:${C.card};border:1px solid ${C.rule};border-collapse:separate">
${hero ? `<tr><td class="tb-hero" style="padding:0;background:${C.hero};line-height:0;font-size:0"><img src="cid:${esc(hero)}" width="560" height="160" alt="${esc(heroAlt)}" style="display:block;width:560px;height:160px;border:0;outline:none;color:#ece3cc;font:14px ${SANS};background:${C.hero}"></td></tr>` : ""}
<tr><td class="tb-pad tb-in" style="padding:24px 36px 0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td class="tb-ink" style="font:700 19px ${SERIF};color:${C.ink};letter-spacing:-.2px">tiberius</td>
<td class="tb-muted" align="right" style="font:500 12px ${SANS};color:${C.muted}">${esc(eyebrow)}</td>
</tr></table></td></tr>
${body}
</table>
</td></tr></table></body></html>`;
}

export function heading(text, sub) {
    return `<tr><td class="tb-pad tb-in" style="padding:18px 36px 4px">
<h1 class="tb-ink" style="margin:0;font:600 27px/1.2 ${SERIF};color:${C.ink};letter-spacing:-.4px">${esc(text)}</h1>
${sub ? `<p class="tb-body" style="margin:10px 0 0;font:15px/1.55 ${SANS};color:${C.body}">${esc(sub)}</p>` : ""}</td></tr>`;
}

export function codeBlock(code) {
    const groups = code.split("-");
    let index = 0;
    const cells = groups.map((g, gi) => {
        const chars = [...g].map((ch) => `<span class="tb-ch" style="animation-delay:${200 + (index++) * 55}ms">${esc(ch)}</span>`).join("");
        const gap = gi < groups.length - 1 ? `<td class="tb-muted" style="padding:0 6px;font:600 22px ${MONO};color:${C.muted}" aria-hidden="true">-</td>` : "";
        return `<td class="tb-cell tb-big" style="padding:14px 14px;border:1px solid ${C.rule};background:#ffffff;font:700 30px ${MONO};letter-spacing:4px;color:${C.ink};white-space:nowrap">${chars}</td>${gap}`;
    }).join("");
    return `<tr><td class="tb-pad" style="padding:22px 36px 6px">
<table role="presentation" cellpadding="0" cellspacing="0" aria-label="Access code ${esc(code)}"><tr>${cells}</tr></table>
<p class="tb-muted" style="margin:10px 0 0;font:12px ${SANS};color:${C.muted}">Type it with or without the dashes. Letters are not case sensitive.</p></td></tr>`;
}

export function meter({ fromLabel, untilLabel, percent, caption }) {
    const pct = Math.max(2, Math.min(100, Math.round(percent)));
    return `<tr><td class="tb-pad tb-in2" style="padding:18px 36px 4px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">
<tr><td class="tb-muted" style="font:12px ${SANS};color:${C.muted};padding-bottom:6px">${esc(fromLabel)}</td><td class="tb-muted" align="right" style="font:12px ${SANS};color:${C.muted};padding-bottom:6px">${esc(untilLabel)}</td></tr>
<tr><td colspan="2" class="tb-track" style="background:${C.track};height:6px;line-height:6px;font-size:0;padding:0">
<div class="tb-fill" style="width:${pct}%;height:6px;background:${C.goldBright};line-height:6px;font-size:0">&nbsp;</div></td></tr>
<tr><td colspan="2" style="padding-top:8px;font:14px ${SANS}"><span class="tb-dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${C.goldBright};vertical-align:middle;margin-right:8px"></span><span class="tb-body" style="color:${C.body};vertical-align:middle">${esc(caption)}</span></td></tr>
</table></td></tr>`;
}

export function details(rows, title) {
    const items = rows.filter(([, v]) => v).map(([k, v], i) => `<tr>
<td class="tb-muted tb-rule" style="padding:10px 0;width:120px;vertical-align:top;font:13px ${SANS};color:${C.muted};${i ? `border-top:1px solid ${C.rule};` : ""}">${esc(k)}</td>
<td class="tb-ink tb-rule" style="padding:10px 0;font:14px/1.45 ${SANS};color:${C.ink};${i ? `border-top:1px solid ${C.rule};` : ""}">${esc(v)}</td></tr>`).join("");
    return `<tr><td class="tb-pad tb-in2" style="padding:18px 36px 4px">
${title ? `<p class="tb-ink" style="margin:0 0 4px;font:600 14px ${SANS};color:${C.ink}">${esc(title)}</p>` : ""}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">${items}</table></td></tr>`;
}

export function panel(title, lines, tone = "gold") {
    const bar = tone === "down" ? C.down : tone === "up" ? C.up : C.goldBright;
    return `<tr><td class="tb-pad tb-in2" style="padding:18px 36px 4px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="width:3px;background:${bar};font-size:0">&nbsp;</td>
<td class="tb-panel" style="padding:12px 16px;background:#f4eee0;border:1px solid ${C.rule};border-left:0">
<p class="tb-ink" style="margin:0 0 6px;font:600 14px ${SANS};color:${C.ink}">${esc(title)}</p>
${lines.map((l) => `<p class="tb-body" style="margin:0 0 4px;font:13px/1.5 ${SANS};color:${C.body}">${esc(l)}</p>`).join("")}
</td></tr></table></td></tr>`;
}

export function footer(lines) {
    return `<tr><td class="tb-pad" style="padding:22px 36px 26px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td class="tb-rule" style="border-top:1px solid ${C.rule};padding-top:14px">
${lines.map((l, i) => `<p class="tb-muted" style="margin:0 0 ${i === lines.length - 1 ? 0 : 6}px;font:12px/1.5 ${SANS};color:${C.muted}">${esc(l)}</p>`).join("")}
</td></tr></table></td></tr>`;
}
