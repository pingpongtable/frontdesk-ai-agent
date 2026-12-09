# Demo seed data — Prominence Hospital (fictional)

Fixtures for a **fictional** private hospital in Singapore, used to make a fresh install look
lived-in and to give the agent and evals realistic material. All people, phone numbers,
emails, prices and doctors are invented. Government-scheme FAQs (MediSave, MediShield Life,
Integrated Shield, CHAS) are simplified illustrations for demo purposes only; they are not
advice and must be checked against official sources before any real use.

The data is entered **through the real HTTP API and chat endpoints** by the pytest suite in
`apps/api/tests/seed/` (marker `seed`), never by direct database inserts, so seeding also
exercises the API. Endpoints that do not exist yet are skipped with a TODO message.

| File | Contents |
| --- | --- |
| `workspace.yaml` | business profile and agent config (bot persona, models, budget) |
| `accounts.yaml` | staff accounts (owner, admins, agents) |
| `catalog.yaml` | health-screening packages and add-ons, SGD prices, preparation |
| `clinics.yaml` | clinics, doctors (with languages) and weekly schedules |
| `kb.yaml` + `kb/*.md` | knowledge-base documents (FAQ) |
| `customers.yaml` | sample end users |
| `conversations.yaml` | sample chats in English, Mandarin, Malay, Tamil, Bahasa Indonesia |
| `appointments.yaml` | appointments in every status (dates relative to today) |
| `tickets.yaml` | complaint tickets and follow-ups |
| `usage.yaml` | rules for generating ~60 days of usage history |

Keys like `ref:` are local identifiers that other files point to; the seed suite maps them
to the IDs the API returns. Dates are given as `day_offset` from the day the seed runs.

Run it against a running API (see the repository README):

```
make seed                 # macOS / Linux
./scripts/seed.ps1        # Windows PowerShell
```
