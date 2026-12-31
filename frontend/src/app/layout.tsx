import type { Metadata } from "next";
import { Barlow_Condensed, JetBrains_Mono, Public_Sans } from "next/font/google";
import Script from "next/script";
import type { ReactNode } from "react";
import { AuthProvider } from "@/components/AuthProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import "./globals.css";

const barlowCondensed = Barlow_Condensed({
  subsets: ["latin"],
  weight: ["600", "700"],
  variable: "--font-barlow-condensed",
  display: "swap",
});

const publicSans = Public_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-public-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL("https://mypr-frontend.onrender.com"),
  title: "myPR",
  description:
    "Paste a GitHub Pull Request URL, launch a zero-login sample PR, or sign in with GitHub to stream hunk-verified AI code reviews and publish inline suggestion patches.",
  icons: {
    icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
    shortcut: "/icon.svg",
    apple: "/icon.svg",
  },
  openGraph: {
    type: "website",
    siteName: "myPR",
    title: "myPR",
    description:
      "Stream hunk-verified AI code reviews with LangGraph, Gemini, and SSE — and publish batched GitHub reviews with native suggestion patches.",
    url: "https://mypr-frontend.onrender.com",
  },
  twitter: {
    card: "summary",
    title: "myPR",
    description:
      "Stream hunk-verified AI code reviews over SSE and publish batched GitHub suggestion patches.",
  },
};

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('pr-lens-theme');if(t==='dark'){document.documentElement.classList.add('dark')}else{document.documentElement.classList.remove('dark')}}catch(e){}})();`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      className={`${barlowCondensed.variable} ${publicSans.variable} ${jetbrainsMono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-screen bg-canvas font-sans text-ink antialiased">
        <Script id="mypr-theme-init" strategy="beforeInteractive">
          {THEME_INIT_SCRIPT}
        </Script>
        <ThemeProvider>
          <AuthProvider>{children}</AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
