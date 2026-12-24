const IST_OFFSET = 330 * 60000;
export const PHASES = { "pre-open": "Pre-open", open: "Live", "closing-auction": "Closing auction", "post-close": "Post-close", closed: "Market closed" };
const closedDays = new Map();

export function istParts(now = new Date()) {
    const shifted = new Date(now.getTime() + IST_OFFSET);
    return {
        date: shifted.toISOString().slice(0, 10),
        day: shifted.getUTCDay(),
        minutes: shifted.getUTCHours() * 60 + shifted.getUTCMinutes(),
        seconds: shifted.getUTCSeconds()
    };
}

export function rememberStatus(status) {
    if (!status || typeof status !== "object" || typeof status.date !== "string")
        return;
    if (typeof status.day_closed === "string")
        closedDays.set(status.date, status.day_closed);
    else
        closedDays.delete(status.date);
}

export function dayClosed(now = new Date()) {
    const { date, day } = istParts(now);
    if (day === 0 || day === 6)
        return "weekend";
    return closedDays.get(date) || null;
}

export function marketPhase(now = new Date()) {
    if (dayClosed(now))
        return "closed";
    const { minutes } = istParts(now);
    if (minutes >= 540 && minutes < 555)
        return "pre-open";
    if (minutes >= 555 && minutes < 930)
        return "open";
    if (minutes >= 930 && minutes < 945)
        return "closing-auction";
    if (minutes >= 950 && minutes < 960)
        return "post-close";
    return "closed";
}

export function marketSession(now = new Date()) {
    const phase = marketPhase(now);
    if (phase === "closing-auction")
        return "open";
    return phase === "open" || phase === "pre-open" ? phase : "closed";
}

export function phaseLabel(now = new Date()) {
    const why = dayClosed(now);
    if (why && why !== "weekend")
        return `Closed: ${why}`;
    return PHASES[marketPhase(now)];
}
