import { IBM_Plex_Mono, IBM_Plex_Sans, Source_Serif_4 } from "next/font/google";
import { cookies } from "next/headers";
import "./globals.css";

const serif = Source_Serif_4({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-serif", display: "swap" });
const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-sans", display: "swap" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono", display: "swap" });

export const metadata = {
    title: "Tiberius | Indian market research",
    description: "Tiberius - a market terminal and AI research desk for NSE equities, IPOs and Indian markets."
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

// The theme is a cookie, read on the server, so the first paint is already right
// (no flash, and no inline script for the CSP to allow).
export default async function RootLayout({ children }) {
    const jar = await cookies();
    const theme = jar.get("tb-theme")?.value === "dark" ? "dark" : "paper";
    return (<html lang="en" data-theme={theme} className={`${serif.variable} ${sans.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>);
}
