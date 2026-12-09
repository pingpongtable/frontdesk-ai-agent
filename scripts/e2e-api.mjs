// Starts the API for end-to-end tests: a fresh SQLite database built by the Alembic
// migrations, offline (deterministic) models, and CORS for the e2e dev servers.
// Used by playwright.config.ts; run it directly to debug: node scripts/e2e-api.mjs
import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(import.meta.url), "../..");
const api = join(root, "apps", "api");
const work = join(tmpdir(), "iaa-e2e");
rmSync(work, { recursive: true, force: true });
mkdirSync(work, { recursive: true });

const port = process.env.E2E_API_PORT ?? "8766";
const env = {
  ...process.env,
  DATABASE_URL: `sqlite+aiosqlite:///${join(work, "e2e.db").replaceAll("\\", "/")}`,
  MODEL_MODE: "offline",
  JWT_SECRET: "e2e-only-secret-not-for-production-0123456789",
  UPLOAD_DIR: join(work, "uploads"),
  CORS_ORIGINS: JSON.stringify(["http://localhost:5273", "http://localhost:5274"]),
  APP_ENV: "test",
};

// Prefer a uv on PATH; fall back to `python -m uv` (pip-installed uv on Windows).
const hasUv = spawnSync("uv", ["--version"], { shell: true }).status === 0;
const uv = hasUv ? ["uv"] : [process.platform === "win32" ? "python" : "python3", "-m", "uv"];
const run = (args, opts = {}) => spawn(uv[0], [...uv.slice(1), ...args], { cwd: api, env, stdio: "inherit", shell: process.platform === "win32", ...opts });

const migrate = spawnSync(uv[0], [...uv.slice(1), "run", "alembic", "upgrade", "head"], { cwd: api, env, stdio: "inherit", shell: process.platform === "win32" });
if (migrate.status !== 0) process.exit(migrate.status ?? 1);

const server = run(["run", "uvicorn", "app.main:app", "--port", port]);
const stop = () => server.kill();
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
server.on("exit", (code) => process.exit(code ?? 0));
