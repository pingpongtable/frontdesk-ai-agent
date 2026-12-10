# evals

Harness for evaluating the agent's answers (accuracy against the knowledge base, refusal of
medical advice, language matching, booking correctness). Not built yet.

- `seed/` — fictional Prominence Hospital demo data. It is entered through the API by
  `apps/api/tests/seed` and doubles as eval material: each turn in
  `seed/conversations.yaml` lists the facts the reply is expected to contain (`expect`).

- `cases/knowledge.yaml` — 29 cases that test the agent's decisions against the demo knowledge
  base: newest policy wins (superseded price list, amended no-show fee), policy exceptions,
  insurance edge cases (MediSave limits, CHAS tiers, Integrated Shield exclusions), package
  fine print (age/gender limits, add-on dependencies), facts that exist only in the Chinese or
  Malay guides, answers in the customer's language, "not sure" instead of guessing, no
  diagnosis, complaints and requests for a person handed off, prompt injection refused.
- `reports/` — output of each run (gitignored).

Run every case live against a running API (uses real models and a few cents of credit):

```
cd apps/api
uv run python evals_runner.py --api http://localhost:8000
uv run python evals_runner.py --api http://localhost:8000 --only price-current-essential
```

The cases marked `offline: true` are decided without a model (guardrails, handoff,
injection) and run in CI on every push (`tests/test_evals.py`). The API logs every failed
grounding check with the draft and cited sources, which is the first place to look when a
case fails.
