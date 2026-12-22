import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { NavShell } from "@/components/NavShell";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "AI DocFlow SME — Grounded Document Review & Reconciliation",
  description: "Split-View OCR Bounding Box verification and PO vs Invoice Rule Engine",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${mono.variable}`} suppressHydrationWarning>
      <body className="min-h-screen font-sans docflow-canvas-bg text-slate-900 antialiased">
        <NavShell>{children}</NavShell>
      </body>
    </html>
  );
}
