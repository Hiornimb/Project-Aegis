# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Seed default governance policies into the database.

Idempotent: policies that already exist (by name) are left untouched. Run on
first startup (Docker entrypoint) or manually via `make seed`.

Default policy set:
    1. block-unauthorized-inference-servers
       Block inference servers that are not on the approved allow-list.
       model_names: ["vLLM", "Triton"], action: block
    2. allow-approved-models
       Allow inference for explicitly approved open-weight models.
       model_names: ["llama3", "mistral"], action: allow
"""

from __future__ import annotations

import logging
import sys

from sqlalchemy import select

from src.database import SessionLocal
from src.models import Policy

logger = logging.getLogger("aegis.seed")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    stream=sys.stdout,
)

DEFAULT_POLICIES = [
    {
        "name": "block-unauthorized-inference-servers",
        "description": (
            "Block inference servers (vLLM, Triton) that are not explicitly "
            "approved. These frameworks can expose unguarded model endpoints."
        ),
        "action": "block",
        "model_names": ["vLLM", "Triton"],
        "is_active": True,
    },
    {
        "name": "allow-approved-models",
        "description": "Allow inference for explicitly approved open-weight models.",
        "action": "allow",
        "model_names": ["llama3", "mistral"],
        "is_active": True,
    },
]


def seed_policies() -> int:
    """Insert any missing default policies. Returns the number inserted."""
    db = SessionLocal()
    inserted = 0
    try:
        for spec in DEFAULT_POLICIES:
            exists = db.scalar(select(Policy).where(Policy.name == spec["name"]))
            if exists is not None:
                logger.info(
                    "Policy '%s' already exists (id=%s) — skipping.", spec["name"], exists.id
                )
                continue
            policy = Policy(**spec)
            db.add(policy)
            db.commit()
            db.refresh(policy)
            inserted += 1
            logger.info(
                "Seeded policy '%s' (id=%s, action=%s).", policy.name, policy.id, policy.action
            )
    finally:
        db.close()
    return inserted


def main() -> None:
    logger.info("Seeding default policies...")
    count = seed_policies()
    logger.info("Seeding complete: %d policy(ies) inserted.", count)


if __name__ == "__main__":
    main()
