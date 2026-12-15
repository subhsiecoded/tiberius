import "server-only";

const BROWSERS = [
    [/Edg(?:e|A|iOS)?\/(\d+)/, "Edge"],
    [/OPR\/(\d+)/, "Opera"],
    [/SamsungBrowser\/(\d+)/, "Samsung Internet"],
    [/Firefox\/(\d+)/, "Firefox"],
    [/FxiOS\/(\d+)/, "Firefox"],
    [/CriOS\/(\d+)/, "Chrome"],
    [/Chrome\/(\d+)/, "Chrome"],
    [/Version\/(\d+)[\d.]* .*Safari\//, "Safari"]
];
const SYSTEMS = [
    [/iPhone|iPod/, "iPhone"],
    [/iPad/, "iPad"],
    [/Android/, "Android"],
    [/Windows NT/, "Windows"],
    [/CrOS/, "ChromeOS"],
    [/Mac OS X|Macintosh/, "macOS"],
    [/Linux/, "Linux"]
];

export function describeAgent(agent) {
    const ua = String(agent || "");
    if (!ua)
        return "Unknown device";
    const terminal = ua.match(/^tiberius-terminal\/([\w.]+) \(([^;)]+)/);
    if (terminal)
        return `tiberius terminal app ${terminal[1]} on ${terminal[2]}`;
    if (/curl|wget|python|httpx|node-fetch|axios|Go-http|java\//i.test(ua))
        return `Script or command-line tool (${ua.slice(0, 40)})`;
    const browser = BROWSERS.find(([re]) => re.test(ua));
    const system = SYSTEMS.find(([re]) => re.test(ua));
    const name = browser ? `${browser[1]} ${ua.match(browser[0])[1]}` : "A browser";
    return system ? `${name} on ${system[1]}` : name;
}
