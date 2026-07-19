import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Backend API base. In docker-compose the dashboard container talks to the
// backend service over the docker network; for `npm run dev` on the host it
// defaults to localhost:8000.
const backendUrl = process.env.VITE_BACKEND_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    // Proxy API + WS to the backend so the browser avoids CORS and can use a
    // relative `/api` base path during development.
    proxy: {
      "/api": { target: backendUrl, changeOrigin: true },
      "/ws": { target: backendUrl, changeOrigin: true, ws: true },
      "/health": { target: backendUrl, changeOrigin: true },
    },
  },
});
