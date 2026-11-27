import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "LabCloud — Virtual Coding Labs",
  description: "Isolated cloud coding environments for academic courses",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F6F8FA] text-slate-900 antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
