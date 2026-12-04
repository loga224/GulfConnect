import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: process.env.GULFCONNECT_TEST_URL,
    channel: process.env.GULFCONNECT_TEST_BROWSER,
    trace: "retain-on-failure",
  },
});
