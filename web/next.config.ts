import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // fully dynamic, authenticated admin: no static shell to prerender
  cacheComponents: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
