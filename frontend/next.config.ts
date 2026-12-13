import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_INTERNAL_URL;
const nextConfig: NextConfig = {
  reactStrictMode: true,
  env: backendUrl ? { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "" } : {},
  async rewrites() {
    if (!backendUrl) {
      return [];
    }
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl.replace(/\/$/, "")}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
