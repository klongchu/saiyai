import type { NextConfig } from "next";

const isTauriStatic = process.env.TAURI_BUILD === "1";
const backendPort = process.env.BACKEND_PORT || process.env.NEXT_PUBLIC_BACKEND_PORT || "8010";

const nextConfig: NextConfig = {
  ...(isTauriStatic
    ? { output: "export", trailingSlash: true }
    : {
        async rewrites() {
          return [
            {
              source: "/api/v1/:path*",
              destination: `http://127.0.0.1:${backendPort}/api/v1/:path*`,
            },
            {
              source: "/media/:path*",
              destination: `http://127.0.0.1:${backendPort}/media/:path*`,
            },
          ];
        },
      }),
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
