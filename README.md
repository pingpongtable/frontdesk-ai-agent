# Frontdesk AI Agent

An open-source, self-hosted AI front desk for a single business, such as a clinic or screening
centre. Customers chat in an embeddable **widget**; the agent answers from the business's
**knowledge base** with sources, explains packages and prices, and books, reschedules or cancels
**appointments**. Staff use the **admin** console to watch every chat, take over, manage the
catalogue, schedules and knowledge base, tune the bot, and track tokens and cost.

It pairs two kinds of model through [OpenRouter](https://openrouter.ai):
**Jev** (`typesafe/jev-1.13`) makes fast, typed decisions (intent, language, medical or
emergency, prompt injection, "is this answer supported by the sources?"), and an **LLM**
(Claude Haiku by default, with fallbacks) writes the replies and calls the booking tools.

> [!IMPORTANT]
> **This is a demo.** It is set up for **Prominence Hospital**, a *fictional* health-screening
> centre in Singapore with an assistant called **Jane Doe**. The hospital, doctors, packages, prices,
> patients and chats are invented, and the insurance and scheme summaries are simplified. It is
> not a real hospital, and the assistant does not give medical advice.

<p align="center">
  <img src="docs/images/widget-booking.gif" alt="Booking a health screening in the chat widget: a question answered with sources, then package, time, patient details, add-ons and confirmation" width="380">
</p>
<p align="center"><em>A real chat with live models: a fact-checked answer with sources, then a booking from package to confirmation.</em></p>

## Highlights

- **Answers with sources, fact-checked.** Knowledge answers must cite passages from the hospital's
  own guides; Jev checks every claim against them. Unsupported answers are retried once, then the
  assistant says it is not sure and hands the chat to a person.
- **No diagnosis.** Medical questions and emergencies get a fixed reply (call 995 or go to A&E, a
  doctor must check), with buttons to book a GP consult or talk to a person.
- **Books in the chat.** Packages, live slots, a 10-minute hold, a patient details form, suitable
  add-ons, a summary, and booking only after an explicit confirm.
- **Five languages.** English, Chinese, Malay, Tamil and Indonesian, detected per message.
- **Complaints become tickets** and hand off to staff; "Talk to a person" is always one click away.
- **PDPA-minded.** Consent before chatting, ID numbers masked before storage and models, patient
  erasure.
- **Model router.** Primary model plus ordered fallbacks on errors, rate limits, timeouts or a
  spent monthly budget. Every call is logged with tokens, cost and latency.
- **Runs offline.** `MODEL_MODE=offline` swaps every model for deterministic stand-ins, so tests,
  CI and demos need no API key.

## How the agent works

```mermaid
flowchart TD
    M(["Customer message"]) --> P["Mask ID numbers · save contact details"]
    P --> T{{"Jev triage on OpenRouter<br/>intent · language · medical · emergency · injection"}}
    P -. "in parallel" .-> RAG["Embed question → top-k knowledge-base passages<br/>+ package catalogue"]
    T -- "medical / emergency" --> MED["Fixed safety reply<br/>995 / A&E · no diagnosis · book a consult"]
    T -- "injection" --> INJ["Fixed scope reply"]
    T -- "asks for a person" --> HO["Hand off to staff"]
    T -- "knowledge · booking · complaint · small talk" --> SK["Skill agent on the LLM<br/>Claude Haiku → GPT-4o mini → Gemini Flash Lite"]
    RAG --> SK
    SK -- "knowledge answer + SOURCES" --> GR{{"Jev fact-check<br/>every claim supported?"}}
    GR -- "yes" --> OUT(["Reply with sources and cards,<br/>streamed to the widget"])
    GR -- "no: retry once, then" --> NS["'Not sure' + hand off"]
    SK -- "booking / complaint / small talk" --> OUT
```

1. **Triage (Jev).** Jev isn't a chat model: the API sends it the recent conversation as a
   `state` and six typed questions in one call to OpenRouter's decisions endpoint (about 0.6 s).
   It returns a choice with probabilities for each (intent, language, medical advice, emergency,
   injection) and a frustration score. If Jev is unavailable, a small LLM answers the same typed
   schema, and keyword rules in all five languages are the last safety net.
2. **Guardrails first.** Medical, emergency and injection messages never reach the LLM: they get
   fixed, translated replies.
3. **Skills (LLM).** Everything else goes to one of four small Pydantic AI agents (knowledge,
   booking, complaint, small talk), each with its own instructions and only the tools it needs.
   The model router tries the primary model and walks the fallbacks.
4. **Fact-check (Jev).** Knowledge answers cite labelled passages; Jev judges whether the answer
   is supported, and the probability must clear the hand-off threshold set in the admin.
5. **Persist and stream.** The reply is stored with its sources, cards, model, tokens and latency,
   then streamed to the widget over server-sent events.

The full walkthrough, with the Jev request format, the fallback chains, the booking engine and
the data model, is in **[docs/TECHNICAL.md](docs/TECHNICAL.md)**.

## Screenshots

### Chat widget

| Consent and language | Answer with sources | No-diagnosis guardrail |
| :---: | :---: | :---: |
| <img src="docs/images/widget-consent.png" width="260" alt="PDPA consent and language choice"> | <img src="docs/images/widget-answer-sources.png" width="260" alt="Price and fasting answer citing the price list and package fine print"> | <img src="docs/images/widget-medical-guardrail.png" width="260" alt="Chest pain question answered with call 995 or go to A&E, with buttons to book a GP consult or talk to a person"> |

| Patient details | Suggested add-ons | Booked |
| :---: | :---: | :---: |
| <img src="docs/images/widget-details.png" width="260" alt="Patient details form during a held booking"> | <img src="docs/images/widget-addons.png" width="260" alt="Optional add-ons suited to the package and patient"> | <img src="docs/images/widget-booked.png" width="260" alt="Booking confirmed with reference and preparation instructions"> |

Replies follow the customer's language: <a href="docs/images/widget-multilingual.png">a question in Chinese</a>.

### Admin console

**Inbox:** every chat, the model, latency, tokens and intent under each bot reply, and one-click take-over.
![Inbox with a booking conversation open](docs/images/admin-inbox.png)

| Models and budget (Jev + reply models) | Usage and cost |
| :---: | :---: |
| ![Models and budget page](docs/images/admin-models.png) | ![Usage page](docs/images/admin-usage.png) |

| Knowledge base | Appointments |
| :---: | :---: |
| ![Knowledge base page](docs/images/admin-knowledge-base.png) | ![Appointments page](docs/images/admin-appointments.png) |

<details>
<summary>More admin screens</summary>

| Schedule | Packages and add-ons |
| :---: | :---: |
| ![Schedule](docs/images/admin-schedule.png) | ![Packages](docs/images/admin-packages.png) |

| Tickets | Patients |
| :---: | :---: |
| ![Tickets](docs/images/admin-tickets.png) | ![Patients](docs/images/admin-patients.png) |

| Chat widget settings | Sign-in |
| :---: | :---: |
| ![Chat widget settings](docs/images/admin-chat-widget.png) | ![Sign-in](docs/images/admin-signin.png) |

</details>

Screenshots and the GIF were taken from a local copy running the fictional seed data with live
models (`MODEL_MODE=live`).

## Stack

| Area | Tech |
| --- | --- |
| API | Python 3.12, FastAPI, Pydantic AI, SQLModel (SQLAlchemy 2.0 async + asyncpg), Alembic, Redis, pydantic-settings |
| Models | [OpenRouter](https://openrouter.ai): Jev `typesafe/jev-1.13` for decisions; any chat model for replies (default `anthropic/claude-haiku-5.5`, fallbacks `openai/gpt-4o-mini`, `google/gemini-2.5-flash-lite`); `openai/text-embedding-3-small` |
| Database | PostgreSQL 16 with pgvector |
| Admin / widget | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, TanStack Query |
| Tests | pytest + httpx, Vitest + Testing Library, Playwright, a 29-case eval set |
| Tooling | uv, pnpm workspaces, ruff, mypy, ESLint, tsc, GitHub Actions |

## Layout

```
apps/
  api/        FastAPI service: app/{agent,routers,models,services}, alembic/, tests/
  admin/      staff console
  widget/     customer chat
packages/
  ui/         shared React components and brand palette
  sdk/        API client (placeholder)
evals/        eval cases; seed/ holds the fictional demo data
docs/         technical documentation, deployment checklist, screenshots
e2e/          Playwright tests
scripts/      seed helpers (bash, PowerShell)
```

## Quick start

Prerequisites: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12), Node 20+, pnpm, Docker.

```bash
cp .env.example .env            # set JWT_SECRET; MODEL_MODE=offline needs no API key
make install                    # uv sync + pnpm install
make up                         # Postgres (pgvector) + Redis in Docker
make migrate                    # alembic upgrade head
make dev-api                    # http://localhost:8000  (API docs at /docs)
make dev-admin                  # http://localhost:5173
make dev-widget                 # http://localhost:5174
make seed                       # load the fictional Prominence Hospital data through the API
```

Windows PowerShell (no `make`), each long-running command in its own terminal:

```powershell
copy .env.example .env
docker compose up -d
cd apps/api; python -m uv sync; python -m uv run alembic upgrade head
python -m uv run uvicorn app.main:app --reload
pnpm install; pnpm dev:admin
pnpm dev:widget
./scripts/seed.ps1
```

The seed creates the demo staff accounts listed in `evals/seed/accounts.yaml`; their password is
`SEED_STAFF_PASSWORD` or one generated and printed by the seed run (it is never stored in the
repo). For real answers set `MODEL_MODE=live` and `OPENROUTER_API_KEY`, restart the API and press
**Re-index all** on the Knowledge base page (offline and live embeddings can't be mixed).

All settings are listed in the [configuration reference](docs/TECHNICAL.md#16-configuration-reference).

## Tests and evals

```bash
make test        # pytest (API, SQLite, offline models) + vitest (admin, widget)
make lint        # ruff + eslint
make typecheck   # mypy + tsc
pnpm e2e         # Playwright: starts an offline API and both apps itself
make seed-check  # the seed suite against a throwaway in-process API
cd apps/api && uv run python evals_runner.py --api http://localhost:8000   # 29 live evals
```

The evals check the agent's decisions on a deliberately tricky knowledge base: superseded price
lists, policy exceptions, insurance edge cases, guides only in Chinese or Malay, unanswerable
questions, diagnosis requests, complaints and prompt injection. See [evals/README.md](evals/README.md).

## Deployment

The API ships as a Docker image ([apps/api/Dockerfile](apps/api/Dockerfile)) that migrates the
database and starts uvicorn; the admin and widget are static Vite builds. The planned setup
(Oracle Cloud VM with Dokploy, Cloudflare Pages, R2 backups) and the go-live tasks are in
[docs/DEPLOYMENT_CHECKLIST.md](docs/DEPLOYMENT_CHECKLIST.md) and
[docs/TECHNICAL.md](docs/TECHNICAL.md#18-deployment).

## Status

Working end to end: chat with sources and guardrails, booking in chat, complaints and hand-off,
five languages, the full admin. Not built yet: sending follow-up messages (email/SMS), Singpass
Myinfo, payments, web search.

## License

[MIT](LICENSE) © 2026 Pong
