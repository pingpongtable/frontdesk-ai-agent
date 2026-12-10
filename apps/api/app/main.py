import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.agent.pipeline import build_engine
from app.cache import close_redis
from app.config import get_settings
from app.db import dispose_engine
from app.routers import (
    admin_inbox,
    admin_kb,
    admin_ops,
    admin_people,
    admin_setup,
    admin_usage,
    auth,
    health,
    widget,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await close_redis()
    await dispose_engine()


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.state.chat_engine = build_engine(settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (
        health,
        auth,
        admin_setup,
        admin_ops,
        admin_people,
        admin_inbox,
        admin_kb,
        admin_usage,
        widget,
    ):
        app.include_router(module.router)
    return app


app = create_app()
