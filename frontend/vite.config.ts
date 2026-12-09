import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Node's process, declared here because the project has no @types/node.
declare const process: { env: Record<string, string | undefined> };

// The dev server forwards /api/... to the backend with the /api prefix removed,
// the same as nginx does in the Docker stack. API_PORT (default 8000) is the backend port;
// ./run.sh sets it when it has to move the backend off a busy port.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    proxy: {
      "/api": {
        target: `http://localhost:${process.env.API_PORT || 8000}`,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
