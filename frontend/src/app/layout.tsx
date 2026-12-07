import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import { AppProviders } from "@/components/layout/AppProviders";

import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
  display: "swap",
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "AI Geography Atlas",
  description:
    "Ask about geography, understand the answer, and see it on the map. A verified interactive atlas for UPSC and competitive-exam students.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // The map workspace is a fixed-viewport application; zooming the page would
  // fight with map gestures on touch devices.
  maximumScale: 1,
  userScalable: false,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fafaf9" },
    { media: "(prefers-color-scheme: dark)", color: "#0c0a09" },
  ],
};

/**
 * Applies the saved theme before first paint.
 *
 * Without this the page renders light and then flips, which is jarring on a
 * dark-mode device. Kept tiny and dependency-free on purpose.
 */
const themeBootstrap = `
(function(){try{
  var t = localStorage.getItem('atlas-theme');
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
}catch(e){}})();
`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <head>
        {/* Open the tile connection early; it is the slowest first-paint
            dependency on a mobile network. */}
        <link rel="preconnect" href="https://tiles.openfreemap.org" crossOrigin="" />
        <script dangerouslySetInnerHTML={{ __html: themeBootstrap }} />
      </head>
      <body className={`${geistSans.variable} ${geistMono.variable} antialiased`}>
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
