import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Saat build, dashboard disajikan backend di /app. Saat dev, Vite berjalan di :5173
// dan meneruskan /api ke backend di :8000 (tidak perlu CORS).
export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === "build" ? "/app/" : "/",
  server: {
    port: 5173,
    proxy: {
      "/api": { target: process.env.KR_API_URL ?? "http://localhost:8000", changeOrigin: true },
    },
  },
}));
