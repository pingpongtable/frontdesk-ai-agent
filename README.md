# Interactive AI Agent

An open-source, self-hosted AI customer-service agent for a single business. Customers chat
through an embeddable **widget**; the agent answers from the business's **knowledge base**,
explains products and prices, and books, reschedules or cancels **appointments**. Staff use
the **admin** app to watch the inbox, take over conversations, manage the catalogue,
schedules and knowledge base, tune the bot, and track token usage and cost.

> Status: the chat loop, the chat widget (in 5 languages) and the staff admin work end to
> end against the API. Not built yet: sending follow-up messages (email/SMS), Singpass,
> payments, web search. See [docs/DEPLOYMENT_CHECKLIST.md](docs/DEPLOYMENT_CHECKLIST.md)
> for what's needed to go live.

## Admin

Staff sign in with a role (owner, admin, agent). Sections: **Inbox** (live and past chats,
filters, sources behind every answer, take over / hand back), **Appointments** (list, staff
booking, reschedule, cancel, completed / no-show, booked in chat or by staff),
**Schedule** (week capacity grid, clinics and opening hours, doctors, weekly hours,
holidays and leave, slot generation), **Packages** and add-ons, **Tickets**,
**Follow-ups**, **Patients** (tags, notes, history, PDPA erasure), **Knowledge base**
(files, images, text, URLs, indexing status, test a question), **Usage** (tokens and cost
by day, model and conversation, budget and alerts), **Models & budget**, **Chat widget**
settings, and **Team & account**. Agents only see the day-to-day sections.

## How a chat turn works

```
customer message ─► triage (Jev on OpenRouter → small-LLM fallback → keyword rules)
   │                 intent · language · medical/emergency · frustration · injection
   ├─ medical / emergency ─► fixed reply: no diagnosis, call 995 / A&E, book a consult
   ├─ injection ─────────► scope reply        ├─ "a person, please" ─► handoff
   └─ skill (Pydantic AI agent with only its own tools), via the model router:
        knowledge  RAG over kb_chunks (pgvector), must cite sources, else "not sure"
        booking    packages · slots · 10-min hold · book only after explicit confirm
        complaint  empathetic reply · opens a ticket · hands off to staff
        small talk
   ─► grounding check on knowledge answers (retry once, then hand off)
   ─► reply streamed to the widget (SSE) and stored with sources, model, tokens, latency
```

The model router tries the primary model (default Claude Haiku) and then the agent config's
ordered fallbacks; it moves on when the monthly token budget is spent (primary only), on rate
limits, provider errors and timeouts, and records every call in `usage_events` with its cost.

`MODEL_MODE=offline` swaps every model (chat, triage, grounding, embeddings) for deterministic
local stand-ins, so tests, CI and the seed run need no API key. Set `MODEL_MODE=live` and
`OPENROUTER_API_KEY` for real answers.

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

Windows PowerShell (no `make`), from the repo folder, each long-running command in its own
terminal:

```powershell
copy .env.example .env                       # then set JWT_SECRET and OPENROUTER_API_KEY
docker compose up -d                         # Postgres (pgvector) + Redis
cd apps/api; python -m uv sync; python -m uv run alembic upgrade head
python -m uv run uvicorn app.main:app --reload   # API on http://localhost:8000
pnpm install; pnpm dev:admin                 # admin on http://localhost:5173
pnpm dev:widget                              # chat widget on http://localhost:5174
```

`docker compose` reads `compose.yaml` in the repo root. Plain `docker compose up -d` starts
Postgres and Redis only; `docker compose --profile full up -d --build` also runs the API in a
container on port 8000. On first start Postgres also creates an `agent_test` database for
the Postgres tests (they drop its tables, so they never touch `agent`).

`MODEL_MODE=offline` runs without paid model calls (deterministic stand-ins). Switch to
`MODEL_MODE=live` once your OpenRouter account has credits, then use **Re-index all** on the
Knowledge base page: offline and live embeddings can't be mixed.

Run the API tests against Postgres too:

```powershell
$env:TEST_POSTGRES_URL = "postgresql+asyncpg://agent:agent@localhost:5432/agent_test"
$env:TEST_ALL_ON_POSTGRES = "1"; cd apps/api; python -m uv run pytest
```

## Tests and checks

```bash
make test        # pytest (api) + vitest (admin, widget)
make lint        # ruff + eslint
make typecheck   # mypy + tsc
pnpm e2e         # Playwright: starts the API (offline, fresh SQLite) and both apps itself
                 # (install the browser once: pnpm exec playwright install chromium)
```

The end-to-end suite (`e2e/`) covers sign-in, a knowledge-base entry that the bot then
answers from, creating a package and slots and booking it in the chat, and taking over a
chat. The API tests need no database or key: they run on SQLite with scripted or offline models.
Postgres-only tests (pgvector search, concurrent booking) are marked `postgres` and run when
`TEST_POSTGRES_URL` points at an empty database. CI (`.github/workflows/ci.yml`) runs all of
the above plus an offline render of the Alembic migration.

## Evals

`evals/cases/knowledge.yaml` holds 29 cases that check the agent's decisions on a deliberately
tricky demo knowledge base (superseded prices, policy exceptions, insurance edge cases, guides in
Chinese and Malay, unanswerable questions, diagnosis requests, complaints). Run them live with
`cd apps/api; uv run python evals_runner.py --api http://localhost:8000`; CI runs the
model-free ones. See [evals/README.md](evals/README.md).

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
password (otherwise one is generated and printed). `SEED_API_URL=inprocess` (or
`make seed-check`) runs the whole suite against a throwaway in-process API with offline
models; CI does this on every push. Endpoints that are not built yet are
reported as skipped with a `TODO:` message, and steps that depend on them skip too; the suite
fills in as features are built. Chat replay calls the configured model, so it uses tokens.
`apps/api/tests/test_seed_fixtures.py` checks the fixtures' cross-references in the normal suite.

## License

[MIT](LICENSE) © 2026 Pong
