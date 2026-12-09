"""Fixtures for the seed suite. It talks to the API over HTTP only.

Environment:
  SEED_API_URL         base URL of a running API (default http://localhost:8000), or
                       "inprocess" to start the app in this process on a temporary SQLite
                       database with offline (recorded/deterministic) models: used in CI.
  SEED_STAFF_PASSWORD  password for every seeded staff account; generated if unset
"""

import asyncio
import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest

_generated_password: str | None = None
_context: "SeedContext | None" = None


@dataclass
class SeedContext:
    """Maps fixture refs (e.g. ``pkg_essential``) to IDs returned by the API."""

    ids: dict[str, str] = field(default_factory=dict)
    token: str | None = None

    def require(self, *refs: str) -> list[str]:
        missing = [r for r in refs if r not in self.ids]
        if missing:
            pytest.skip(f"depends on {', '.join(missing)}, which was not created")
        return [self.ids[r] for r in refs]


class SeedApi:
    def __init__(self, client: httpx.Client, ctx: SeedContext) -> None:
        self.client = client
        self.ctx = ctx

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        if self.ctx.token:
            headers.setdefault("Authorization", f"Bearer {self.ctx.token}")
        r = self.client.request(method, path, headers=headers, **kwargs)
        if r.status_code in (404, 405) and r.json().get("detail") in (
            "Not Found",
            "Method Not Allowed",
        ):
            pytest.skip(f"TODO: {method} {path} is not implemented yet")
        assert r.is_success, f"{method} {path} -> {r.status_code}: {r.text[:500]}"
        return r.json() if r.content else None

    def post(self, path: str, json: Any) -> Any:
        return self.request("POST", path, json=json)

    def patch(self, path: str, json: Any) -> Any:
        return self.request("PATCH", path, json=json)

    def put(self, path: str, json: Any) -> Any:
        return self.request("PUT", path, json=json)

    def get(self, path: str, **params: Any) -> Any:
        return self.request("GET", path, params=params)


@pytest.fixture(scope="session")
def staff_password() -> str:
    global _generated_password
    pw = os.environ.get("SEED_STAFF_PASSWORD")
    if pw:
        return pw
    _generated_password = secrets.token_urlsafe(12)
    return _generated_password


@pytest.fixture(scope="session")
def ctx() -> SeedContext:
    global _context
    _context = SeedContext()
    return _context


def _inprocess_client(tmp: str) -> Iterator[httpx.Client]:
    from fastapi.testclient import TestClient
    from sqlmodel import SQLModel

    import app.models  # noqa: F401
    from app.config import get_settings
    from app.db import dispose_engine, get_engine

    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tmp}/seed.db"
    os.environ["MODEL_MODE"] = "offline"
    os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(32))
    get_settings.cache_clear()

    async def create() -> None:
        async with get_engine().begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        await dispose_engine()

    asyncio.run(create())
    from app.main import create_app

    with TestClient(create_app()) as client:
        yield client


@pytest.fixture(scope="session")
def api(ctx: SeedContext, tmp_path_factory: pytest.TempPathFactory) -> Iterator[SeedApi]:
    base = os.environ.get("SEED_API_URL", "http://localhost:8000")
    if base == "inprocess":
        for client in _inprocess_client(tmp_path_factory.mktemp("seed").as_posix()):
            yield SeedApi(client, ctx)
        return
    with httpx.Client(base_url=base, timeout=120) as client:
        try:
            client.get("/health").raise_for_status()
        except httpx.HTTPError as exc:
            pytest.skip(f"API not reachable at {base} ({exc}); start it first")
        yield SeedApi(client, ctx)


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if _generated_password and _context and "owner" in _context.ids:
        terminalreporter.write_line(
            "Seeded staff accounts use a generated password (set SEED_STAFF_PASSWORD to "
            f"choose one): {_generated_password}"
        )
