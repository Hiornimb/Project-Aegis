# Copyright (c) 2026 Hxeleon.
# SPDX-License-Identifier: Apache-2.0

"""Alembic environment for Project Aegis.

Reads the database URL from the ``DB_URL`` environment variable (falling back
to the value in ``alembic.ini``) and uses the application's declarative
``Base.metadata`` for autogenerate support.
"""
from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Ensure the backend package (src) is importable.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database import Base  # noqa: E402
from src import models  # noqa: F401, E402  (register models on Base.metadata)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override the ini URL with the runtime env var if present.
# Mirror src.database._resolve_database_url so that a single DATABASE_URL
# (the variable Render injects for its PostgreSQL service, and the one the app
# prefers) is enough for migrations too. A bare `postgresql://` URL is
# rewritten to `postgresql+psycopg://` so the installed psycopg (v3) driver is
# used.
def _resolve_db_url() -> str | None:
    url = os.getenv("DATABASE_URL") or os.getenv("DB_URL")
    if url and url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


db_url = _resolve_db_url()
if db_url:
    config.set_main_option("sqlalchemy.url", db_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
