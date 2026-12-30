// Purpose: configure Vite for the React Mission Control frontend.

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/auth": "http://127.0.0.1:8000",
      "/history": "http://127.0.0.1:8000",
      "/memory": "http://127.0.0.1:8000",
      "/chat": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/provider": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/health": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      "/cache": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
