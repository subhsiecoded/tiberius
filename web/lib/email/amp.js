import "server-only";
import { esc } from "./render.js";

const EXTENSIONS = {
    "amp-bind": "amp-bind-0.1",
    "amp-anim": "amp-anim-0.1",
    "amp-accordion": "amp-accordion-0.1",
    "amp-carousel": "amp-carousel-0.1",
    "amp-timeago": "amp-timeago-0.1"
};

const CSS = `body{margin:0;background:#ece5d4;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;color:#1d1a14}
.wrap{padding:24px 12px}
.card{max-width:560px;margin:0 auto;background:#fbf8f0;border:1px solid #ddd3bd}
.hero{background:#15130e}
.pad{padding:0 32px}
.top{display:flex;justify-content:space-between;align-items:baseline;padding-top:22px}
.brand{font-family:Georgia,'Times New Roman',serif;font-weight:700;font-size:19px}
.eyebrow{font-size:12px;color:#6b6252}
h1{margin:16px 0 0;font-family:Georgia,'Times New Roman',serif;font-weight:600;font-size:27px;line-height:1.2;letter-spacing:-.4px}
.lead{margin:10px 0 0;font-size:15px;line-height:1.55;color:#3b352a}
.vault{position:relative;margin-top:22px;border:1px solid #ddd3bd;background:#ffffff;padding:18px 16px 16px;overflow:hidden}
.groups{display:flex;align-items:center;justify-content:center;transform:scale(1);transform-origin:50% 50%;transition:transform .5s cubic-bezier(.2,.8,.2,1)}
.vault.big .groups{transform:scale(1.18)}
.group{display:flex;padding:8px 10px;border:1px solid #ddd3bd;background:#fbf8f0;transition:transform .35s cubic-bezier(.2,.8,.2,1)}
.group:hover{transform:translateY(-3px)}
.dash{padding:0 8px;color:#6b6252;font-family:Menlo,Consolas,monospace;font-size:22px}
.ch{display:inline-block;width:22px;text-align:center;font-family:Menlo,Consolas,'Courier New',monospace;font-weight:700;font-size:30px;color:#1d1a14;opacity:0;transform:translateY(16px) scale(.85);transition:opacity .4s ease,transform .6s cubic-bezier(.2,.8,.2,1)}
.vault.open .ch{opacity:1;transform:translateY(0) scale(1)}
.cover{position:absolute;left:0;right:0;top:0;bottom:0;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#fbf8f0;opacity:1;visibility:visible;transition:opacity .35s ease,visibility .35s ease}
.vault.open .cover{opacity:0;visibility:hidden}
.dots{font-family:Menlo,Consolas,monospace;font-size:26px;letter-spacing:4px;color:#b9ad93}
.reveal{margin-top:10px;padding:10px 18px;border:0;background:#1d1a14;color:#fbf8f0;font-size:14px;font-weight:600;cursor:pointer;transition:transform .2s ease,opacity .2s ease}
.reveal:hover{transform:translateY(-2px)}
.tools{display:flex;justify-content:space-between;align-items:center;margin-top:12px;font-size:12px;color:#6b6252}
.chip{padding:6px 10px;border:1px solid #ddd3bd;background:#fbf8f0;color:#3b352a;font-size:12px;cursor:pointer;transition:transform .2s ease}
.chip:hover{transform:translateY(-1px)}
.meter{margin-top:20px}
.ends{display:flex;justify-content:space-between;font-size:12px;color:#6b6252;margin-bottom:6px}
.track{height:6px;background:#e9e1cd;overflow:hidden}
.fill{height:6px;background:#e0a33a;transform-origin:0 50%}
.live{margin-top:9px;font-size:14px;line-height:22px;color:#3b352a}
.pulse{display:inline-block;width:8px;height:8px;border-radius:50%;background:#e0a33a;margin-right:8px;vertical-align:middle}
.live amp-timeago{display:inline-block;vertical-align:top;margin:0 4px;font-weight:600;color:#1d1a14}
.slides{margin-top:22px;border:1px solid #ddd3bd;background:#f4eee0}
.slide{padding:14px 18px}
.slide b{display:block;font-size:14px;margin-bottom:4px}
.slide span{font-size:13px;line-height:1.5;color:#3b352a}
amp-accordion{margin-top:18px}
amp-accordion section{border-top:1px solid #ddd3bd}
amp-accordion h4{margin:0;padding:12px 0;background:#fbf8f0;border:0;font-size:14px;font-weight:600;color:#1d1a14;outline:none}
amp-accordion h4:hover{color:#b87d1c}
.panel{padding:0 0 12px;font-size:13px;line-height:1.55;color:#3b352a}
.row{display:flex;padding:8px 0;border-top:1px solid #ddd3bd;font-size:13px}
.row span{width:120px;color:#6b6252}
.row b{flex:1;font-weight:500;color:#1d1a14}
.warn{margin-top:20px;padding:12px 16px;border-left:3px solid #b4472f;background:#f4eee0;font-size:13px;line-height:1.5;color:#3b352a}
.foot{margin-top:22px;padding:14px 0 24px;border-top:1px solid #ddd3bd;font-size:12px;line-height:1.5;color:#6b6252}
@media (max-width:600px){.pad{padding:0 20px}.ch{width:17px;font-size:23px}.dash{padding:0 4px}.group{padding:6px 6px}.vault.big .groups{transform:scale(1.08)}}`;

