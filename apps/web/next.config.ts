import path from "node:path";
import type { NextConfig } from "next";

const API_ORIGIN = "https://black-nexus-api.onrender.com";

const nextConfig: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: path.resolve(__dirname, "../.."),
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: `${API_ORIGIN}/api/v1/:path*` },
      { source: "/v1/:path*", destination: `${API_ORIGIN}/v1/:path*` },
    ];
  },
};

export default nextConfig;
