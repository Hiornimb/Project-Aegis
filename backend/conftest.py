# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""Pytest configuration for Project Aegis backend.

Default the database URL to an in-memory SQLite database so the suite runs
anywhere without Postgres. Integration tests (``tests/test_integration.py``)
build their own isolated SQLite engine and monkeypatch
``src.database.SessionLocal``; the value here only prevents the module-level
engine from pointing at a Postgres instance that may not exist in CI.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure `src` is importable when running pytest from the backend dir.
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Provide a safe default DB_URL for tests that import database.py. Integration
# tests override SessionLocal themselves; this just avoids a Postgres engine.
os.environ.setdefault("DB_URL", "sqlite:///:memory:")
