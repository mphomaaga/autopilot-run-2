import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server forwards /api/... to the backend with the /api prefix removed,
// the same as nginx does in the Docker stack.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
