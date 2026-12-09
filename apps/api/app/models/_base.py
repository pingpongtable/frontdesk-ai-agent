import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy import Enum as SAEnum
from sqlmodel import Field

EMBEDDING_DIM = 1536


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> uuid.UUID:
    return uuid.uuid4()


def pg_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Database enum that stores the enum *values* (e.g. ``no-show``)."""
    return SAEnum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


def id_field() -> Any:
    return Field(default_factory=new_id, primary_key=True)


def created_at_field() -> Any:
    return Field(default_factory=utcnow, sa_type=DateTime(timezone=True))


def tz_datetime_field(**kwargs: Any) -> Any:
    return Field(sa_type=DateTime(timezone=True), **kwargs)
