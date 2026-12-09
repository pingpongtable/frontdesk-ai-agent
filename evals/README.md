# evals

Harness for evaluating the agent's answers (accuracy against the knowledge base, refusal of
medical advice, language matching, booking correctness). Not built yet.

- `seed/` — fictional Prominence Hospital demo data. It is entered through the API by
  `apps/api/tests/seed` and doubles as eval material: each turn in
  `seed/conversations.yaml` lists the facts the reply is expected to contain (`expect`).

Planned layout: `cases/` (YAML test cases), `runners/` (replay through the chat API and score
with rules plus an LLM judge), `reports/` (gitignored output).
