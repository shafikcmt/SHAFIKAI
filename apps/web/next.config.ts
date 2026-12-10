import type { NextConfig } from "next";

const apiOrigin = process.env.API_INTERNAL_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  transpilePackages: ["@shafik/api-client"],
  poweredByHeader: false,
  // Django URLs end with "/"; keep them as they are instead of redirecting.
  skipTrailingSlashRedirect: true,
  // The browser calls same-origin /api/*; Next.js proxies it to Django, so the session cookie
  // stays first-party and HttpOnly, and no CORS is needed.
  async rewrites() {
    // Two rules because `:path*` drops the trailing slash that Django URLs need.
    return [
      { source: "/api/:path*/", destination: `${apiOrigin}/api/:path*/` },
      { source: "/api/:path*", destination: `${apiOrigin}/api/:path*` },
    ];
  },
};

export default nextConfig;
