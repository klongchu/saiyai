import type { NextConfig } from "next";

const isTauriStatic = process.env.TAURI_BUILD === "1";

const nextConfig: NextConfig = {
  ...(isTauriStatic ? { output: "export", trailingSlash: true } : {}),
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
