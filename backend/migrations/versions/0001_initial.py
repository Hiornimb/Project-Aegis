# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""initial schema: mlbom, policy, scan_result

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01 00:00:00

Portable JSON columns are used: ``JSON`` on SQLite (tests) and ``JSONB`` on
PostgreSQL (production). Timestamp defaults use the standard SQL
``CURRENT_TIMESTAMP`` so the migrations run on either dialect.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# JSONB on PostgreSQL, plain JSON elsewhere (e.g. SQLite in tests).
JSONType = JSON().with_variant(JSONB(astext_type=sa.Text()), "postgresql")

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mlbom",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cluster_name", sa.String(length=255), nullable=False),
        sa.Column("workload_name", sa.String(length=512), nullable=False),
        sa.Column("model_name", sa.String(length=255), nullable=True),
        sa.Column("framework", sa.String(length=255), nullable=True),
        sa.Column("bom_json", JSONType, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mlbom_cluster_name", "mlbom", ["cluster_name"])
    op.create_index("ix_mlbom_workload_name", "mlbom", ["workload_name"])
    op.create_index("ix_mlbom_model_name", "mlbom", ["model_name"])

    op.create_table(
        "policy",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=2048), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("model_names", JSONType, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_policy_name", "policy", ["name"])

    op.create_table(
        "scan_result",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mlbom_id", sa.Integer(), nullable=False),
        sa.Column("governance_score", sa.Float(), nullable=True),
        sa.Column("issues", JSONType, nullable=False),
        sa.Column(
            "scanned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["mlbom_id"], ["mlbom.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scan_result_mlbom_id", "scan_result", ["mlbom_id"])


def downgrade() -> None:
    op.drop_index("ix_scan_result_mlbom_id", table_name="scan_result")
    op.drop_table("scan_result")
    op.drop_index("ix_policy_name", table_name="policy")
    op.drop_table("policy")
    op.drop_index("ix_mlbom_model_name", table_name="mlbom")
    op.drop_index("ix_mlbom_workload_name", table_name="mlbom")
    op.drop_index("ix_mlbom_cluster_name", table_name="mlbom")
    op.drop_table("mlbom")
