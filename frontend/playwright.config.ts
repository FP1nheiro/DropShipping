import { defineConfig, devices } from "@playwright/test";

/**
 * E2E contra o backend em modo DEMO (banco isolado data/demo/demo.db; sem chamadas externas)
 * e o frontend em build de produção. Restaurar a demo:
 *   cd ../backend && uv run python -m app.cli demo reset && uv run python -m app.cli demo seed
 */
export default defineConfig({
  testDir: "./tests/e2e",
  globalSetup: "./tests/e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1, // testes mutam o mesmo banco demo (runs, watchlist)
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "off",
    screenshot: "off",
    video: "off",
    locale: "pt-BR",
    timezoneId: "America/Recife",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      // equivalente a: cd ../backend && DEMO_MODE=true uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
      command: "uv run uvicorn app.main:app --host 127.0.0.1 --port 8000",
      cwd: "../backend",
      env: { DEMO_MODE: "true" },
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: "npm run build && npm run start",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: true,
      timeout: 240_000,
      env: { NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
