# Go-live checklist — what to prepare before deployment

Development can go ahead without any of these. They are what **you** (the business / project
owner) need to decide, buy or write so the app can go live. Tick them off as you go.
Items marked ⚠ block launch; the rest can follow soon after.

## 1. Accounts and keys (needed early, for real testing)
- [ ] ⚠ **OpenRouter account** with billing and an API key; set a monthly spend limit.
- [ ] ⚠ Choose models: primary (default Claude Haiku), 1–2 fallbacks, the small "triage" model,
      and an embeddings model. Confirm the Jev model (`typesafe/jev-1.13`) is available on your
      OpenRouter account, or we use the small-LLM fallback.
- [ ] Decide whether model providers may process Singapore patients' chats overseas (see §5)
      and, if needed, pick providers/regions with zero-data-retention.
- [ ] **GitHub repository** (public, since it's open source) so CI runs; I'll push only when you say.
- [ ] Install **Docker Desktop** on the dev machine (needed for Postgres/Redis locally).

## 2. Hosting (pick one path)
- [ ] ⚠ **Where it runs.** Simplest: one VPS (e.g. 2 vCPU / 4 GB) with Docker Compose. Or managed:
      container host (Render / Fly.io / Railway / AWS ECS) + managed services below.
      Prefer a Singapore region for data residency and latency.
- [ ] ⚠ **PostgreSQL 16 with pgvector** (managed: Supabase, Neon, AWS RDS, DigitalOcean) with
      automatic daily backups and point-in-time restore.
- [ ] ⚠ **Redis** (managed, e.g. Upstash / ElastiCache, or the compose container).
- [ ] Object storage for uploaded KB files (S3 / R2 / Spaces) — needed once file upload ships.
- [ ] Container registry (GitHub Container Registry is free with the repo).

## 3. Domains and email
- [ ] ⚠ **Domain/subdomains**, e.g. `admin.<domain>` (staff console), `chat.<domain>` (widget),
      `api.<domain>`; DNS access to add records; TLS certificates (automatic with Caddy/host).
- [ ] ⚠ Access to the **hospital website** (CMS or developer) to paste the widget embed snippet.
- [ ] **Transactional email** provider (Postmark / SendGrid / SES) + verified sender domain
      (SPF, DKIM) — for staff invites, password reset, booking confirmations.
- [ ] Optional: **SMS / WhatsApp** provider (e.g. Twilio, WhatsApp Business) for reminders.

## 4. Business content (the bot is only as good as this)
- [ ] ⚠ Real **packages and add-ons**: names, what's included, prices (SGD, GST), duration,
      preparation instructions, who it's for.
- [ ] ⚠ **Clinics, doctors** (specialty, languages), **weekly schedules**, slot length and
      capacity, holidays/closures.
- [ ] ⚠ **Knowledge-base documents**: FAQs, payment (card, PayNow, corporate, MediSave rules
      you actually support), insurance, international patients, directions, cancellation policy.
      Have them **reviewed by a clinician / compliance** before upload.
- [ ] ⚠ **Bot persona**: name, avatar/icon, tone, greeting, the 3 starter questions.
- [ ] **Escalation routing**: who handles handoffs and complaints (billing, international desk,
      nurses), working hours, and the out-of-hours message.
- [ ] **Staff list** with roles (owner / admin / agent).
- [ ] Brand assets: logo (SVG), exact colours if they differ from palette B.

## 5. Legal, privacy and safety (Singapore)
- [ ] ⚠ **PDPA**: privacy notice text and link for the widget consent screen; purpose of
      collection; retention period for chats (e.g. 12 months) and how deletion requests work;
      appoint/confirm the Data Protection Officer contact.
- [ ] ⚠ **Medical disclaimer** wording ("no medical advice; emergencies call 995") approved.
- [ ] ⚠ Decide **what the bot may collect** in chat (name, phone, email — not NRIC unless via
      Singpass Myinfo, not clinical details).
- [ ] Data-processing terms with OpenRouter / model providers (cross-border transfer under PDPA).
- [ ] Terms of use for the widget; cookie notice if the widget sets cookies.
- [ ] Optional / later: **Singpass Myinfo** prefill (needs a Singpass partner application —
      lead time of weeks), **payment** gateway (Stripe / PayNow via provider) if booking takes payment.

## 6. Operations
- [ ] Error monitoring (Sentry) and uptime check (e.g. Better Stack / UptimeRobot).
- [ ] Who is on call, and the support process when the bot or booking is down.
- [ ] Backup restore test done once before launch.
- [ ] Monthly token **budget** per workspace and an alert threshold.

## 7. Acceptance before launch
- [ ] ⚠ Staff **UAT**: run the seeded demo, then real scenarios in all 5 languages.
- [ ] ⚠ **Eval pass rate** agreed (e.g. ≥ 95% grounded answers, 100% on medical-advice guardrail
      and emergency cases) and met on the eval set.
- [ ] Load test of chat + booking (peak concurrent chats you expect).
- [ ] Security review: admin passwords/2FA policy, rotate `JWT_SECRET`, least-privilege DB user.
- [ ] Soft launch on one page / limited hours, then full launch.

## What I'm building meanwhile (no input needed)
Core chat loop (triage, knowledge answers with citations, bookings with slot holds, complaints
and handoff, medical-advice guardrail, 5 languages), the endpoints the seed data needs, and the
chat widget per the design. Next after that: admin inbox/takeover, KB management, schedules,
usage dashboard, follow-up sending, then deployment config (Docker images, Caddy, CI deploy).
