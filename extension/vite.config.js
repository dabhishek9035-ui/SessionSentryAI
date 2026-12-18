import { defineConfig } from "vite";
export default defineConfig({
  base: "./",
  build: {
    rollupOptions: {
      input: {
        popup: "popup.html",
        dashboard: "dashboard.html",
        portal: "portal.html",
        worker: "src/worker.ts",
      },
      output: {
        entryFileNames: (c) =>
          c.name === "worker" ? "worker.js" : "assets/[name]-[hash].js",
      },
    },
  },
});
