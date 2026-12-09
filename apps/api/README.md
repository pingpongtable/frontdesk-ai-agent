# agent-api

FastAPI service that hosts the chat agent, admin API and background workers.
See the repository README for setup.

```
app/
  agent/     agent pipeline, skills (tools) and model router
  routers/   HTTP routes
  models/    SQLModel tables
  services/  business logic used by routers, agent and workers
  workers/   background jobs (ingestion, reminders)
```
