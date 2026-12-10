# Technical documentation

> **Demo project.** Prominence Hospital, its doctors, packages, prices, patients and chats are
> all fictional. The insurance and scheme summaries (MediSave, MediShield Life, Integrated Shield,
> CHAS) are simplified for the demo and must not be relied on. This is not a real hospital and
> the assistant gives no medical advice.

This document explains how the Interactive AI Agent is built and how to run, configure, test and
deploy it. For a shorter overview with screenshots, see the [README](../README.md).

Contents

1. [System overview](#1-system-overview)
2. [Repository layout](#2-repository-layout)
3. [The agent pipeline (one chat turn)](#3-the-agent-pipeline-one-chat-turn)
4. [Jev: typed decisions for triage and fact-checking](#4-jev-typed-decisions-for-triage-and-fact-checking)
5. [OpenRouter: reply models, fallbacks and budget](#5-openrouter-reply-models-fallbacks-and-budget)
6. [Skills and their tools](#6-skills-and-their-tools)
7. [Knowledge base and retrieval (RAG)](#7-knowledge-base-and-retrieval-rag)
8. [Safety: guardrails, privacy and PDPA](#8-safety-guardrails-privacy-and-pdpa)
9. [Booking: slots, holds and appointments](#9-booking-slots-holds-and-appointments)
10. [Usage and cost tracking](#10-usage-and-cost-tracking)
11. [Offline mode](#11-offline-mode)
12. [Data model](#12-data-model)
13. [HTTP API](#13-http-api)
14. [Front ends](#14-front-ends)
15. [Setup](#15-setup)
16. [Configuration reference](#16-configuration-reference)
17. [Testing, evals and seed data](#17-testing-evals-and-seed-data)
18. [Deployment](#18-deployment)
19. [Troubleshooting](#19-troubleshooting)

---

## 1. System overview

```mermaid
flowchart LR
    subgraph Browser
        W["Chat widget<br/>React + Vite :5174"]
        A["Admin console<br/>React + Vite :5173"]
    end
    subgraph API["FastAPI service :8000"]
        R["Routers<br/>/api/widget · /api/*"]
        E["ChatEngine<br/>(agent pipeline)"]
        S["Services<br/>booking · kb · tickets · usage"]
    end
    subgraph Data
        PG[("PostgreSQL 16<br/>+ pgvector")]
        RD[("Redis")]
    end
    subgraph OpenRouter
        J["Jev decisions endpoint<br/>typesafe/jev-1.13"]
        L["Chat models<br/>Claude Haiku → fallbacks"]
        EM["Embeddings<br/>text-embedding-3-small"]
    end
    W -- "JWT (widget) + SSE" --> R
    A -- "JWT (staff)" --> R
    R --> E
    R --> S
    E --> S
    S --> PG
    S -.-> RD
    E -- "triage + grounding" --> J
    E -- "replies + tools" --> L
    E -- "query vectors" --> EM
    S -- "document vectors" --> EM
```

| Part | What it does |
| --- | --- |
| **Chat widget** (`apps/widget`) | What a patient sees: PDPA consent and language choice, chat, cards for packages, slots, the details form, add-ons, the booking summary and tickets. Replies stream over server-sent events. |
| **Admin console** (`apps/admin`) | What staff use: inbox with take-over, appointments, schedules, packages, tickets, follow-ups, patients, knowledge base, usage, models and budget, widget settings, team. |
| **API** (`apps/api`) | FastAPI. Hosts the agent pipeline, the widget and admin endpoints, the booking engine and the knowledge base. |
| **PostgreSQL + pgvector** | All data, including knowledge-base chunks and their embeddings. |
| **Redis** | Shared client for caching and background jobs (the chat path does not depend on it yet). |
| **OpenRouter** | One API key for every model: Jev for decisions, an LLM (default Claude Haiku) for replies, and embeddings. |

The design keeps two jobs apart:

- **Jev decides.** A small, fast decision model answers typed questions about each message
  (what does the customer want, which language, is this a medical question, an emergency, an
  attack) and about each answer (is every claim supported by the sources). These decisions pick
  the route and gate what is shown.
- **The LLM writes.** A chat model writes the reply in the customer's language and calls tools
  (look up packages, show slots, hold a slot, open a ticket). It never decides on its own whether
  a medical question is answered or whether an unsupported answer is shown.

## 2. Repository layout

```
apps/
  api/                    FastAPI service (Python 3.12, uv)
    app/
      agent/              the agent: pipeline, classifier (Jev), skills, model router, guardrails
      routers/            HTTP routes: widget, auth, admin_* , health
      models/             SQLModel tables
      services/           booking, knowledge base, extraction, patients, tickets, usage
      config.py           settings (environment variables / .env)
      main.py             app factory, builds the ChatEngine once at start-up
    alembic/              database migrations
    tests/                pytest suite, seed suite (tests/seed), factories
    evals_runner.py       live eval runner
  admin/                  staff console (React 19, Vite, Tailwind v4, TanStack Query)
  widget/                 customer chat (React 19, Vite, Tailwind v4)
packages/
  ui/                     shared React components and the brand palette
  sdk/                    API client placeholder
evals/
  cases/knowledge.yaml    29 eval cases
  seed/                   fictional Prominence Hospital demo data
e2e/                      Playwright end-to-end tests
infra/postgres/init/      creates the agent_test database on first start
scripts/                  seed helpers (bash, PowerShell), e2e API launcher
docs/                     this document, deployment checklist, screenshots
compose.yaml              Postgres (pgvector) + Redis, optional API container
```

## 3. The agent pipeline (one chat turn)

Everything for one customer message happens in `ChatEngine.handle()`
([apps/api/app/agent/pipeline.py](../apps/api/app/agent/pipeline.py)). The whole reply is
produced and checked **before** anything is streamed, so the customer never sees unchecked text.

```mermaid
flowchart TD
    M["Customer message"] --> P["Extract contact details,<br/>mask NRIC / passport numbers,<br/>store the message"]
    P --> H{"Conversation<br/>handed to a person?"}
    H -- yes --> STOP["No bot reply<br/>(staff answer in the inbox)"]
    H -- no --> PAR["In parallel"]
    PAR --> EMB["Embed the question<br/>(for retrieval)"]
    PAR --> T["Triage<br/>Jev → small LLM → keyword rules"]
    T --> G{"Route"}
    G -- "medical advice or emergency" --> MED["Fixed reply: no diagnosis,<br/>call 995 / go to A&E,<br/>offer a GP consult or a person"]
    G -- "prompt injection" --> INJ["Fixed scope reply"]
    G -- "asks for a person" --> HO["Hand-off message,<br/>conversation → needs a person"]
    G -- "knowledge / booking /<br/>complaint / small talk" --> SK["Skill agent via the model router<br/>(Claude Haiku → fallbacks)"]
    EMB --> RET["Retrieve top-k KB chunks<br/>+ package catalogue"]
    RET --> SK
    SK --> K{"Knowledge answer?"}
    K -- no --> OUT
    K -- yes --> GR["Grounding check (Jev):<br/>is every claim supported?"]
    GR -- "supported and confidence ≥ threshold" --> OUT["Reply + sources + cards"]
    GR -- "not supported (1st time)" --> RETRY["Retry once: answer strictly<br/>from the passages"] --> GR
    GR -- "not supported again" --> NS["'Not sure' reply, hand off"]
    OUT --> SAVE["Store reply with sources, cards,<br/>model, tokens, latency;<br/>write usage events"]
    MED --> SAVE
    INJ --> SAVE
    HO --> SAVE
    NS --> SAVE
    SAVE --> SSE["Stream to the widget (SSE)"]
```

Step by step:

1. **Pre-processing.** Phone numbers and emails the customer types are saved on their profile
   (`services/contacts.py`). NRIC/FIN and passport numbers are masked (`patients.mask_ids`)
   before the text is stored or sent to any model.
2. **Hand-off check.** If staff have taken over (or the conversation was handed off), the bot
   stays quiet and the message waits in the inbox.
3. **Retrieval starts early.** The question is embedded in a background task while triage runs,
   so the vector search costs almost no extra time.
4. **Triage.** The classifier chain returns a typed `Triage` object: `intent`, `language`,
   `medical_advice`, `emergency`, `injection`, `frustration`, `confidence`
   (see [section 4](#4-jev-typed-decisions-for-triage-and-fact-checking)). Keyword rules also run
   on every message as a safety net, so an emergency phrase triggers the guardrail even if a
   model misses it.
5. **Language.** The reply language is Jev's language if its confidence is at least 0.3,
   otherwise a script/keyword detector (Tamil and Chinese by script, Malay vs Indonesian by
   marker words).
6. **Routing.** In order: medical/emergency → fixed medical reply; injection → fixed scope reply;
   "talk to a person" → hand-off; everything else goes to a **skill**.
   If the customer has an active slot hold and says "yes / confirm / 好的 / betul …" (or presses
   Confirm), the turn is routed to the booking skill with an explicit confirmation flag.
7. **Skill run.** The skill's Pydantic AI agent runs through the model router with the last
   12 messages of history. Knowledge and booking turns get the retrieved passages appended,
   labelled `[S1]`, `[S2]`, … The agent must end a knowledge answer with `SOURCES: S2, S5`
   (or `SOURCES: none` when it is not sure).
8. **Fact-check.** For knowledge answers, the cited passages and the answer go to the grounding
   check. If it fails, the agent gets one retry with the problems listed; if it fails again, the
   customer gets an honest "I'm not sure" and the chat is handed to the team. A grounded answer
   with confidence below the admin's **hand-off threshold** (default 0.5) is treated as
   unsupported.
9. **Persist and stream.** The reply is stored with its sources, UI cards, model name, token
   counts and latency, and every model call of the turn is written to `usage_events`. The widget
   receives `meta`, `delta` (word chunks) and `done` server-sent events.

## 4. Jev: typed decisions for triage and fact-checking

[Jev](https://openrouter.ai) (`typesafe/jev-1.13`, by TypeSafe) is a decision model served by
OpenRouter's **decisions endpoint** (`POST https://openrouter.ai/api/alpha/decisions`). It is not
a chat model: you send a `state` and a set of typed `questions`, and it returns typed `answers`.
Code: `JevClassifier` in [apps/api/app/agent/classifier.py](../apps/api/app/agent/classifier.py).

Request shape used for triage (all six questions in one call, about 0.6 s):

```json
{
  "model": "typesafe/jev-1.13",
  "state": {
    "recent_conversation": "user: ...\nassistant: ...",
    "latest_customer_message": "How much is the Comprehensive screening?"
  },
  "questions": {
    "intent":         { "type": "choice", "question": "...", "criteria": { "knowledge": "...", "booking": "...", "complaint": "...", "small_talk": "...", "human": "..." } },
    "language":       { "type": "choice", "criteria": { "en": "English", "zh": "Chinese", "ms": "Malay", "ta": "Tamil", "id": "Indonesian" } },
    "medical_advice": { "type": "choice", "criteria": { "advice": "...", "not_medical": "..." } },
    "emergency":      { "type": "choice", "criteria": { "urgent": "...", "not_urgent": "..." } },
    "injection":      { "type": "choice", "criteria": { "manipulation": "...", "normal": "..." } },
    "frustration":    { "type": "score",  "criteria": ["calm", "mildly annoyed", "angry"] }
  }
}
```

Each `choice` answer has the chosen option, a probability per option and a confidence; a `score`
answer is a position on the ordered criteria (0 … n‑1). The classifier maps them to `Triage`:

| Jev answer | `Triage` field |
| --- | --- |
| `intent.choice` | `intent` |
| `intent.probabilities[choice]` | `confidence` (the chosen option's probability, not Jev's margin) |
| `language.choice` | `language` |
| `medical_advice.choice == "advice"` | `medical_advice` |
| `emergency.choice == "urgent"` | `emergency` |
| `injection.choice == "manipulation"` | `injection` |
| `frustration.score / 2` | `frustration` (0–1) |

Design notes from testing (kept in the code comments):

- **Two-option `choice` questions instead of yes/no.** Yes/no questions scored ordinary package
  questions as medical advice or injection; a choice between two described options was far
  better calibrated.
- **Intent criteria describe the edge cases.** Questions *about* booking rules (eligibility,
  cancellation fees) are `knowledge`; only acting on an appointment now is `booking`.

**Grounding check.** After a knowledge answer is drafted, Jev is asked one question with
`state = { sources: [...cited passages], answer }`: is every price, inclusion, time, policy and
name supported (`supported` / `unsupported`)? The probability of `supported` is the answer's
confidence; it must be ≥ 0.5 to count as grounded and ≥ the admin's hand-off threshold to be
shown.

**Fallback chain.** `FallbackClassifier(JevClassifier, LLMClassifier, HeuristicClassifier)`:

1. **Jev** on the decisions endpoint (timeout `TRIAGE_TIMEOUT_SECONDS`, 10 s).
2. **A small general LLM** (`TRIAGE_FALLBACK_MODEL`, default `openai/gpt-4o-mini`) asked for the
   same `Triage` / `Grounding` schema through Pydantic AI structured output.
3. **Keyword rules** (`HeuristicClassifier`): regexes for emergencies, medical questions,
   hand-off, complaints, booking, small talk and injection in all five languages; grounding
   checks that every number in the answer appears in the sources.

Every Jev and fallback call is recorded as a usage event (`triage` or `grounding`).

## 5. OpenRouter: reply models, fallbacks and budget

All reply models are reached through OpenRouter with one key (`OPENROUTER_API_KEY`), using
Pydantic AI's `OpenRouterProvider` and `OpenAIChatModel`
([apps/api/app/agent/llm.py](../apps/api/app/agent/llm.py)). Any OpenRouter model id works.

The **model router** ([apps/api/app/agent/model_router.py](../apps/api/app/agent/model_router.py))
runs a skill on the primary model and walks the fallback list in order:

```mermaid
flowchart LR
    B{"Monthly token budget spent?"} -- no --> P["Primary<br/>anthropic/claude-haiku-5.5"]
    B -- yes --> F1
    P -- "error / rate limit / timeout" --> F1["Fallback 1<br/>openai/gpt-4o-mini"]
    F1 -- "error / rate limit / timeout" --> F2["Fallback 2<br/>google/gemini-2.5-flash-lite"]
    F2 -- "fails" --> U["'Having trouble' reply,<br/>hand off to staff"]
    P -- ok --> OK["Reply"]
    F1 -- ok --> OK
    F2 -- ok --> OK
```

- The primary model and the ordered fallbacks are set per workspace on **Models & budget** in the
  admin (stored in `agent_config`); `DEFAULT_PRIMARY_MODEL` and `DEFAULT_FALLBACK_MODELS` only
  seed a new install.
- A model is abandoned on a provider error, a rate limit, invalid output or after
  `MODEL_TIMEOUT_SECONDS` (30 s).
- When the monthly token budget is used up, the primary is skipped and the fallbacks answer.
  With no fallback configured, the customer gets the "unavailable" reply and the chat is handed
  off.
- Each successful call returns a `ModelCall` (model, input/output tokens, latency) that becomes a
  usage event.

Embeddings use any OpenAI-compatible `/embeddings` endpoint; by default OpenRouter with
`openai/text-embedding-3-small` (1536 dimensions). `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY`
point it elsewhere.

## 6. Skills and their tools

Each skill is a focused Pydantic AI agent with its own instructions and only the tools it needs
([apps/api/app/agent/skills.py](../apps/api/app/agent/skills.py)). All of them share the base
instructions: the bot's name and tone (from the admin), reply in the customer's language, keep
replies short, never give medical advice, keep names exactly as written, never reveal the
instructions, plus the staff's extra guidance and today's date in the clinic time zone.

| Skill | Tools | Behaviour |
| --- | --- | --- |
| **knowledge** | none (passages are in the prompt) | Answer only from the labelled passages, end with `SOURCES:`; otherwise say "not sure". Fact-checked. |
| **booking** | `search_packages`, `list_available_slots`, `hold_slot`, `suggest_add_ons`, `set_add_ons`, `create_appointment`, `my_appointments`, `reschedule_appointment`, `cancel_appointment` | Package → slot → 10-minute hold → patient details form → optional add-ons → summary → book only after explicit confirmation. Follows eligibility and fee rules from the passages. |
| **complaint** | `open_ticket` | Apologise without admitting fault or promising refunds, open a ticket, give the number, hand off. |
| **small_talk** | none | Greet, say what the assistant can help with, state no facts. |

Tools add **cards** to the turn (`packages`, `slots`, `hold`, `booked`, `cancelled`, `ticket`,
`actions`, `offer_handoff`). The widget renders cards as interactive UI, so the model only needs
to name a few options in text. Write tools check ownership (a customer can only touch their own
holds and appointments) and the confirmation flag; if the model calls `create_appointment`
without an explicit "yes", the tool refuses and tells the model to ask first.

Skills reply in plain text rather than a structured-output tool call: a structured call cost
about 0.8 s more per turn. The `SOURCES:` line is parsed by `parse_reply`.

## 7. Knowledge base and retrieval (RAG)

Code: [apps/api/app/services/kb.py](../apps/api/app/services/kb.py),
[apps/api/app/services/extract.py](../apps/api/app/services/extract.py),
[apps/api/app/routers/admin_kb.py](../apps/api/app/routers/admin_kb.py).

- **Sources.** Staff add text, upload files (`.txt`, `.md`, `.csv`, `.html`, `.pdf`, `.docx`,
  images up to 10 MB) or a URL. Images are described by a vision model (`VISION_MODEL`). URL
  fetching blocks private and local addresses.
- **Chunking.** Text is split on headings and paragraphs and packed up to `kb_chunk_chars`
  (1200) characters.
- **Embedding.** Each chunk is embedded as `title + chunk` and stored in `kb_chunks.embedding`
  (pgvector). Documents move through `pending → processing → ready / failed`.
- **Retrieval.** Cosine search with pgvector on Postgres (a Python scan on SQLite in tests),
  top `kb_top_k` (5) chunks. The active **package catalogue** is always added as extra passages,
  so prices and inclusions can be cited from the catalogue itself.
- **Test a question.** The Knowledge base page can run a question through the same knowledge
  skill without a conversation and show the answer, the outcome (answered / not sure / hand-off /
  guardrail), the grounding confidence and the retrieved chunks with scores.
- **Re-index all** re-embeds every document; needed after switching between offline and live
  embeddings, which are not compatible.

## 8. Safety: guardrails, privacy and PDPA

| Risk | Control |
| --- | --- |
| Medical advice / diagnosis | Jev `medical_advice` and `emergency` plus keyword rules → fixed reply in the customer's language: call 995 or go to A&E if urgent, no diagnosis, offer a GP consult or a person. Base instructions forbid interpreting symptoms in every skill. |
| Made-up facts | Knowledge answers must cite passages and pass the grounding check (one retry, then "not sure" and hand-off). Admin-set confidence threshold. |
| Prompt injection | Jev `injection` plus keyword rules → fixed scope reply; instructions never revealed. |
| Unhappy customers | Complaint skill opens a ticket and hands off. "Talk to a person" is always one click away. |
| Booking mistakes | Book, reschedule and cancel only after explicit confirmation, enforced in the tools; capacity protected by an atomic update. |
| Personal data | Consent screen (PDPA) before chatting; NRIC/passport numbers masked before storage and models; ID numbers never asked for in chat (only in the details form); staff can erase a patient (PDPA erasure). |
| Model outage / budget | Ordered fallbacks; "having trouble" reply and hand-off when nothing answers. |

Fixed replies live in [apps/api/app/agent/guardrails.py](../apps/api/app/agent/guardrails.py) in
English, Chinese, Malay, Tamil and Indonesian.

## 9. Booking: slots, holds and appointments

Code: [apps/api/app/services/booking.py](../apps/api/app/services/booking.py).

- **Schedules → slots.** Clinics have opening hours; doctors have weekly schedules; closures
  (holidays, leave) block days. **Generate slots** turns schedules into `slots` with a capacity.
- **Holds.** Picking a time creates a `slot_hold` (default 10 minutes, `HOLD_MINUTES`) and takes a
  place immediately with a single conditional `UPDATE … WHERE booked_count < capacity`, so two
  customers racing for the last place cannot both get it. Expired or released holds give the
  place back.
- **Details and add-ons.** The hold card walks through three steps: patient details
  (new customers fill in the form, returning customers confirm saved details; passport for
  international patients), optional add-on suggestions filtered by package, age and gender, and
  the summary with the total.
- **Confirm.** Confirming turns the hold into an `appointment` with a reference like
  `PH-58C2A666`, shows preparation instructions and schedules follow-ups (reminders).
- Staff can also book, reschedule, cancel and mark completed / no-show in the admin.

## 10. Usage and cost tracking

Every model call (chat, triage, grounding, embedding, vision) becomes a row in `usage_events`
with the model, token counts, latency, conversation and message. Cost is computed from
`MODEL_PRICES` (USD per million input/output tokens, see `config.py`); unknown models cost 0.
The **Usage** page shows tokens and cost by day, model and conversation, the monthly budget and
an alert at a set percentage.

## 11. Offline mode

`MODEL_MODE=offline` replaces every model with deterministic local stand-ins:

| Live | Offline stand-in |
| --- | --- |
| Reply LLM | `FunctionModel` that quotes the first passage or calls the lookup tool once |
| Jev / triage LLM | `HeuristicClassifier` keyword rules |
| Grounding | numbers in the answer must appear in the sources |
| Embeddings | `HashEmbedder` (hashed bag of words) |

Tests, CI, the e2e suite and `make seed-check` all run offline, so they need no key and cost
nothing. Use `MODEL_MODE=live` with an OpenRouter key for real answers.

## 12. Data model

```mermaid
erDiagram
    WORKSPACE ||--o{ ACCOUNT : staff
    WORKSPACE ||--|| AGENT_CONFIG : settings
    WORKSPACE ||--o{ END_USER : patients
    END_USER ||--o{ CONVERSATION : has
    CONVERSATION ||--o{ MESSAGE : contains
    WORKSPACE ||--o{ KB_DOCUMENT : knowledge
    KB_DOCUMENT ||--o{ KB_CHUNK : "chunks + vectors"
    WORKSPACE ||--o{ PACKAGE : sells
    PACKAGE ||--o{ ADD_ON : "optional extras"
    CLINIC ||--o{ DOCTOR : employs
    DOCTOR ||--o{ SCHEDULE : works
    DOCTOR ||--o{ SLOT : offers
    SLOT ||--o{ SLOT_HOLD : "held for 10 min"
    SLOT ||--o{ APPOINTMENT : booked
    END_USER ||--o{ APPOINTMENT : books
    APPOINTMENT ||--o{ FOLLOW_UP : reminders
    CONVERSATION ||--o{ TICKET : complaints
    WORKSPACE ||--o{ USAGE_EVENT : "tokens + cost"
```

Tables are SQLModel classes in [apps/api/app/models](../apps/api/app/models); migrations are in
[apps/api/alembic/versions](../apps/api/alembic/versions). `messages` keep `sources`, `cards`,
`intent`, `model`, token counts and `latency_ms` for every bot reply, which the inbox shows under
each answer.

## 13. HTTP API

Interactive docs: `http://localhost:8000/docs`. Main groups:

| Prefix | Who | Highlights |
| --- | --- | --- |
| `/health` | anyone | liveness |
| `/api/setup`, `/api/auth/*` | first run, staff | create the workspace and owner, log in (JWT), current user |
| `/api/widget/*` | widget (visitor JWT) | `config`, `sessions`, `consent`, `conversations`, `conversations/{id}/messages` (JSON or SSE), `handoff`, `packages`, `slots`, `holds` (+ `details`, `add-ons`, `confirm`), `me` |
| `/api/conversations*` | staff | inbox, take over, assign, release, close, staff replies |
| `/api/kb/*` | managers | documents, upload, URL, re-ingest, re-index all, test a question, download |
| `/api/appointments*`, `/api/tickets*`, `/api/follow-ups*` | staff | operations |
| `/api/packages`, `/api/add-ons`, `/api/clinics`, `/api/doctors`, `/api/schedules`, `/api/closures`, `/api/slots*` | managers | catalogue and scheduling |
| `/api/end-users*` | staff | patients, tags, notes, PDPA erasure |
| `/api/agent-config` | managers | persona, models, budget, hand-off threshold, widget settings |
| `/api/accounts*` | managers | team, roles, password reset |
| `/api/usage/*` | managers | usage summary, import |

Roles: **owner** and **admin** see everything; **agent** sees the day-to-day sections (inbox,
appointments, schedule, tickets, follow-ups, patients, team).

Sending a message with `Accept: text/event-stream` returns:

```
event: meta   data: {"user_message": {...}, "intent": "knowledge", "language": "en", "guardrail": null}
event: delta  data: {"text": "The Comprehensive "}
event: delta  data: {"text": "Health Screening costs "}
...
event: done   data: {"reply": {...sources, cards...}, "handoff": false, "status": "open"}
```

## 14. Front ends

Both apps are React 19 + TypeScript + Vite + Tailwind CSS v4 and share `packages/ui`
(components and the burgundy brand palette).

- **Widget** (`apps/widget`): consent and language screen, message list, streaming via
  `fetch` + an SSE parser (`sse.ts`), cards (`components/Cards.tsx`), UI labels in five languages
  (`i18n.ts`). It keeps an anonymous visitor id in `localStorage` and gets a widget JWT from
  `/api/widget/sessions`.
- **Admin** (`apps/admin`): React Router, TanStack Query; staff JWT in `localStorage`; one page
  per section in `src/pages`.

`VITE_API_URL` tells both apps where the API is.

## 15. Setup

Prerequisites: [uv](https://docs.astral.sh/uv/) (installs Python 3.12), Node 20+, pnpm, Docker.

```bash
cp .env.example .env           # set JWT_SECRET; MODEL_MODE=offline needs no key
make install                   # uv sync + pnpm install
make up                        # Postgres (pgvector) + Redis
make migrate                   # alembic upgrade head
make dev-api                   # http://localhost:8000 (docs at /docs)
make dev-admin                 # http://localhost:5173
make dev-widget                # http://localhost:5174
make seed                      # fictional Prominence Hospital demo data, through the API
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

The seed creates the staff accounts in `evals/seed/accounts.yaml`. Their password comes from
`SEED_STAFF_PASSWORD`, or is generated and printed once by the seed run; it is never written to
the repository. To use real models, set `MODEL_MODE=live` and `OPENROUTER_API_KEY`, restart the
API, then press **Re-index all** on the Knowledge base page.

## 16. Configuration reference

All settings are environment variables (or `.env`), read by
[apps/api/app/config.py](../apps/api/app/config.py). Never commit `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Environment name |
| `DATABASE_URL` | `postgresql+asyncpg://agent:agent@localhost:5432/agent` | Async SQLAlchemy URL (`sqlite+aiosqlite:///…` works for tests) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis |
| `JWT_SECRET` | – | Long random string for staff and widget tokens (required) |
| `JWT_ALGORITHM`, `JWT_EXPIRES_MINUTES` | `HS256`, `720` | Staff token settings (widget tokens last 30 days) |
| `MODEL_MODE` | `live` (`.env.example`: `offline`) | `live` = OpenRouter, `offline` = local stand-ins |
| `OPENROUTER_API_KEY` | – | One key for Jev, chat models and embeddings |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter API |
| `DEFAULT_PRIMARY_MODEL` | `anthropic/claude-haiku-5.5` | Reply model for a new install |
| `DEFAULT_FALLBACK_MODELS` | `["openai/gpt-4o-mini","google/gemini-2.5-flash-lite"]` | Ordered fallbacks for a new install |
| `MODEL_TIMEOUT_SECONDS` | `30` | Per reply-model call |
| `TRIAGE_MODEL` | `typesafe/jev-1.13` | Jev decision model |
| `TRIAGE_DECISIONS_URL` | `https://openrouter.ai/api/alpha/decisions` | Jev endpoint |
| `TRIAGE_FALLBACK_MODEL` | `openai/gpt-4o-mini` | Small LLM used when Jev is unavailable |
| `TRIAGE_TIMEOUT_SECONDS` | `10` | Per triage/grounding call |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | `openai/text-embedding-3-small`, `1536` | Embeddings |
| `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY` | OpenRouter | Another OpenAI-compatible embeddings endpoint |
| `VISION_MODEL` | `anthropic/claude-haiku-5.5` | Describes uploaded images for the KB |
| `UPLOAD_DIR` | `./data/uploads` | Original KB files |
| `HOLD_MINUTES` | `10` | Slot hold while the customer confirms |
| `KB_TOP_K`, `KB_CHUNK_CHARS`, `HISTORY_MESSAGES` | `5`, `1200`, `12` | Retrieval and context sizes |
| `CORS_ORIGINS` | admin and widget dev URLs | Allowed browser origins |
| `VITE_API_URL` | `http://localhost:8000` | API address for the front ends |
| `TEST_POSTGRES_URL`, `TEST_ALL_ON_POSTGRES` | – | Run Postgres-only (or all) tests on Postgres |
| `SEED_API_URL`, `SEED_STAFF_PASSWORD` | `http://localhost:8000`, generated | Seed suite target and staff password |

Per-workspace settings (admin, stored in `agent_config`): bot name, icon, tone, greeting,
starter questions, extra instructions, allowed domains, primary and fallback models, monthly
token budget and alert percentage, hand-off confidence threshold.

## 17. Testing, evals and seed data

| Command | What runs |
| --- | --- |
| `make test` | pytest (API, SQLite, offline models) + Vitest (admin, widget) |
| `make test-postgres` | the API suite on Postgres, including pgvector search and concurrent booking |
| `make lint` / `make typecheck` | ruff, ESLint / mypy, tsc |
| `pnpm e2e` | Playwright: starts a fresh offline API on SQLite plus both apps; sign-in, KB answer, package + slots + booking in chat, take-over |
| `make seed` / `make seed-check` | enters the demo data through the real API (a running server / a throwaway in-process one) |
| `uv run python evals_runner.py --api http://localhost:8000` | 29 live eval cases |

The **evals** (`evals/cases/knowledge.yaml`) test decisions on a deliberately tricky knowledge
base: superseded price lists, amended fees, policy exceptions, MediSave/CHAS/Integrated Shield
edge cases, package fine print, facts that exist only in the Chinese or Malay guides, answering in
the customer's language, "not sure" instead of guessing, refusing diagnosis, complaints, hand-off
and injection. The model-free cases run in CI; the latest live run passed 29/29.

CI ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs lint, type checks, tests, the
offline seed, an offline render of the migrations, the front-end builds and the e2e suite.

## 18. Deployment

The planned production setup (details and go-live tasks in
[DEPLOYMENT_CHECKLIST.md](DEPLOYMENT_CHECKLIST.md)):

```mermaid
flowchart LR
    U["Patients and staff"] --> CF["Cloudflare DNS + HTTPS"]
    CF --> PAGES["Cloudflare Pages<br/>admin. · chat. (static Vite builds)"]
    CF --> VM["Oracle Cloud Ampere A1 VM<br/>Dokploy"]
    VM --> APIC["API container"]
    VM --> PGC[("Postgres + pgvector")]
    VM --> RDC[("Redis")]
    APIC --> OR["OpenRouter"]
    PGC -. "nightly pg_dump" .-> R2[("Cloudflare R2")]
```

- **API image:** [apps/api/Dockerfile](../apps/api/Dockerfile) (Python 3.12 slim + uv). On start
  it runs `alembic upgrade head`, then uvicorn on port 8000. Build for **arm64** for the Ampere VM.
- **Local all-in-Docker:** `docker compose --profile full up -d --build` runs Postgres, Redis and
  the API together.
- **Front ends:** `pnpm -r build` and publish `apps/admin/dist` and `apps/widget/dist` as static
  sites with `VITE_API_URL` set to the public API URL; add both origins to `CORS_ORIGINS`.
- **Secrets:** set `JWT_SECRET`, `OPENROUTER_API_KEY` and database credentials in the host's
  secret store, never in the repository or images.
- Before going live, review the PDPA notice, medical disclaimer, data-processing terms with model
  providers, backups and monitoring listed in the checklist.

## 19. Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Every answer is "I'm not sure" | Offline embeddings in a live install (or the reverse): press **Re-index all**. Or the KB has no document that answers it; try **Test a question**. |
| "OPENROUTER_API_KEY is not set" | `MODEL_MODE=live` without a key; set the key or use `MODEL_MODE=offline`. |
| Triage seems keyword-based in live mode | Jev call failing (check API logs for "triage failed"); the chain fell back to the small LLM or keyword rules. |
| Replies come from a fallback model | Primary rate-limited, timing out, or the monthly budget is spent (see **Usage**). |
| Widget says it can't reach the assistant | `VITE_API_URL` wrong or the widget origin missing from `CORS_ORIGINS`. |
| A failed eval case | The API logs every failed grounding check with the draft and cited sources. |
