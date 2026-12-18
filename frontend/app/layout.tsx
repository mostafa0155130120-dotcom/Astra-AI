import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Astra AI — مساحة عملك الذكية",
  description: "مساحة عمل متكاملة للبحث والملفات والمهام والمساعدات المتخصصة."
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ar"><body>{children}</body></html>;
}

