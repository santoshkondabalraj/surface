import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Builds a self-contained server (.next/standalone) for the Docker image
  output: "standalone",
  turbopack: {
    // Prevent Turbopack from walking up to D:\Tastemaker_bot due to the
    // mcp_server package-lock.json, which caused the slow filesystem warning
    root: __dirname,
  },
};

export default nextConfig;
