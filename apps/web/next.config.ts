import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  transpilePackages: ["@shafik/api-client"],
  poweredByHeader: false,
};

export default nextConfig;