function head(extensions) {
    const scripts = extensions.map((name) => `<script async custom-element="${name}" src="https://cdn.ampproject.org/v0/${EXTENSIONS[name]}.js"></script>`).join("\n");
    return `<head>
<meta charset="utf-8">
<script async src="https://cdn.ampproject.org/v0.js"></script>
${scripts}
<style amp4email-boilerplate>body{visibility:hidden}</style>
<style amp-custom>${CSS}</style>
</head>`;
}

export function ampHero(site, kind, alt) {
    const base = `https://${site}/email`;
    return `<div class="hero"><amp-anim width="560" height="160" layout="responsive" src="${esc(base)}/${kind}.gif" alt="${esc(alt)}">
<amp-img placeholder width="560" height="160" layout="responsive" src="${esc(base)}/${kind}.png" alt="${esc(alt)}"></amp-img></amp-anim></div>`;
}

export function ampTop(eyebrow) {
    return `<div class="pad"><div class="top"><span class="brand">tiberius</span><span class="eyebrow">${esc(eyebrow)}</span></div></div>`;
}

export function ampVault(code) {
    let i = 0;
    const groups = code.split("-").map((g) => `<div class="group">${[...g].map((ch) => `<span class="ch" style="transition-delay:${(i++) * 45}ms">${esc(ch)}</span>`).join("")}</div>`);
    return `<div id="vault" class="vault" [class]="'vault' + (ui.open ? ' open' : '') + (ui.big ? ' big' : '')">
<div class="groups">${groups.join('<span class="dash">-</span>')}</div>
<div class="cover"><div class="dots">•••• - •••• - ••••</div>
<button class="reveal" on="tap:AMP.setState({ui: {open: true, big: ui.big}})">Tap to reveal your code</button></div>
</div>
<div class="tools"><span [text]="ui.open ? 'Hidden from anyone looking over your shoulder until you tap.' : 'The code stays hidden until you tap.'">The code stays hidden until you tap.</span>
<button class="chip" on="tap:AMP.setState({ui: {open: ui.open, big: !ui.big}})" [text]="ui.big ? 'Smaller' : 'Bigger'">Bigger</button></div>`;
}

export function ampMeter({ fromLabel, untilLabel, percent, untilIso, nextIso }) {
    const pct = Math.max(0.02, Math.min(1, percent / 100));
    return `<div class="meter"><div class="ends"><span>${esc(fromLabel)}</span><span>${esc(untilLabel)}</span></div>
<div class="track"><div class="fill" style="transform:scaleX(${pct.toFixed(3)})"></div></div>
<div class="live"><span class="pulse"></span>Stops working
<amp-timeago layout="fixed-height" height="20" width="auto" datetime="${esc(untilIso)}" locale="en">at ${esc(untilLabel)}</amp-timeago>
· next code
<amp-timeago layout="fixed-height" height="20" width="auto" datetime="${esc(nextIso)}" locale="en">soon</amp-timeago></div></div>`;
}

export function ampTips(tips) {
    return `<div class="slides"><amp-carousel type="slides" layout="fixed-height" height="84" autoplay delay="3800" loop>
${tips.map(([title, body]) => `<div class="slide"><b>${esc(title)}</b><span>${esc(body)}</span></div>`).join("\n")}
</amp-carousel></div>`;
}

export function ampAccordion(sections) {
    return `<amp-accordion animate>
${sections.map(([title, body, expanded]) => `<section${expanded ? " expanded" : ""}><h4>${esc(title)}</h4><div class="panel">${body}</div></section>`).join("\n")}
</amp-accordion>`;
}

export function ampRows(rows) {
    return rows.filter(([, v]) => v).map(([k, v]) => `<div class="row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("");
}

export function ampDocument({ extensions, state, body }) {
    const stateScript = state ? `<amp-state id="ui"><script type="application/json">${JSON.stringify(state)}</script></amp-state>` : "";
    return `<!doctype html>
<html ⚡4email data-css-strict>
${head(extensions)}
<body>
${stateScript}
<div class="wrap"><div class="card">
${body}
</div></div>
</body>
</html>`;
}

export function ampSize(doc) {
    const css = (doc.match(/<style amp-custom>([\s\S]*?)<\/style>/) || ["", ""])[1];
    return { total: Buffer.byteLength(doc), css: Buffer.byteLength(css) };
}
