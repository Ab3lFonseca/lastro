import { defineConfig } from "@playwright/test"

const base = process.env.LASTRO_E2E_DATABASE_URL ?? "postgresql+psycopg://lastro@127.0.0.1:55432/lastro_e2e"
const env = { LASTRO_DATABASE_URL: base, LASTRO_DATA_DIR: "../frontend/test-results/dados", LASTRO_FRONTEND_DIR: "../frontend/dist", LASTRO_BRAPI_TOKEN: "" }
const lastro = "cd ../backend && uv run --no-sync"

// Um roteiro só, em ordem: cada passo usa a carteira que o anterior montou, como uma pessoa faria.
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: "http://localhost:8020", locale: "pt-BR", timezoneId: "America/Sao_Paulo", trace: "retain-on-failure", viewport: { width: 1280, height: 900 } },
  webServer: {
    command: `${lastro} python tests/seed_e2e.py ../frontend/e2e/.arquivos && (uv run --no-sync lastro worker --queue-only & exec uv run --no-sync lastro serve --port 8020)`,
    env, url: "http://localhost:8020/api/health", timeout: 90_000, gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
  },
})
