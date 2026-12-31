import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "BLACK NEXUS — Intelligence, without limits.",
  description:
    "A self-hosted AI platform for models, autonomous agents and developers.",
  icons: {
    icon: "/black-nexus-mark.webp",
    shortcut: "/black-nexus-mark.webp",
    apple: "/black-nexus-mark.webp",
  },
};

export default function RootLayout({
  children,
}: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
