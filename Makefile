# Requires GNU make (macOS/Linux). On Windows use the pnpm/uv commands in the README
# or scripts/seed.ps1.
API := apps/api

.PHONY: install dev-api dev-admin dev-widget up down migrate test test-postgres lint typecheck seed seed-check

install:
	cd $(API) && uv sync
	pnpm install

up:
	docker compose up -d

down:
	docker compose down

migrate:
	cd $(API) && uv run alembic upgrade head

dev-api:
	cd $(API) && uv run uvicorn app.main:app --reload

dev-admin:
	pnpm dev:admin

dev-widget:
	pnpm dev:widget

test:
	cd $(API) && uv run pytest
	pnpm -r test

test-postgres:
	cd $(API) && TEST_POSTGRES_URL=postgresql+asyncpg://agent:agent@localhost:5432/agent_test TEST_ALL_ON_POSTGRES=1 uv run pytest

lint:
	cd $(API) && uv run ruff check . && uv run ruff format --check .
	pnpm -r lint

typecheck:
	cd $(API) && uv run mypy
	pnpm -r typecheck

# Enter the demo seed data through a running API (SEED_API_URL, default localhost:8000).
# Chats use the API's configured models (MODEL_MODE=live uses real models and tokens).
seed:
	cd $(API) && uv run pytest -m seed -rs

# Same suite against a throwaway in-process API with offline models (what CI runs).
seed-check:
	cd $(API) && SEED_API_URL=inprocess uv run pytest -m seed -rs
