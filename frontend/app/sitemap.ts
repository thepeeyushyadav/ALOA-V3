import type { MetadataRoute } from "next";

const SITE_URL = "https://www.aloav3.com";

/**
 * Generates sitemap.xml with public marketing, documentation, authentication, and legal routes.
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const lastModified = new Date("2026-12-02");
  const routes: Array<{ path: string; priority: number; changeFrequency: "weekly" | "monthly" }> = [
    { path: "/", priority: 1.0, changeFrequency: "weekly" },
    { path: "/features", priority: 0.9, changeFrequency: "weekly" },
    { path: "/features/app-manager", priority: 0.7, changeFrequency: "monthly" },
    { path: "/how-it-works", priority: 0.8, changeFrequency: "monthly" },
    { path: "/pricing", priority: 0.7, changeFrequency: "monthly" },
    { path: "/docs", priority: 0.8, changeFrequency: "weekly" },
    { path: "/privacy-policy", priority: 0.9, changeFrequency: "monthly" },
    { path: "/terms-of-service", priority: 0.9, changeFrequency: "monthly" },
  ];

  return routes.map((route) => ({
    url: `${SITE_URL}${route.path === "/" ? "" : route.path}`,
    lastModified,
    changeFrequency: route.changeFrequency,
    priority: route.priority,
  }));
}
