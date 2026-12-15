import type { Metadata } from "next";
import "./globals.css";
import { NavShell } from "@/components/NavShell";

export const metadata: Metadata = {
  title: "AI DocFlow SME — Grounded Document Review & Reconciliation",
  description: "Split-View OCR Bounding Box verification and PO vs Invoice Rule Engine",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        <NavShell>{children}</NavShell>
      </body>
    </html>
  );
}
