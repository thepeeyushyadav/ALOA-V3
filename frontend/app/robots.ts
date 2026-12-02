import type { MetadataRoute } from "next";

/**
 * Configures search-engine crawl directives keeping public legal/product pages
 * indexable while excluding authenticated workspace and OAuth callback endpoints.
 */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ["/", "/privacy-policy", "/terms-of-service", "/features", "/docs", "/how-it-works", "/pricing"],
        disallow: ["/get-started/", "/auth/"],
      },
    ],
    sitemap: "https://www.aloav3.com/sitemap.xml",
  };
}
