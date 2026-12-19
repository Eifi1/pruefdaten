import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Die Oberfläche spricht nur mit der Schnittstelle. Beim Entwickeln reicht Vite die
// Anfragen an die laufende Schnittstelle weiter (make entwicklung).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // Das ui-kit und die Oberfläche müssen sich je eine Kopie dieser Pakete teilen
    dedupe: ["react", "react-dom", "zustand", "recharts", "sonner", "react-router"],
    alias: { "@": "/src" },
  },
  // /simulation: die simulierten Prüfstände, nur in der Entwicklung (make entwicklung)
  server: { proxy: { "/api": "http://localhost:9020", "/simulation": "http://localhost:9030" } },
  build: {
    rolldownOptions: {
      output: {
        // Die Seiten werden erst beim Öffnen geladen (Anwendung.tsx). Dazu zwei feste Teile,
        // die sich selten ändern und so nach einem neuen Bau im Browser bleiben:
        //   react      wird immer gebraucht
        //   diagramme  recharts mit seinen Abhängigkeiten, nur für Datei und Versuch
        // React hat Vorrang, sonst zöge recharts es in den Teil der Diagramme, und der
        // müsste beim ersten Abruf mitkommen.
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/, priority: 2 },
            { name: "diagramme", test: /node_modules[\\/]recharts[\\/]/, priority: 1 },
          ],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: { include: [/src\/app\.css/] },
  },
});
