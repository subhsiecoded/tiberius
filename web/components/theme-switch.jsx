"use client";
import { useSyncExternalStore } from "react";
import Icon from "./icons";

function subscribe(callback) {
    window.addEventListener("tb-theme", callback);
    return () => window.removeEventListener("tb-theme", callback);
}
const THEMES = ["paper", "dark", "terminal"];
const read = () => (THEMES.includes(document.documentElement.dataset.theme) ? document.documentElement.dataset.theme : "paper");
const readOnServer = () => "paper";
function applyTheme(next) {
    document.documentElement.dataset.theme = next;
    document.cookie = `tb-theme=${next}; path=/; max-age=31536000; samesite=lax`;
    window.dispatchEvent(new Event("tb-theme"));
}

export default function ThemeSwitch() {
    const theme = useSyncExternalStore(subscribe, read, readOnServer);
    return (<span className="theme-switch" role="group" aria-label="Theme">
      {THEMES.map((name, i) => <span key={name} className="theme-option">{i > 0 && <span className="theme-sep" aria-hidden="true">/</span>}<button type="button" title={`${name} theme`} aria-pressed={theme === name} onClick={() => applyTheme(name)}><Icon name={name === "terminal" ? "monitor" : name} size={16}/><span className="label">{name}</span></button></span>)}
    </span>);
}
