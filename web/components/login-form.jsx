"use client";
import { useRouter } from "next/navigation";
import BrandMark from "./brand-mark";
import { useState } from "react";
import ThemeSwitch from "./theme-switch";
export default function LoginForm() {
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const router = useRouter();
    async function submit(event) {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            const response = await fetch("/api/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ password })
            });
            const data = await response.json();
            if (!response.ok)
                throw new Error(data.detail || "Unable to sign in");
            router.replace("/");
            router.refresh();
        }
        catch (err) {
            setError(err instanceof Error ? err.message : "Unable to sign in");
        }
        finally {
            setBusy(false);
        }
    }
    return (<main className="login-shell">
      <header className="login-masthead">
        <div><div className="login-mark"><BrandMark size={34}/>tiberius</div><p>Indian markets research</p></div>
        <ThemeSwitch/>
      </header>
      <form className="login-card" onSubmit={submit}>
        <h1>Sign in</h1>
        <p className="muted">Research Indian equities, IPOs and market data with tiberius AI. Enter the access password your workspace owner shared with you.</p>
        <label htmlFor="terminal-password">Access password</label>
        <input id="terminal-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required autoFocus/>
        {error && <p className="login-error">{error}</p>}
        <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="login-foot">Private workspace. tiberius is a research tool and never places orders.</p>
      </form>
    </main>);
}
