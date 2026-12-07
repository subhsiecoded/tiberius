"use client";
import { useSyncExternalStore } from "react";

// The theme lives on <html data-theme> (set on the server from a cookie, so the
// first paint is right). This switch reads it as an external store.
function subscribe(callback) {
    window.addEventListener("tb-theme", callback);
    return () => window.removeEventListener("tb-theme", callback);
}
const read = () => (document.documentElement.dataset.theme === "dark" ? "dark" : "paper");
const readOnServer = () => "paper";

export default function ThemeSwitch() {
    const theme = useSyncExternalStore(subscribe, read, readOnServer);
    const choose = (next) => {
        document.documentElement.dataset.theme = next;
        document.cookie = `tb-theme=${next}; path=/; max-age=31536000; samesite=lax`;
        window.dispatchEvent(new Event("tb-theme"));
    };
    return (<span className="theme-switch" role="group" aria-label="Theme">
      <button type="button" aria-pressed={theme === "paper"} onClick={() => choose("paper")}>paper</button>
      <span aria-hidden="true">/</span>
      <button type="button" aria-pressed={theme === "dark"} onClick={() => choose("dark")}>dark</button>
    </span>);
}
