import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "LabCloud Studio — Adaptive Coding & PostgreSQL Labs",
  description:
    "Unified Adaptive Learning & Virtual Lab IDE with BKT, ML Struggle Prediction, and Visual Trace Execution",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="emerald-lablight" suppressHydrationWarning>
      <body className="min-h-screen themed-canvas antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
