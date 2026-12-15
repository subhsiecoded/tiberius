"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import BrandMark from "./brand-mark";
import ThemeSwitch from "./theme-switch";

function formatCode(value) {
    const upper = value.toUpperCase();
    const letters = upper.replace(/[^0-9A-Z]/g, "");
    const grouped = letters.length > 12 ? [...upper.matchAll(/(?<![0-9A-Z])([0-9A-Z]{4})[\s-]?([0-9A-Z]{4})[\s-]?([0-9A-Z]{4})(?![0-9A-Z])/g)]
        .map((m) => m.slice(1).join(""))
        .filter((code) => /^[0-9A-HJKMNP-TV-Z]{12}$/.test(code)) : [];
    const clean = grouped.length ? grouped[grouped.length - 1] : letters.slice(0, 12);
    return clean.match(/.{1,4}/g)?.join("-") ?? "";
}

async function post(url, body) {
    const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    let data = {};
    try {
        data = await response.json();
    }
    catch {
        data = {};
    }
    if (!response.ok)
        throw new Error(data.detail || "Something went wrong. Try again.");
    return data;
}

export default function LoginForm({ totp = false, inbox = "your inbox" }) {
    const [code, setCode] = useState("");
    const [otp, setOtp] = useState("");
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);
    const [sending, setSending] = useState(false);
    const router = useRouter();

    async function submit(event) {
        event.preventDefault();
        setBusy(true);
        setError("");
        setNotice("");
        try {
            await post("/api/login", { code, otp });
            router.replace("/");
            router.refresh();
        }
        catch (err) {
            setError(err instanceof Error ? err.message : "Unable to sign in");
            setOtp("");
        }
        finally {
            setBusy(false);
        }
    }

    async function requestCode() {
        setSending(true);
        setError("");
        setNotice("");
        try {
            const data = await post("/api/auth/request-code");
            setNotice(data.detail || `Sent to ${inbox}.`);
        }
        catch (err) {
            setError(err instanceof Error ? err.message : "The email couldn't be sent");
        }
        finally {
            setSending(false);
        }
    }

    const ready = code.replace(/-/g, "").length === 12 && (!totp || otp.length === 6);
    return (<main className="login-shell">
      <header className="login-masthead">
        <div><div className="login-mark"><BrandMark size={34}/>tiberius</div><p>Indian markets research</p></div>
        <ThemeSwitch/>
      </header>
      <form className="login-card" onSubmit={submit} noValidate>
        <h1>Sign in</h1>
        <p className="muted">Enter the access code from the latest tiberius email to {inbox}. A new code arrives every 30 minutes.</p>
        <label htmlFor="access-code">Access code</label>
        <input id="access-code" className="login-code" inputMode="text" autoComplete="one-time-code" autoCapitalize="characters" spellCheck={false}
          placeholder="XXXX-XXXX-XXXX" value={code} onChange={(event) => setCode(formatCode(event.target.value))} required autoFocus
          aria-describedby="code-help"/>
        <p id="code-help" className="login-help">Twelve letters and numbers. Dashes are optional.</p>
        {totp && <>
          <label htmlFor="authenticator-code">Authenticator code</label>
          <input id="authenticator-code" className="login-code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" placeholder="6 digits"
            value={otp} onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))} maxLength={6} required/>
        </>}
        {error && <p className="login-error" role="alert">{error}</p>}
        {notice && <p className="login-notice" role="status">{notice}</p>}
        <button type="submit" disabled={busy || !ready}>{busy ? "Signing in…" : "Sign in"}</button>
        <button type="button" className="login-secondary" onClick={requestCode} disabled={sending}>{sending ? "Sending…" : "Email me a code now"}</button>
        <p className="login-foot">Every sign-in sends an alert to {inbox}. tiberius never emails sign-in links and never places orders.</p>
        <details className="login-terminal">
          <summary>Use tiberius in your terminal</summary>
          <p>Install once, then run <code>tiberius</code> and sign in with the same access code.</p>
          <span>PowerShell</span>
          <code className="login-command">irm https://tiberius.vercel.app/terminal/install.ps1 | iex</code>
          <span>Command Prompt</span>
          <code className="login-command">{'powershell -ExecutionPolicy Bypass -c "irm https://tiberius.vercel.app/terminal/install.ps1 | iex"'}</code>
          <span>macOS and Linux</span>
          <code className="login-command">curl -fsSL https://tiberius.vercel.app/terminal/install.sh | sh</code>
        </details>
      </form>
    </main>);
}
