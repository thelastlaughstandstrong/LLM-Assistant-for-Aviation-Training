import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1", // never reachable from other computers
    port: 5173,
    strictPort: true,
    // The browser talks to one address only, so the backend needs no cross-origin rules.
    proxy: { "/health": backend, "/scenarios": backend, "/ask": backend, "/chat": backend },
  },
});
