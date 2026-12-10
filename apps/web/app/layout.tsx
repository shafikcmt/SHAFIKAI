import type { Metadata } from "next";

import { brandName } from "@/lib/config";
import "./globals.css";

export const metadata: Metadata = {
  title: brandName,
  description: "Personal AI assistant",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 antialiased">{children}</body>
    </html>
  );
}
