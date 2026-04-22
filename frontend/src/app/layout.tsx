import type { Metadata } from "next";

import { cn } from "@/lib/cn";
import { inter, spaceGrotesk } from "@/lib/fonts";
import "@/styles/globals.css";

export const metadata: Metadata = {
  title: "hoiho",
  description: "Read-only ClickHouse console for multi-cluster teams.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={cn("dark h-full antialiased", spaceGrotesk.variable, inter.variable)}
    >
      <body className="min-h-full flex flex-col font-body bg-background text-on-surface">
        {children}
      </body>
    </html>
  );
}
