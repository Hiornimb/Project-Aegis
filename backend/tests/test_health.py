# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Smoke tests that don't require a live database.

The policies endpoint is exercised with a mocked DB session via FastAPI's
dependency-override mechanism, so the suite runs anywhere without Postgres.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from src.database import get_db
from src.main import app
from src.models import Policy


def _override_db(mock_session: MagicMock):
    def _yield():
        yield mock_session

    return _yield


def test_health() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_policies_returns_list_with_mock_db() -> None:
    mock_db = MagicMock()
    # list_policies does: db.scalars(select(...)).all() -> list(...)
    mock_db.scalars.return_value.all.return_value = [
        Policy(
            id=1,
            name="block-shell",
            description="d",
            action="block",
            model_names=[],
            is_active=True,
            created_at=datetime.now(UTC),
        )
    ]
    app.dependency_overrides[get_db] = _override_db(mock_db)
    try:
        client = TestClient(app)
        resp = client.get("/api/policies")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["name"] == "block-shell"
        assert data[0]["action"] == "block"
    finally:
        app.dependency_overrides.clear()


def test_create_policy_with_mock_db() -> None:
    mock_db = MagicMock()
    # The policy service runs a conflict check (db.scalars(...).all()) before
    # committing; return an empty list so no conflict is detected.
    mock_db.scalars.return_value.all.return_value = []

    def _commit():
        # Simulate the ORM assigning a primary key on commit.
        pass

    def _refresh(obj):
        obj.id = 42
        obj.created_at = datetime.now(UTC)

    mock_db.commit.side_effect = _commit
    mock_db.refresh.side_effect = _refresh

    app.dependency_overrides[get_db] = _override_db(mock_db)
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/policies",
            json={
                "name": "allow-wikipedia",
                "description": "allow lookups",
                "action": "allow",
                "model_names": [],
                "is_active": True,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "allow-wikipedia"
        assert data["action"] == "allow"
        assert data["id"] == 42
    finally:
        app.dependency_overrides.clear()
