import { defineConfig } from "@playwright/test";

const port = process.env.WEB_PORT ?? "3000";

export default defineConfig({
  testDir: "./e2e",
  reporter: "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? `http://127.0.0.1:${port}`,
    trace: "off",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH }
      : {},
  },
  // Starts the built web app unless E2E_BASE_URL points at an already-running stack.
  // The API must be reachable at API_INTERNAL_URL (default http://localhost:8000).
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: `npm run build && npx next start -H 127.0.0.1 -p ${port}`,
        url: `http://127.0.0.1:${port}`,
        reuseExistingServer: true,
        timeout: 180_000,
      },
});
