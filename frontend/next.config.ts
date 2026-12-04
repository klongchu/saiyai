import type { NextConfig } from "next";

const isTauriStatic = process.env.TAURI_BUILD === "1";

const nextConfig: NextConfig = {
  ...(isTauriStatic
    ? { output: "export", trailingSlash: true }
    : {
        async rewrites() {
          return [
            {
              source: "/api/v1/:path*",
              destination: "http://127.0.0.1:8000/api/v1/:path*",
            },
            {
              source: "/media/:path*",
              destination: "http://127.0.0.1:8000/media/:path*",
            },
          ];
        },
      }),
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
