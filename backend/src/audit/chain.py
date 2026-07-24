# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Tamper-evident audit trail via an HMAC-SHA256 hash-chain.

Chain construction (server-side, canonical)
-------------------------------------------
Each :class:`~src.models.AuditLog` row stores:

* ``previous_hash`` — the ``hmac_hash`` of the immediately preceding row
  (ordered by ``id``), or ``GENESIS_HASH`` for the first row.
* ``hmac_hash`` — ``HMAC-SHA256(secret, previous_hash + "|" + canonical_data)``
  hex-encoded, where ``canonical_data`` is a stable JSON serialization of the
  row's auditable fields (``action``, ``model_name``, ``agent_id``,
  ``tool_name``, ``input_summary``, ``decision_reason``, ``timestamp``).

Because every row's hash depends on the previous row's hash, modifying,
deleting, or reordering any stored row breaks the chain at that point —
detected by :func:`verify_chain`.

The secret is held only by the backend (``AEGIS_AUDIT_HMAC_SECRET``); agents
submit raw audit events and the server computes the chain, which keeps the
secret off every client and makes the stored trail authoritative.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import settings
from src.models import AuditLog

# Genesis hash for the first row in the chain (64 hex zeros).
GENESIS_HASH = "0" * 64


def _canonical(data: dict[str, Any]) -> str:
    """Stable, sorted-key JSON serialization for hash determinism."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def _entry_payload(
    *,
    action: str,
    model_name: str | None,
    agent_id: str | None,
    tool_name: str | None,
    input_summary: str | None,
    decision_reason: str | None,
    timestamp: str,
) -> str:
    """Canonical string of the auditable fields included in the HMAC input."""
    return _canonical(
        {
            "action": action,
            "model_name": model_name,
            "agent_id": agent_id,
            "tool_name": tool_name,
            "input_summary": input_summary,
            "decision_reason": decision_reason,
            "timestamp": timestamp,
        }
    )


def compute_hash(previous_hash: str, entry: dict[str, Any]) -> str:
    """Compute the HMAC-SHA256 hash for one entry given its predecessor's hash.

    Args:
        previous_hash: The ``hmac_hash`` of the preceding row (or
            :data:`GENESIS_HASH`).
        entry: Dict with keys ``action``, ``model_name``, ``agent_id``,
            ``tool_name``, ``input_summary``, ``decision_reason``,
            ``timestamp`` (ISO-8601 string).
    """
    payload = _entry_payload(
        action=entry["action"],
        model_name=entry.get("model_name"),
        agent_id=entry.get("agent_id"),
        tool_name=entry.get("tool_name"),
        input_summary=entry.get("input_summary"),
        decision_reason=entry.get("decision_reason"),
        timestamp=entry["timestamp"],
    )
    message = f"{previous_hash}|{payload}".encode()
    return hmac.new(settings.hmac_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _timestamp_str(ts: datetime) -> str:
    """ISO-8601 string with timezone awareness (UTC if naive)."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC).isoformat()


def _entry_dict_from_row(row: AuditLog) -> dict[str, Any]:
    return {
        "action": row.action,
        "model_name": row.model_name,
        "agent_id": row.agent_id,
        "tool_name": row.tool_name,
        "input_summary": row.input_summary,
        "decision_reason": row.decision_reason,
        "timestamp": _timestamp_str(row.timestamp),
    }


def get_last_hash(db: Session) -> str:
    """Return the ``hmac_hash`` of the most recent audit row, or the genesis
    hash when the table is empty."""
    last = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).first()
    if last is None or last.hmac_hash is None:
        return GENESIS_HASH
    return last.hmac_hash


def append_to_chain(
    db: Session,
    record: AuditLog,
) -> AuditLog:
    """Attach ``previous_hash`` + ``hmac_hash`` to a not-yet-committed AuditLog
    row and return it. The caller is responsible for ``db.add``/``commit``.

    The previous hash is read from the DB *before* the new row is flushed so
    concurrent inserts serialize via the row's autoincrement ``id``; callers
    that need strict single-writer guarantees should wrap this in a
    transaction / advisory lock.
    """
    previous_hash = get_last_hash(db)
    record.previous_hash = previous_hash
    # timestamp may be server_default (set on flush); use now() for the hash so
    # the chain is computable before flush. The stored timestamp and the hash
    # input use the same value.
    record.timestamp = record.timestamp or datetime.now(UTC)
    record.hmac_hash = compute_hash(previous_hash, _entry_dict_from_row(record))
    return record


@dataclass(frozen=True)
class ChainVerification:
    """Result of verifying the audit hash-chain."""

    valid: bool
    total: int
    broken_at: int | None  # id of the first row whose hash does not verify
    first_id: int | None
    last_id: int | None


def verify_chain(db: Session) -> ChainVerification:
    """Verify the integrity of the entire audit chain.

    Walks the rows in ``id`` order, recomputing each ``hmac_hash`` from its
    stored ``previous_hash`` + auditable fields, and checking that each row's
    ``previous_hash`` equals the prior row's ``hmac_hash``. Returns the first
    broken id (if any).
    """
    rows: Iterable[AuditLog] = list(db.scalars(select(AuditLog).order_by(AuditLog.id.asc())).all())
    expected_prev = GENESIS_HASH
    total = 0
    first_id: int | None = None
    last_id: int | None = None

    for row in rows:
        total += 1
        if first_id is None:
            first_id = row.id
        last_id = row.id

        # 1) Linkage: this row's previous_hash must equal the prior row's hash.
        if row.previous_hash != expected_prev:
            return ChainVerification(
                valid=False,
                total=total,
                broken_at=row.id,
                first_id=first_id,
                last_id=last_id,
            )
        # 2) Content: recompute this row's hash from its stored fields.
        recomputed = compute_hash(expected_prev, _entry_dict_from_row(row))
        if not hmac.compare_digest(recomputed, row.hmac_hash or ""):
            return ChainVerification(
                valid=False,
                total=total,
                broken_at=row.id,
                first_id=first_id,
                last_id=last_id,
            )
        expected_prev = row.hmac_hash or ""

    return ChainVerification(
        valid=True, total=total, broken_at=None, first_id=first_id, last_id=last_id
    )
