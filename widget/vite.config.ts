import { defineConfig } from "vite";
import preact from "@preact/preset-vite";
import path from "node:path";
import { fileURLToPath } from "node:url";

export default defineConfig(({ command }) => {
  if (command === "serve") {
    // Demo de desarrollo: servimos el widget en :5174 y el backend se sondea
    // vía proxy (mismo origen → sin CORS). El backend va en :8000 con `poe dev`.
    return {
      plugins: [preact()],
      server: {
        port: 5174,
        proxy: {
          "/api": "http://localhost:8000",
        },
      },
    };
  }
  // Build de distribución: un solo archivo IIFE que la página del restaurante
  // carga con <script src="pase-widget.js"> y monta con PaseWidget.mount(...).
  return {
    plugins: [preact()],
    build: {
      lib: {
        entry: path.resolve(path.dirname(fileURLToPath(import.meta.url)), "src/main.tsx"),
        name: "PaseWidget",
        formats: ["iife"],
        fileName: () => "pase-widget.js",
      },
      outDir: "dist",
    },
  };
});
