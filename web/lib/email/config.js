import "server-only";
import { isEmail } from "./mime.js";

export const OWNER = "subhasish5702@gmail.com";

export function emailConfig(env = process.env) {
    const from = (env.ACCESS_CODE_FROM || OWNER).trim();
    const resendFrom = (env.RESEND_FROM || "onboarding@resend.dev").trim();
    return {
        from,
        fromName: "tiberius",
        to: (env.ACCESS_CODE_TO || OWNER).trim(),
        smtp: {
            host: (env.SMTP_HOST || "smtp.gmail.com").trim(),
            port: Number(env.SMTP_PORT || 465),
            user: (env.SMTP_USER || from).trim(),
            pass: String(env.SMTP_APP_PASSWORD || "").replace(/\s+/g, "")
        },
        resend: {
            apiKey: String(env.RESEND_API_KEY || "").trim(),
            from: { email: resendFrom, name: "tiberius" }
        },
        site: (env.TIBERIUS_SITE_NAME || "tiberius.vercel.app").trim().replace(/^https?:\/\//, "").replace(/\/.*$/, "")
    };
}

export function addressesValid(config) {
    return isEmail(config.from) && isEmail(config.to);
}

export function maskEmail(address) {
    const [name, domain] = String(address).split("@");
    if (!domain)
        return "your inbox";
    return `${name.slice(0, 2)}${"•".repeat(Math.max(2, name.length - 3))}${name.slice(-1)}@${domain}`;
}
