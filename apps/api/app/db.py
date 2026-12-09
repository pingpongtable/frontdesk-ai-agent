from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None
_url: str | None = None


def get_engine() -> AsyncEngine:
    """The engine for the configured DATABASE_URL (rebuilt if the URL changes, e.g. in tests)."""
    global _engine, _sessionmaker, _url
    url = get_settings().database_url
    if _engine is None or url != _url:
        kwargs: dict[str, object] = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs = {"connect_args": {"timeout": 30}}
        _engine = create_async_engine(url, **kwargs)
        _sessionmaker = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
        _url = url
    return _engine


def sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _sessionmaker is not None
    return _sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a database session."""
    async with sessionmaker()() as session:
        yield session


async def dispose_engine() -> None:
    global _engine, _sessionmaker, _url
    if _engine is not None:
        await _engine.dispose()
    _engine = _sessionmaker = _url = None
