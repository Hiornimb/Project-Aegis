/// <reference types="vitest" />
// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite config for the Aegis governance dashboard.
// - React plugin enables JSX/Fast Refresh in dev.
// - Dev proxy forwards /api + /ws + /health to the FastAPI backend on :8000 so
//   the browser talks same-origin (no CORS) during `npm run dev`.
// - In production the built bundle is served by FastAPI's StaticFiles mount
//   (single-container deploy) or nginx (docker-compose), both same-origin, so
//   no build-time backend URL is required.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/webhook": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/health": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/metrics": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/ws": {
        target: "ws://localhost:8000",
        ws: true,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/__tests__/setup.ts"],
    css: false,
  },
});
