# Interactive AI Agent

An open-source, self-hosted AI customer-service agent for a single business. Customers chat
through an embeddable **widget**; the agent answers from the business's **knowledge base**,
explains products and prices, and books, reschedules or cancels **appointments**. Staff use
the **admin** app to watch the inbox, take over conversations, manage the catalogue,
schedules and knowledge base, tune the bot, and track token usage and cost.

> Status: scaffold. The API exposes `/health`, the database schema and first migration exist,
> and the admin and widget apps are placeholders. Features land incrementally.

## Stack

| Area | Tech |
| --- | --- |
| API | Python 3.12, FastAPI, Pydantic AI, SQLModel (SQLAlchemy 2.0 async + asyncpg), Alembic, Redis, pydantic-settings |
| Models | Any model on [OpenRouter](https://openrouter.ai), primary + ordered fallbacks |
| Database | PostgreSQL 16 with pgvector (embeddings for the knowledge base) |
| Admin / widget | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query |
| Tests | pytest + pytest-asyncio + httpx, Vitest + Testing Library, Playwright (stub) |
| Tooling | uv, pnpm workspaces, ruff, mypy, ESLint, tsc, GitHub Actions |

## Layout

```
apps/
  api/        FastAPI service: app/{agent,routers,models,services,workers}, alembic/, tests/
  admin/      staff console (inbox, appointments, schedules, products, KB, usage, settings, accounts)
  widget/     customer chat page
packages/
  ui/         shared React components + brand palette (Tailwind theme tokens)
  sdk/        API client (placeholder for an OpenAPI-generated client)
evals/        agent evaluation harness; seed/ holds the demo data
infra/        docker-compose.yml (postgres + pgvector, redis, api)
e2e/          Playwright tests
scripts/      cross-platform helpers (seed)
```

Brand palette (`packages/ui/src/theme.css`): **burgundy** primary (actions, sidebar, chat),
**emerald** success/online, **plum** tags, **true red** errors — available as Tailwind
utilities such as `bg-primary`, `bg-sidebar`, `text-success`, `bg-tag`, `text-danger`.

## Run it locally

Prerequisites: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you), Node 20+,
pnpm, and Docker for Postgres and Redis.

```bash
cp .env.example .env            # then set JWT_SECRET and OPENROUTER_API_KEY
make install                    # uv sync + pnpm install
make up                         # postgres + redis in Docker
make migrate                    # alembic upgrade head
make dev-api                    # http://localhost:8000  (docs at /docs)
make dev-admin                  # http://localhost:5173
make dev-widget                 # http://localhost:5174
```

Without `make` (e.g. Windows PowerShell):

```powershell
cd apps/api; uv sync; uv run alembic upgrade head; uv run uvicorn app.main:app --reload
pnpm install; pnpm dev:admin    # and in another terminal: pnpm dev:widget
docker compose -f infra/docker-compose.yml up -d postgres redis
```

Or run the whole backend in Docker: `docker compose -f infra/docker-compose.yml up --build`.

## Tests and checks

```bash
make test        # pytest (api) + vitest (admin, widget)
make lint        # ruff + eslint
make typecheck   # mypy + tsc
pnpm e2e         # Playwright (start the apps first; `pnpm exec playwright install chromium` once)
```

The API tests need no database: model tests run on in-memory SQLite and the agent test uses
Pydantic AI's `TestModel`, so no API key is needed. CI (`.github/workflows/ci.yml`) runs all of
the above plus an offline render of the Alembic migration.

## Demo seed data

`evals/seed/` contains fixtures for **Prominence Hospital**, a fictional private hospital in
Singapore: staff accounts, health-screening packages and add-ons (SGD prices, preparation
instructions), clinics, doctors and the languages they speak, weekly schedules, FAQ documents
(packages, MediSave, MediShield Life, Integrated Shield Plans, CHAS, international patients),
sample customers, chats in English, Mandarin, Malay, Tamil and Bahasa Indonesia, appointments
in every status, complaint tickets, follow-ups and rules for usage history. Everything is
invented; scheme summaries are simplified for demo use only.

The data is entered by an automated test suite, `apps/api/tests/seed/` (pytest marker
`seed`), which goes **through the real HTTP API and chat endpoints** rather than writing to the
database, so seeding doubles as an end-to-end check. It is excluded from `make test`.
With the API running:

```bash
make seed                  # macOS / Linux  (or ./scripts/seed.sh)
./scripts/seed.ps1         # Windows PowerShell
```

Set `SEED_API_URL` to target another server and `SEED_STAFF_PASSWORD` to choose the staff
password (otherwise one is generated and printed). Endpoints that are not built yet are
reported as skipped with a `TODO:` message, and steps that depend on them skip too; the suite
fills in as features are built. Chat replay calls the configured model, so it uses tokens.
`apps/api/tests/test_seed_fixtures.py` checks the fixtures' cross-references in the normal suite.

## License

[MIT](LICENSE) © 2026 Pong
