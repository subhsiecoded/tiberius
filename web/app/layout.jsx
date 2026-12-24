import { IBM_Plex_Mono, IBM_Plex_Sans, Source_Serif_4 } from "next/font/google";
import localFont from "next/font/local";
import { cookies } from "next/headers";
import "./globals.css";

const serif = Source_Serif_4({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-serif", display: "swap" });
const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-sans", display: "swap" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono", display: "swap" });
const terminal = localFont({
    src: [
        { path: "./fonts/tiberius-mono-400.woff2", weight: "400" },
        { path: "./fonts/tiberius-mono-500.woff2", weight: "500" },
        { path: "./fonts/tiberius-mono-700.woff2", weight: "600 700" }
    ],
    variable: "--font-terminal", display: "swap", preload: false
});

export const metadata = {
    title: "tiberius",
    description: "tiberius - a live market terminal and AI investment desk for the Indian stock market.",
    applicationName: "tiberius",
    appleWebApp: { title: "tiberius", capable: true, statusBarStyle: "black-translucent" }
};
export const viewport = {
    width: "device-width",
    initialScale: 1,
    viewportFit: "cover",
    themeColor: [
        { media: "(prefers-color-scheme: light)", color: "#eae2cf" },
        { media: "(prefers-color-scheme: dark)", color: "#15130e" }
    ]
};

export default async function RootLayout({ children }) {
    const jar = await cookies();
    const saved = jar.get("tb-theme")?.value;
    const theme = ["dark", "terminal"].includes(saved) ? saved : "paper";
    const font = jar.get("tb-font")?.value === "plex" ? "plex" : "tiberius";
    return (<html lang="en" data-theme={theme} data-font={font} className={`${serif.variable} ${sans.variable} ${mono.variable} ${terminal.variable}`}>
      <body>{children}</body>
    </html>);
}
