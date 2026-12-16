import { defineConfig } from "@playwright/test";

// E2E tests run against a running stack (`make up`) with a user created by `make user`.
// Credentials: PLAAI_E2E_USERNAME / PLAAI_E2E_PASSWORD.
export default defineConfig({
  testDir: "tests/e2e",
  use: {
    baseURL: process.env.PLAAI_BASE_URL ?? "http://localhost:3000",
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH }
      : {},
  },
});
