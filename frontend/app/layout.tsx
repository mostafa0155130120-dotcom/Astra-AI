import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Astra AI — Calm Multi-Agent Workspace",
  description:
    "A calm, bilingual multi-agent AI workspace for research, coding, document Q&A, CSV analysis, tasks, and personal memory.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
