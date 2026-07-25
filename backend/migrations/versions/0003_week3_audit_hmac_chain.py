# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""week 3: audit_log HMAC hash-chain columns

Revision ID: 0003_week3_audit_hmac_chain
Revises: 0002_week2_audit_and_recommendations
Create Date: 2026-01-15 00:00:00

Adds the tamper-evident audit columns:
    agent_id, tool_name, input_summary, decision_reason,
    hmac_hash (indexed), previous_hash

All new columns are NULLable so existing rows remain valid (they pre-date the
chain). The chain is verified by recomputation against NULL hashes treating
the first non-NULL row as a fresh genesis — see ``src.audit.chain``.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_week3_audit_hmac_chain"
down_revision: Union[str, None] = "0002_week2_audit_and_recommendations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("audit_log", sa.Column("agent_id", sa.String(length=255), nullable=True))
    op.add_column("audit_log", sa.Column("tool_name", sa.String(length=255), nullable=True))
    op.add_column("audit_log", sa.Column("input_summary", sa.String(length=1024), nullable=True))
    op.add_column("audit_log", sa.Column("decision_reason", sa.String(length=2048), nullable=True))
    op.add_column("audit_log", sa.Column("hmac_hash", sa.String(length=128), nullable=True))
    op.add_column("audit_log", sa.Column("previous_hash", sa.String(length=128), nullable=True))

    op.create_index("ix_audit_log_agent_id", "audit_log", ["agent_id"])
    op.create_index("ix_audit_log_hmac_hash", "audit_log", ["hmac_hash"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_hmac_hash", table_name="audit_log")
    op.drop_index("ix_audit_log_agent_id", table_name="audit_log")
    op.drop_column("audit_log", "previous_hash")
    op.drop_column("audit_log", "hmac_hash")
    op.drop_column("audit_log", "decision_reason")
    op.drop_column("audit_log", "input_summary")
    op.drop_column("audit_log", "tool_name")
    op.drop_column("audit_log", "agent_id")
