import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { ThemeProvider } from "@/components/theme-provider";
import ErrorBoundary from "@/components/ErrorBoundary";

const inter = Inter({
  subsets: ["latin", "latin-ext"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "HukukMind — Yapay Zeka Hukuk Asistanı",
  description:
    "HukukMind, yapay zeka destekli profesyonel bir hukuk araştırma asistanıdır. Türkiye Cumhuriyeti Anayasası, kanunlar, yönetmelikler ve mevzuat hakkında sorularınızı sorun. Atıflı ve güvenilir hukuki bilgiye ulaşın.",
  keywords: [
    "hukuk asistanı",
    "yapay zeka avukat",
    "hukuk araştırma",
    "hukuk chatbot",
    "türk hukuku",
    "anayasa",
    "mevzuat",
    "kanun",
  ],
  authors: [{ name: "HukukMind" }],
  openGraph: {
    title: "HukukMind — Yapay Zeka Hukuk Asistanı",
    description:
      "Yapay zeka destekli profesyonel hukuk araştırma asistanı. Atıflı mevzuat bilgisi.",
    type: "website",
    locale: "tr_TR",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" className={inter.variable} suppressHydrationWarning>
      <body className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans antialiased">
        <ThemeProvider
          attribute="class"
          defaultTheme="system"
          enableSystem
          disableTransitionOnChange
        >
          <ErrorBoundary>{children}</ErrorBoundary>
        </ThemeProvider>
      </body>
    </html>
  );
}
