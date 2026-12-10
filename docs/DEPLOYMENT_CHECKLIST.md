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
- [ ] **GitHub repository** (public, since it's open source) so CI runs and Dokploy can deploy; I'll push only when you say.
- [ ] Install **Docker Desktop** on the dev machine (needed for Postgres/Redis locally).

## 2. Hosting (decided)
Backend (FastAPI API + workers), PostgreSQL 16 + pgvector and Redis run as Docker containers on
**one Oracle Cloud Always Free Ampere A1 VM** (Ubuntu, 2 OCPU / 12 GB, Arm), managed by
**Dokploy** (deploys from GitHub, HTTPS, logs). The admin web and chat widget are static Vite
builds on **Cloudflare Pages**. DNS is on **Cloudflare**; **R2** holds knowledge-base files and
off-VM database backups.

- [ ] ⚠ **Oracle Cloud account** (card needed for verification). Choose the **home region**
      carefully — it **cannot be changed** later (Singapore is preferred for latency/PDPA).
- [ ] ⚠ Create the **Ampere A1 VM** (Ubuntu, 2 OCPU / 12 GB). Arm capacity is often short in
      the home region: retry later, try another availability domain, or upgrade the account to
      Pay As You Go (still free within Always Free limits) to get capacity.
- [ ] ⚠ Keep the VM from being **reclaimed as idle**: Oracle may reclaim Always Free VMs idle
      for 7 days (CPU p95, network and memory all under 20%). Pay As You Go accounts are exempt;
      otherwise keep real usage or a scheduled job on it.
- [ ] ⚠ Open ports 80/443 in the VCN security list and the VM firewall; SSH key access only.
- [ ] ⚠ Install **Dokploy** on the VM and connect it to the GitHub repo.
- [ ] ⚠ **Cloudflare account** with the domain's DNS; **Cloudflare Pages** projects for admin
      and widget; **R2** bucket(s) and an API token for KB files and backups.
- [ ] Nightly `pg_dump` to R2 and one restore test (see §6).
- [ ] Images build for **arm64** (CI/Dokploy handles this; noted so nobody pushes amd64-only).

## 3. Domains and email
- [ ] ⚠ A **domain on Cloudflare** with subdomains: `api.` → VM (Dokploy), `admin.` and
      `chat.` → Cloudflare Pages.
- [ ] A page to embed the widget on — for the demo, a simple fictional hospital landing page
      (can live on Cloudflare Pages too).
- [ ] **Transactional email** (e.g. Resend / Postmark free tier) with a verified sender domain
      (SPF, DKIM) — for staff invites, password reset and booking confirmations.
- [ ] Optional: SMS / WhatsApp sandbox for reminder demos.

## 4. Demo content (fictional Prominence Hospital)
This is a demo/portfolio project, so the content is the fictional seed data in `evals/seed/`.
- [ ] ⚠ **Review the fictional demo data**: packages, add-ons and SGD prices, clinics, doctors
      and languages, schedules, staff, sample customers and chats.
- [ ] ⚠ Review the **knowledge-base FAQs** (MediSave, MediShield Life, Integrated Shield, CHAS,
      international patients) — keep them clearly marked as simplified demo summaries.
- [ ] Bot persona (Jane Doe): name, icon, tone, greeting and starter questions — OK as designed?
- [ ] Make the "fictional demo" notice visible on the widget page and admin sign-in.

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
- [ ] Error monitoring (Sentry free tier) and an uptime check (e.g. UptimeRobot) on `api.`.
- [ ] Who is on call, and the support process when the bot or booking is down.
- [ ] Nightly database backup to R2, and one restore test before launch.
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
usage dashboard, follow-up sending, then deployment config (arm64 images, Dokploy compose,
Cloudflare Pages builds, R2 backups).
