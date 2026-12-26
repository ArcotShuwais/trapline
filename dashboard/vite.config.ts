import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dashboard always talks to the API through /api on the same origin.
// That keeps one URL for the phone preview and avoids CORS surprises.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 3000,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      // The two synthetic test shops are served by the API, so the panel can use one origin.
      "/shops": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
