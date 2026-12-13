import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Die Oberfläche spricht nur mit der Schnittstelle. Beim Entwickeln reicht Vite die
// Anfragen an die lokale Umgebung weiter (make umgebung).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // Das ui-kit und die Oberfläche müssen sich je eine Kopie dieser Pakete teilen
    dedupe: ["react", "react-dom", "zustand", "recharts", "sonner", "react-router"],
    alias: { "@": "/src" },
  },
  server: { proxy: { "/api": "http://localhost:9020" } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: { include: [/src\/app\.css/] },
  },
});
