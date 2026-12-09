import uuid
from decimal import Decimal

from sqlalchemy import Numeric, Text
from sqlmodel import Field, SQLModel

from app.models._base import id_field


class Package(SQLModel, table=True):
    """A bookable product, e.g. a health screening package."""

    __tablename__ = "packages"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    code: str | None = Field(default=None, max_length=50)
    name: str = Field(max_length=200)
    description: str | None = Field(default=None, sa_type=Text)
    preparation: str | None = Field(default=None, sa_type=Text)
    eligibility: str | None = Field(default=None, sa_type=Text)
    category: str = Field(default="Health screening", max_length=80)
    price: Decimal = Field(sa_type=Numeric(12, 2))
    currency: str = Field(default="SGD", max_length=3)
    duration_minutes: int | None = None
    is_active: bool = True


class AddOn(SQLModel, table=True):
    """Optional extra sold with a package (or with any package when package_id is null)."""

    __tablename__ = "add_ons"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    package_id: uuid.UUID | None = Field(
        default=None, foreign_key="packages.id", ondelete="CASCADE", index=True
    )
    code: str | None = Field(default=None, max_length=50)
    name: str = Field(max_length=200)
    description: str | None = Field(default=None, sa_type=Text)
    price: Decimal = Field(sa_type=Numeric(12, 2))
    currency: str = Field(default="SGD", max_length=3)
    is_active: bool = True
