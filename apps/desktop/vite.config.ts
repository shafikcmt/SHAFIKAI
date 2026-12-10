import { defineConfig } from "vitest/config";

// Tauri serves the built files from dist/; the dev server is only for `tauri dev`.
export default defineConfig({
  clearScreen: false,
  server: { port: 1420, strictPort: true },
  build: { outDir: "dist", target: "es2022" },
  test: { environment: "jsdom", globals: true },
});
