"""Minimal, Alembic-free migrations: an ordered list of (version, callable(engine)).
Version 1 creates the baseline schema from the ORM metadata. Add later entries as
explicit DDL so Postgres and SQLite stay in step. TODO(prod): move to Alembic."""
from __future__ import annotations

from sqlalchemy import inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .models import Base, ReferenceReading, SchemaVersion, ScreeningRun


def _m1_baseline(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def _m2_rapid_test_strip_reading(engine: Engine) -> None:
    """Add rapid_tests.strip_reading (proposed strip-reader output). Fresh databases already have it from m1."""
    cols = {c["name"] for c in inspect(engine).get_columns("rapid_tests")}
    if "strip_reading" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE rapid_tests ADD COLUMN strip_reading JSON"))


def _m3_console_tables(engine: Engine) -> None:
    """Add reference_readings (drift input) and screening_runs (society-level engine runs).
    checkfirst makes this safe on fresh databases (m1 already created them) and on databases that have them."""
    Base.metadata.create_all(engine, tables=[ReferenceReading.__table__, ScreeningRun.__table__], checkfirst=True)


MIGRATIONS = [(1, _m1_baseline), (2, _m2_rapid_test_strip_reading), (3, _m3_console_tables)]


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
