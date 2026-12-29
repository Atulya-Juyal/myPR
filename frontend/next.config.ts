import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  ...(process.env.STATIC_EXPORT === "true" ? { output: "export" as const } : {}),
  reactStrictMode: true,
  poweredByHeader: false,
  transpilePackages: ["shiki"],
};

export default nextConfig;
