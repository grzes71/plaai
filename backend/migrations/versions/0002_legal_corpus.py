"""Legal corpus: acts, act versions, provisions and references.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "legal_act",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("eli_identifier", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("short_title", sa.String(255)),
        sa.Column("act_type", sa.String(64)),
        sa.Column("journal_number", sa.Integer()),
        sa.Column("journal_year", sa.Integer(), nullable=False),
        sa.Column("journal_position", sa.Integer(), nullable=False),
        sa.Column("in_force", sa.String(32), nullable=False),
        sa.Column("source_status", sa.String(128)),
        sa.Column("source_change_date", sa.DateTime(timezone=True)),
        sa.Column("corpus_priority", sa.Integer()),
        sa.Column("domain", sa.String(128)),
        sa.Column("promulgation_date", sa.Date()),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_until", sa.Date()),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("source_metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        _ts("created_at"),
        _ts("updated_at"),
    )

    op.create_table(
        "legal_act_version",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "legal_act_id",
            sa.Uuid(),
            sa.ForeignKey("legal_act.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_identifier", sa.String(128), nullable=False),
        sa.Column("text_kind", sa.String(32), nullable=False),
        sa.Column("source_eli", sa.String(64), nullable=False),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_until", sa.Date()),
        sa.Column("publication_date", sa.Date()),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("raw_content", sa.Text(), nullable=False),
        sa.Column("parser_version", sa.String(32)),
        sa.Column("ingestion_status", sa.String(32), nullable=False),
        sa.Column("parse_quality", sa.String(32)),
        sa.Column("parse_report", postgresql.JSONB()),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("fetched_at"),
        _ts("created_at"),
        sa.UniqueConstraint("legal_act_id", "source_eli", "content_hash"),
    )
    op.create_index("ix_legal_act_version_legal_act_id", "legal_act_version", ["legal_act_id"])

    op.create_table(
        "legal_provision",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "legal_act_version_id",
            sa.Uuid(),
            sa.ForeignKey("legal_act_version.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("logical_provision_id", sa.String(255), nullable=False),
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("legal_provision.id", ondelete="CASCADE")),
        sa.Column("provision_type", sa.String(32), nullable=False),
        sa.Column("number", sa.String(32)),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("is_repealed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("legal_act_version_id", "logical_provision_id"),
    )
    op.create_index(
        "ix_legal_provision_legal_act_version_id", "legal_provision", ["legal_act_version_id"]
    )
    op.create_index(
        "ix_legal_provision_logical_provision_id", "legal_provision", ["logical_provision_id"]
    )

    op.create_table(
        "legal_reference",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "source_provision_id",
            sa.Uuid(),
            sa.ForeignKey("legal_provision.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_act_id", sa.Uuid(), sa.ForeignKey("legal_act.id", ondelete="SET NULL")),
        sa.Column(
            "target_provision_id",
            sa.Uuid(),
            sa.ForeignKey("legal_provision.id", ondelete="SET NULL"),
        ),
        sa.Column("target_logical_id", sa.String(255)),
        sa.Column("reference_text", sa.Text(), nullable=False),
        sa.Column("reference_type", sa.String(32), nullable=False),
        sa.Column("resolution_status", sa.String(32), nullable=False),
        sa.Column("start_offset", sa.Integer()),
        sa.Column("end_offset", sa.Integer()),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_until", sa.Date()),
    )
    op.create_index(
        "ix_legal_reference_source_provision_id", "legal_reference", ["source_provision_id"]
    )


def downgrade() -> None:
    op.drop_table("legal_reference")
    op.drop_table("legal_provision")
    op.drop_table("legal_act_version")
    op.drop_table("legal_act")
