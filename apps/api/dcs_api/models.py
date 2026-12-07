"""ORM models. Every tenant-owned table carries union_id and society_id so that
every query can (and must) be scoped; see security.scoped()."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Always store UTC; always return tz-aware UTC (SQLite drops tzinfo)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):  # noqa: ANN001
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime not allowed")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):  # noqa: ANN001
        return None if value is None else value.replace(tzinfo=timezone.utc)


class Base(DeclarativeBase):
    pass


class SchemaVersion(Base):
    __tablename__ = "schema_version"
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Union(Base):
    __tablename__ = "unions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))


class Society(Base):
    __tablename__ = "societies"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    __table_args__ = (UniqueConstraint("union_id", "code"),)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"), index=True)
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    label: Mapped[str] = mapped_column(String(100))


class ApiKey(Base):
    """Keys are random 256-bit tokens; only their SHA-256 is stored.
    TODO(prod): replace with SSO/OIDC for humans, short-lived device credentials, rotation + revocation UI."""

    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(20))  # device | dcs_secretary | union_qa | lab
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str | None] = mapped_column(ForeignKey("societies.id"), nullable=True)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    label: Mapped[str] = mapped_column(String(100), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Farmer(Base):
    __tablename__ = "farmers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"), index=True)
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    language: Mapped[str] = mapped_column(String(5), default="en")  # en | hi | gu
    # TODO(prod, DPDP): replace with a proper consent-record table (purpose, notice version,
    # timestamp, withdrawal, who captured it). This boolean is only a gate for the stub notifier.
    notify_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("society_id", "code"),)


class CollectionRecord(Base):
    __tablename__ = "collection_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # client-generated UUID
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"))
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"))
    farmer_code: Mapped[str] = mapped_column(String(32))
    shift: Mapped[str] = mapped_column(String(2))  # AM | PM
    collected_at: Mapped[datetime] = mapped_column(UTCDateTime)
    day: Mapped[date] = mapped_column(Date)  # society-local calendar day
    device_seq: Mapped[int] = mapped_column(Integer)
    quantity_l: Mapped[float] = mapped_column(Float)
    fat_pct: Mapped[float] = mapped_column(Float)
    snf_pct: Mapped[float] = mapped_column(Float)
    clr: Mapped[float] = mapped_column(Float)
    amount_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # manual | csv | amcu
    payload_digest: Mapped[str] = mapped_column(String(64))
    chain_index: Mapped[int] = mapped_column(Integer)  # server-side order of acceptance, per device
    prev_hash: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (
        UniqueConstraint("device_id", "chain_index"),
        UniqueConstraint("device_id", "device_seq"),
        Index("ix_coll_soc_day", "society_id", "day"),
        Index("ix_coll_farmer", "society_id", "farmer_id", "collected_at"),
    )


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"))
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"))
    record_id: Mapped[str] = mapped_column(ForeignKey("collection_records.id"))
    day: Mapped[date] = mapped_column(Date)
    shift: Mapped[str] = mapped_column(String(2))
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))  # info | watch | review
    score: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="open")
    resolution: Mapped[str | None] = mapped_column(String(30), nullable=True)
    sample_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scorer: Mapped[str] = mapped_column(String(60))
    scorer_version: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (
        UniqueConstraint("record_id", "scorer", "kind"),
        Index("ix_alert_soc_day", "society_id", "day"),
    )


class AlertEvent(Base):
    __tablename__ = "alert_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)  # client action_id
    alert_id: Mapped[str] = mapped_column(ForeignKey("alerts.id"), index=True)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"))
    action: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_key_id: Mapped[str] = mapped_column(String(36))
    actor_role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class RapidTest(Base):
    __tablename__ = "rapid_tests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # client UUID
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    farmer_id: Mapped[str | None] = mapped_column(ForeignKey("farmers.id"), nullable=True)
    farmer_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    record_id: Mapped[str | None] = mapped_column(ForeignKey("collection_records.id"), nullable=True)
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("alerts.id"), nullable=True)
    analyte: Mapped[str] = mapped_column(String(20))
    result: Mapped[str] = mapped_column(String(10))  # positive | negative | unclear
    tested_at: Mapped[datetime] = mapped_column(UTCDateTime)
    kit_lot: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    photo_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    photo_content_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payload_digest: Mapped[str] = mapped_column(String(64))
    created_by_key: Mapped[str] = mapped_column(String(36))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Machine PROPOSAL from the strip reader (vision package), stored beside the human-entered `result`.
    # Never overwrites `result`; null when not requested / no photo / reader unavailable.
    strip_reading: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Sample(Base):
    __tablename__ = "samples"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    sample_id: Mapped[str] = mapped_column(String(64))  # human-facing label on the bottle
    farmer_id: Mapped[str | None] = mapped_column(ForeignKey("farmers.id"), nullable=True)
    record_id: Mapped[str | None] = mapped_column(ForeignKey("collection_records.id"), nullable=True)
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("alerts.id"), nullable=True)
    taken_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    taken_by_key: Mapped[str] = mapped_column(String(36))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (UniqueConstraint("union_id", "sample_id"),)


class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    sample_pk: Mapped[str] = mapped_column(ForeignKey("samples.id"), index=True)
    sample_id: Mapped[str] = mapped_column(String(64))
    test: Mapped[str] = mapped_column(String(60))  # e.g. "urea", "added water (freezing point)"
    method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    outcome: Mapped[str] = mapped_column(String(15))  # within_limits | outside_limits | inconclusive
    reported_at: Mapped[datetime] = mapped_column(UTCDateTime)
    lab_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_key: Mapped[str] = mapped_column(String(36))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditLog(Base):
    """Append-only (no update/delete endpoints exist).
    TODO(prod): hash-chain this table too, ship to WORM storage."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    union_id: Mapped[str] = mapped_column(String(36), index=True)
    society_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    actor_key_id: Mapped[str] = mapped_column(String(36))
    actor_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(40))
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class Notification(Base):
    """Outbox for the stub notifier. Nothing is ever sent by this scaffold."""

    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"))
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    farmer_id: Mapped[str] = mapped_column(ForeignKey("farmers.id"))
    record_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    channel: Mapped[str] = mapped_column(String(12))
    language: Mapped[str] = mapped_column(String(5))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ReferenceReading(Base):
    """A lab or plant reference reading for the same milk as one collection record.

    Drift detection (experiments/drift.py, M4) compares the analyser values stored on the record with these
    values. One row holds at most one reference per record and source."""

    __tablename__ = "reference_readings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"), index=True)
    society_id: Mapped[str] = mapped_column(ForeignKey("societies.id"), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    record_id: Mapped[str] = mapped_column(ForeignKey("collection_records.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(10))  # lab | plant
    ref_fat_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_snf_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    lab_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_key: Mapped[str] = mapped_column(String(36))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("record_id", "source"), Index("ix_ref_soc_day", "society_id", "day"))


class ScreeningRun(Base):
    """One run of the society-level screening engine (pipeline.py) on one monthly workbook of one union.

    `month_stats` keeps the compact monthly statistics that later runs use as history, so baselines build up
    exactly as in pipeline.run_pipeline. `result` holds the JSON that the console shows."""

    __tablename__ = "screening_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    union_id: Mapped[str] = mapped_column(ForeignKey("unions.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued | running | done | failed
    filename: Mapped[str] = mapped_column(String(200))
    facility: Mapped[str] = mapped_column(String(60))
    file_year: Mapped[int] = mapped_column(Integer)
    file_month: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    file_sha256: Mapped[str] = mapped_column(String(64))
    created_by_key: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    month_stats: Mapped[list | None] = mapped_column(JSON, nullable=True)
