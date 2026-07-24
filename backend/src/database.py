# Copyright (c) 2026 Project Aegis.
# SPDX-License-Identifier: Apache-2.0

"""Database connection, session management, and Base model for Project Aegis.

The database URL is resolved from (in priority order):

    1. ``DATABASE_URL`` environment variable
    2. ``DB_URL`` environment variable (kept for Week 1 backward compatibility)
    3. A localhost PostgreSQL default

A bare ``postgresql://`` URL (as written in ``.env.example``) is rewritten to
``postgresql+psycopg://`` so it uses the installed ``psycopg`` (v3) driver.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

_DEFAULT_DB_URL = "postgresql+psycopg://aegis:aegis_password@localhost:5432/aegis_governance"


def _resolve_database_url() -> str:
    """Resolve and normalize the database URL from the environment."""
    url = os.getenv("DATABASE_URL") or os.getenv("DB_URL") or _DEFAULT_DB_URL
    # SQLAlchemy needs an explicit driver for PostgreSQL. Rewrite a bare
    # `postgresql://` (as used in .env.example) to `postgresql+psycopg://`.
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


DATABASE_URL = _resolve_database_url()

# SQLite is used by the test suite (in-memory). The pool settings below are
# PostgreSQL-oriented; SQLite uses its default pool.
_is_sqlite = DATABASE_URL.startswith("sqlite")

_engine_kwargs: dict[str, Any] = {"future": True}
if not _is_sqlite:
    _engine_kwargs.update(pool_pre_ping=True, pool_size=5, max_overflow=10)

engine: Engine = create_engine(DATABASE_URL, **_engine_kwargs)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
    future=True,
)


class Base(DeclarativeBase):
    """Declarative base shared by all SQLAlchemy models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a scoped DB session.

    The session is created from the module-level ``SessionLocal`` factory at
    call time, so tests that monkeypatch ``src.database.SessionLocal`` are
    picked up automatically by every endpoint that depends on ``get_db``.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
