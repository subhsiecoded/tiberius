const PATHS = {
    board: <path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" />,
    markets: <path d="M4 6h16M4 12h16M4 18h10" />,
    chart: <path d="M4 19V5M4 19h16M7 15l4-5 3 3 5-7" />,
    research: <><circle cx="11" cy="11" r="6" /><path d="m20 20-4.5-4.5" /></>,
    functions: <path d="M5 7l4 4-4 4M11 17h8" />,
    terminal: <><rect x="3" y="4" width="18" height="16" /><path d="M7 9l3 3-3 3M12 15h5" /></>,
    advisor: <path d="M4 17l5-5 4 4 7-8M15 8h5v5" />,
    ask: <path d="M12 3l2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z" />,
    learn: <path d="M4 5.5C6.5 4.3 9.3 4.3 12 6c2.7-1.7 5.5-1.7 8-.5V19c-2.5-1.2-5.3-1.2-8 .5-2.7-1.7-5.5-1.7-8-.5zM12 6v13.5" />,
    signout: <path d="M14 4h5v16h-5M10 8l-4 4 4 4M6 12h10" />,
    paper: <><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8" /></>,
    dark: <path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z" />,
    monitor: <><rect x="3" y="4" width="18" height="12" /><path d="M7 8h4M7 11h7M9 20h6M12 16v4" /></>,
    glossary: <path d="M5 4h11l3 3v13H5zM9 9h6M9 13h6M9 17h4" />,
    lessons: <path d="M4 6h3M4 12h3M4 18h3M10 6h10M10 12h10M10 18h10" />,
    back: <path d="M10 6l-6 6 6 6M4 12h16" />,
    cursor: <path d="M12 3v18M3 12h18" />,
    trend: <><path d="M6.5 17.5l11-11" /><path d="M3 18.5h3v3H3zM18 2.5h3v3h-3z" /></>,
    level: <><path d="M3 12h7M14 12h7" /><path d="M10.5 10.5h3v3h-3z" /></>,
    fib: <path d="M3 5h18M3 10h18M3 14h18M3 19h18M6 19L18 5" />,
    measure: <path d="M3 9h18v6H3zM7 9v3M11 9v3M15 9v3M19 9v3" />,
    erase: <path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13M10.5 11v5M13.5 11v5" />,
    plus: <path d="M12 5v14M5 12h14" />,
    minus: <path d="M5 12h14" />,
    latest: <path d="M5 6l6 6-6 6M12 6l6 6-6 6M20 5v14" />,
    fit: <path d="M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4" />,
    download: <path d="M12 4v11M7 10l5 5 5-5M4 20h16" />,
    expand: <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" />,
    shrink: <path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5" />,
    type: <path d="M4 18L9 6l5 12M5.8 14h6.4M20 11v7M20 14.5a2.6 3 0 1 0 0 .2" />
};

export default function Icon({ name, size = 18 }) {
    return <svg className="ico" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="square" strokeLinejoin="miter" aria-hidden="true" focusable="false">{PATHS[name]}</svg>;
}

export function IconLabel({ name, children }) {
    return <><Icon name={name}/><span className="label">{children}</span></>;
}
