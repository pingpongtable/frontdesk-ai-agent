"""booking patient details, package/add-on eligibility, booking steps, KB original files

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

Str = sqlmodel.sql.sqltypes.AutoString


def upgrade() -> None:
    add = op.add_column
    for table in ("packages", "add_ons"):
        add(table, sa.Column("min_age", sa.Integer(), nullable=True))
        add(table, sa.Column("max_age", sa.Integer(), nullable=True))
        add(table, sa.Column("gender", Str(length=20), nullable=True))
    add("add_ons", sa.Column("suggest_reason", Str(length=300), nullable=True))
    add(
        "appointments",
        sa.Column("patient_details", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )
    add("end_users", sa.Column("date_of_birth", sa.Date(), nullable=True))
    add("end_users", sa.Column("gender", Str(length=20), nullable=True))
    add("end_users", sa.Column("nationality", Str(length=80), nullable=True))
    add("end_users", sa.Column("passport_number", Str(length=40), nullable=True))
    add("end_users", sa.Column("details_consented_at", sa.DateTime(timezone=True), nullable=True))
    add(
        "slot_holds",
        sa.Column("details_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    add(
        "slot_holds",
        sa.Column("add_ons_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    add("kb_documents", sa.Column("storage_key", Str(length=300), nullable=True))
    with op.batch_alter_table("kb_documents") as batch:
        batch.add_column(sa.Column("uploaded_by_account_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_kb_documents_uploaded_by_account_id",
            "accounts",
            ["uploaded_by_account_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("kb_documents") as batch:
        batch.drop_constraint("fk_kb_documents_uploaded_by_account_id", type_="foreignkey")
        batch.drop_column("uploaded_by_account_id")
    for table, column in [
        ("kb_documents", "storage_key"),
        ("slot_holds", "add_ons_reviewed"),
        ("slot_holds", "details_confirmed"),
        ("end_users", "details_consented_at"),
        ("end_users", "passport_number"),
        ("end_users", "nationality"),
        ("end_users", "gender"),
        ("end_users", "date_of_birth"),
        ("appointments", "patient_details"),
        ("add_ons", "suggest_reason"),
    ]:
        op.drop_column(table, column)
    for table in ("add_ons", "packages"):
        for column in ("gender", "max_age", "min_age"):
            op.drop_column(table, column)
