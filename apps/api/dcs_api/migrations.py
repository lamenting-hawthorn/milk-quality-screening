"""Minimal, Alembic-free migrations: an ordered list of (version, callable(engine)).
Version 1 creates the baseline schema from the ORM metadata. Add later entries as
explicit DDL so Postgres and SQLite stay in step. TODO(prod): move to Alembic."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .models import Base, SchemaVersion


def _m1_baseline(engine: Engine) -> None:
    Base.metadata.create_all(engine)


MIGRATIONS = [(1, _m1_baseline)]


def migrate(engine: Engine) -> int:
    Base.metadata.create_all(engine, tables=[SchemaVersion.__table__])
    with Session(engine) as s:
        applied = set(s.scalars(select(SchemaVersion.version)))
        for version, fn in MIGRATIONS:
            if version in applied:
                continue
            fn(engine)
            s.add(SchemaVersion(version=version))
            s.commit()
        return max([v for v, _ in MIGRATIONS])
