import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.IAI_BACKEND;

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // Development only: the backend accepts its own address and nothing else, so requests are re-addressed here.
    proxy: backend ? { "/api": { target: backend, changeOrigin: true, headers: { origin: backend } } } : undefined,
  },
  build: { assetsInlineLimit: 0 },
});
