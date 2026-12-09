"""admin screens: closures, customer tags/notes, agent starters and limits, package
eligibility, KB file metadata, clinic hours, appointment creator

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMPTY_LIST = sa.text("'[]'")
EMPTY_OBJECT = sa.text("'{}'")


def upgrade() -> None:
    op.create_table(
        "closures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("clinic_id", sa.Uuid(), nullable=True),
        sa.Column("doctor_id", sa.Uuid(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sqlmodel.sql.sqltypes.AutoString(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_closures_workspace_id"), "closures", ["workspace_id"], unique=False)

    add = op.add_column
    add("agent_config", sa.Column("alert_percent", sa.Integer(), nullable=False, server_default="80"))
    add("agent_config", sa.Column("starters", sa.JSON(), nullable=False, server_default=EMPTY_LIST))
    add("agent_config", sa.Column("extra_instructions", sa.Text(), nullable=True))
    add(
        "agent_config",
        sa.Column("allowed_domains", sa.JSON(), nullable=False, server_default=EMPTY_LIST),
    )
    add(
        "agent_config",
        sa.Column("handoff_confidence", sa.Float(), nullable=False, server_default="0.5"),
    )
    with op.batch_alter_table("appointments") as batch:
        batch.add_column(sa.Column("created_by_account_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_appointments_created_by_account_id",
            "accounts",
            ["created_by_account_id"],
            ["id"],
            ondelete="SET NULL",
        )
    add("clinics", sa.Column("opening_hours", sa.JSON(), nullable=False, server_default=EMPTY_OBJECT))
    add("end_users", sa.Column("country", sqlmodel.sql.sqltypes.AutoString(length=80), nullable=True))
    add("end_users", sa.Column("tags", sa.JSON(), nullable=False, server_default=EMPTY_LIST))
    add("end_users", sa.Column("notes", sa.Text(), nullable=True))
    add("kb_documents", sa.Column("content", sa.Text(), nullable=True))
    add(
        "kb_documents",
        sa.Column("file_name", sqlmodel.sql.sqltypes.AutoString(length=300), nullable=True),
    )
    add(
        "kb_documents",
        sa.Column("mime_type", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True),
    )
    add("kb_documents", sa.Column("size_bytes", sa.Integer(), nullable=True))
    add("packages", sa.Column("eligibility", sa.Text(), nullable=True))
    add(
        "packages",
        sa.Column(
            "category",
            sqlmodel.sql.sqltypes.AutoString(length=80),
            nullable=False,
            server_default="Health screening",
        ),
    )


def downgrade() -> None:
    for table, column in [
        ("packages", "category"),
        ("packages", "eligibility"),
        ("kb_documents", "size_bytes"),
        ("kb_documents", "mime_type"),
        ("kb_documents", "file_name"),
        ("kb_documents", "content"),
        ("end_users", "notes"),
        ("end_users", "tags"),
        ("end_users", "country"),
        ("clinics", "opening_hours"),
    ]:
        op.drop_column(table, column)
    with op.batch_alter_table("appointments") as batch:
        batch.drop_constraint("fk_appointments_created_by_account_id", type_="foreignkey")
        batch.drop_column("created_by_account_id")
    for column in (
        "handoff_confidence",
        "allowed_domains",
        "extra_instructions",
        "starters",
        "alert_percent",
    ):
        op.drop_column("agent_config", column)
    op.drop_index(op.f("ix_closures_workspace_id"), table_name="closures")
    op.drop_table("closures")
