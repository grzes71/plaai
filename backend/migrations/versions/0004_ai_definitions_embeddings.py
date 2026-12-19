"""AI call ledger, legal definitions, embeddings and full-text index (M3).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "ai_call",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "analysis_run_id", sa.Uuid(), sa.ForeignKey("analysis_run.id", ondelete="SET NULL")
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("node_name", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("prompt_version", sa.String(64)),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("cached", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_json", postgresql.JSONB()),
        sa.Column("error", sa.Text()),
        _ts("created_at"),
    )
    op.create_index("ix_ai_call_analysis_run_id", "ai_call", ["analysis_run_id"])
    op.create_index("ix_ai_call_input_hash", "ai_call", ["input_hash"])
    op.create_index("ix_ai_call_created_at", "ai_call", ["created_at"])

    op.create_table(
        "text_embedding",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("model_key", sa.String(160), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("dim", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        _ts("created_at"),
        sa.UniqueConstraint("model_key", "content_hash"),
    )

    op.create_table(
        "legal_definition",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "legal_act_version_id",
            sa.Uuid(),
            sa.ForeignKey("legal_act_version.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_provision_id",
            sa.Uuid(),
            sa.ForeignKey("legal_provision.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("logical_provision_id", sa.String(255), nullable=False),
        sa.Column("defined_term", sa.Text(), nullable=False),
        sa.Column("term_lemma", sa.String(255), nullable=False),
        sa.Column("definition_text", sa.Text(), nullable=False),
        sa.Column("normalized_definition", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("definition_kind", sa.String(32), nullable=False),
        sa.Column("scope_type", sa.String(32), nullable=False),
        sa.Column("scope_description", sa.Text(), nullable=False),
        sa.Column("scope_act_id", sa.Uuid(), sa.ForeignKey("legal_act.id", ondelete="CASCADE")),
        sa.Column("scope_provision_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("refers_to_other_act", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("valid_from", sa.Date()),
        sa.Column("valid_until", sa.Date()),
    )
    op.create_index(
        "ix_legal_definition_legal_act_version_id", "legal_definition", ["legal_act_version_id"]
    )
    op.create_index("ix_legal_definition_term_lemma", "legal_definition", ["term_lemma"])

    op.add_column(
        "legal_issue_review",
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default="{}"),
    )
    # Full-text half of the hybrid search (A-05). 'simple': PostgreSQL has no Polish dictionary.
    op.execute(
        "CREATE INDEX ix_legal_provision_fts ON legal_provision "
        "USING gin (to_tsvector('simple', normalized_text))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_legal_provision_fts")
    op.drop_column("legal_issue_review", "details")
    op.drop_table("legal_definition")
    op.drop_table("text_embedding")
    op.drop_table("ai_call")
