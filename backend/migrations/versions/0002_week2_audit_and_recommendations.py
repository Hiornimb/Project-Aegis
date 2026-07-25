# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""week 2: audit_log table + scan_result.recommendations/mocked

Revision ID: 0002_week2_audit_and_recommendations
Revises: 0001_initial
Create Date: 2026-01-08 00:00:00

Portable JSON columns: ``JSONB`` on PostgreSQL, ``JSON`` on SQLite. Defaults
use plain SQL string literals so they apply on either dialect.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

JSONType = JSON().with_variant(JSONB(astext_type=sa.Text()), "postgresql")

revision: str = "0002_week2_audit_and_recommendations"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- scan_result: add recommendations + mocked ------------------------- #
    op.add_column(
        "scan_result",
        sa.Column(
            "recommendations",
            JSONType,
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "scan_result",
        sa.Column(
            "mocked",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # --- audit_log -------------------------------------------------------- #
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mlbom_id", sa.Integer(), nullable=True),
        sa.Column("policy_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=True),
        sa.Column("action_type", sa.String(length=64), nullable=True),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "details",
            JSONType,
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.ForeignKeyConstraint(["mlbom_id"], ["mlbom.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["policy_id"], ["policy.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_mlbom_id", "audit_log", ["mlbom_id"])
    op.create_index("ix_audit_log_policy_id", "audit_log", ["policy_id"])
    op.create_index("ix_audit_log_model_name", "audit_log", ["model_name"])
    op.create_index("ix_audit_log_timestamp", "audit_log", ["timestamp"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_timestamp", table_name="audit_log")
    op.drop_index("ix_audit_log_model_name", table_name="audit_log")
    op.drop_index("ix_audit_log_policy_id", table_name="audit_log")
    op.drop_index("ix_audit_log_mlbom_id", table_name="audit_log")
    op.drop_table("audit_log")

    op.drop_column("scan_result", "mocked")
    op.drop_column("scan_result", "recommendations")
