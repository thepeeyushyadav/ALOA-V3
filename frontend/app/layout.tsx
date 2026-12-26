import type { Metadata } from "next";
import { Toaster } from "sonner";
import "./globals.css";
import SmoothScroll from "@/components/SmoothScroll";
import { AuthProvider } from "@/components/auth/AuthProvider";

export const metadata: Metadata = {
  metadataBase: new URL("https://www.aloav3.com"),
  title: "ALOA V3 — Autonomous Agent for Your Laptop",
  description:
    "ALOA V3 is an autonomous AI agent that reads your commands, reasons through a resilient multi-model backbone, and executes directly on your machine.",
  keywords: [
    "ALOA",
    "autonomous agent",
    "AI",
    "Groq",
    "Gemini",
    "OpenRouter",
    "Bedrock",
  ],
  icons: {
    icon: [
      { url: "/favicon-48x48.png", sizes: "48x48", type: "image/png" },
      { url: "/favicon-96x96.png", sizes: "96x96", type: "image/png" },
      { url: "/favicon-192x192.png", sizes: "192x192", type: "image/png" },
      { url: "/icon.svg", type: "image/svg+xml" },
    ],
    apple: [
      { url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
    ],
    shortcut: ["/favicon.ico"],
  },
  openGraph: {
    title: "ALOA V3 — Autonomous Agent for Your Laptop",
    description:
      "ALOA bridges human intent with autonomous system-level execution — reading your commands, reasoning across a resilient multi-model backbone, and acting directly on your machine.",
    type: "website",
    images: [
      {
        url: "/images/Logo/aloa-v3-logo-dark.png",
        width: 1920,
        height: 1080,
        alt: "ALOA V3 — Autonomous Laptop Operating Agent",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "ALOA V3 — Autonomous Agent for Your Laptop",
    description:
      "ALOA V3 is an autonomous AI agent that reads your commands, reasons through a resilient multi-model backbone, and executes directly on your machine.",
    images: ["/images/Logo/aloa-v3-logo-dark.png"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased bg-black" suppressHydrationWarning>
        <AuthProvider>
          <SmoothScroll>{children}</SmoothScroll>
        </AuthProvider>
        <Toaster
          position="bottom-center"
          toastOptions={{
            className:
              "!rounded-full !border !border-neutral-200 !bg-white !text-neutral-900 !text-[13px] !px-5 !py-3 !shadow-xl",
          }}
        />
      </body>
    </html>
  );
}
