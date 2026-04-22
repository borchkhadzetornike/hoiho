import localFont from "next/font/local";

/**
 * Self-hosted Space Grotesk Variable (latin subset).
 * Loaded at build time from public/fonts/; no runtime Google Fonts CDN.
 * See ADR-0006.
 */
export const spaceGrotesk = localFont({
  src: [
    {
      path: "../../public/fonts/space-grotesk-variable.woff2",
      weight: "300 700",
      style: "normal",
    },
  ],
  variable: "--font-space-grotesk",
  display: "swap",
  fallback: ["system-ui", "sans-serif"],
});

/**
 * Self-hosted Inter Variable (latin subset).
 * Same self-hosting rule applies; see ADR-0006.
 */
export const inter = localFont({
  src: [
    {
      path: "../../public/fonts/inter-variable.woff2",
      weight: "100 900",
      style: "normal",
    },
  ],
  variable: "--font-inter",
  display: "swap",
  fallback: ["system-ui", "sans-serif"],
});
