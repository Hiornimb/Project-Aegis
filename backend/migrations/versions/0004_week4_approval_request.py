# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""week 4: approval_request table (HITL workflow)

Revision ID: 0004_week4_approval_request
Revises: 0003_week3_audit_hmac_chain
Create Date: 2026-01-22 00:00:00

Adds the ``approval_request`` table backing the Human-in-the-Loop approval
workflow. All columns use portable defaults so the migration runs on both
PostgreSQL and SQLite.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

JSONType = JSON().with_variant(JSONB(astext_type=sa.Text()), "postgresql")

revision: str = "0004_week4_approval_request"
down_revision: Union[str, None] = "0003_week3_audit_hmac_chain"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "approval_request",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("request_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=512), nullable=True),
        sa.Column("reason", sa.String(length=2048), nullable=True),
        sa.Column("requested_by", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("approved_by", sa.String(length=255), nullable=True),
        sa.Column("approval_reason", sa.String(length=2048), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "details",
            JSONType,
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_approval_request_request_type", "approval_request", ["request_type"])
    op.create_index("ix_approval_request_status", "approval_request", ["status"])
    op.create_index("ix_approval_request_created_at", "approval_request", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_approval_request_created_at", table_name="approval_request")
    op.drop_index("ix_approval_request_status", table_name="approval_request")
    op.drop_index("ix_approval_request_request_type", table_name="approval_request")
    op.drop_table("approval_request")
