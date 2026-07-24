# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Shared fixtures for the Project Aegis integration tests.

Each test gets a fresh in-memory SQLite database. The module-level
``src.database.SessionLocal`` is monkeypatched to a test factory bound to that
database, so every endpoint (which uses ``Depends(get_db)``) and the webhook's
background scan (which late-imports ``SessionLocal``) all hit the same test DB.

OpenA2A is forced into its mocked path so tests never shell out to a real CLI.
A deterministic ``AEGIS_AUDIT_HMAC_SECRET`` is set so the hash-chain is stable
across test runs.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import src.database as db_mod
from src import models  # noqa: F401 — register models on Base.metadata
from src.database import Base
from src.main import app
from src.models import Policy
from src.orchestrator import opena2a_scanner

# Deterministic HMAC secret for stable chain verification in tests.
os.environ.setdefault("AEGIS_AUDIT_HMAC_SECRET", "test-hmac-secret-fixed")


@pytest.fixture()
def session_factory(monkeypatch):
    """Create an isolated in-memory SQLite DB and patch SessionLocal to it."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    monkeypatch.setattr(db_mod, "SessionLocal", factory)
    # Deterministic mocked scans: never invoke a real opena2a CLI in tests.
    monkeypatch.setattr(opena2a_scanner, "_opena2a_available", lambda: False)

    yield factory

    Base.metadata.drop_all(engine)


@pytest.fixture()
def client(session_factory):
    """A TestClient backed by the isolated test DB.

    Using ``with TestClient(app)`` runs the lifespan so ``app.state.policy_manager``
    is created and the event loop is bound — required for WebSocket tests.
    """
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def seeded_policies(session_factory):
    """Insert the default Week 2 policy set directly via the test session."""
    db = session_factory()
    try:
        db.add_all(
            [
                Policy(
                    name="block-unauthorized-inference-servers",
                    description="Block unauthorized inference servers.",
                    action="block",
                    model_names=["vLLM", "Triton"],
                    is_active=True,
                ),
                Policy(
                    name="allow-approved-models",
                    description="Allow approved open-weight models.",
                    action="allow",
                    model_names=["llama3", "mistral"],
                    is_active=True,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()
