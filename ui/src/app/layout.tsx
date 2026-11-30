import type { Metadata } from "next";
import { Geist, Geist_Mono, Noto_Sans_HK } from "next/font/google";

import { SiteHeader } from "@/components/site-header";
import { TooltipProvider } from "@/components/ui/tooltip";

import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Traditional Chinese glyphs (Cantonese) also cover most Simplified ones; system CJK fonts are fallbacks.
const notoHK = Noto_Sans_HK({
  variable: "--font-noto-hk",
  weight: ["400", "500", "700"],
  preload: false,
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "AgentShelf", template: "%s · AgentShelf" },
  description:
    "Multilingual shopping-intent search and benchmark on a live product catalog: English, Mandarin, Cantonese and code-mixed queries.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`dark ${geistSans.variable} ${geistMono.variable} ${notoHK.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col bg-background">
        <TooltipProvider>
          <SiteHeader />
          <main className="flex-1">{children}</main>
          <footer className="border-t py-6 text-center text-xs text-muted-foreground">
            AgentShelf · portfolio demo · product data via the public Shop MCP catalog · not affiliated with Shopify
          </footer>
        </TooltipProvider>
      </body>
    </html>
  );
}
