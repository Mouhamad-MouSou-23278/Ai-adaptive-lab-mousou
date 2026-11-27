import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "LabCloud Studio — Virtual Coding Labs & Adaptive Learning",
  description:
    "Isolated cloud coding & PostgreSQL environments with BKT/ML adaptive learning",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="academic-indigo" suppressHydrationWarning>
      <body className="min-h-screen themed-canvas antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
