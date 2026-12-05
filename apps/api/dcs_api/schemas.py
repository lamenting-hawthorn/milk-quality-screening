from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Shift = Literal["AM", "PM"]
Analyte = Literal["urea", "detergent", "starch", "sugar", "neutraliser", "salt"]
RapidResult = Literal["positive", "negative", "unclear"]
DocType = Literal["auto", "receipt", "register", "lab_result", "label"]


def _uuid(v: str) -> str:
    return str(uuid.UUID(v))


class CollectionIn(BaseModel):
    id: str
    device_seq: int = Field(ge=0)
    farmer_code: str = Field(min_length=1, max_length=32)
    shift: Shift
    collected_at: datetime
    quantity_l: float = Field(gt=0, le=500)
    fat_pct: float = Field(ge=0, le=15)
    snf_pct: float = Field(ge=0, le=15)
    clr: float = Field(ge=0, le=45)
    amount_inr: float | None = Field(default=None, ge=0, le=1_000_000)
    source: Literal["manual", "csv", "amcu"] = "manual"

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        return _uuid(v)

    @field_validator("collected_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("collected_at must include a timezone offset")
        return v.replace(microsecond=0)


class BatchIn(BaseModel):
    # Items are validated individually so one bad row never rejects the batch.
    records: list[dict] = Field(max_length=500)


class ActionIn(BaseModel):
    action_id: str  # client UUID => idempotent retries
    action: Literal["acknowledge", "request_retest", "lab_sample_taken", "resolve", "reopen"]
    note: str | None = Field(default=None, max_length=1000)
    sample_id: str | None = Field(default=None, max_length=64)
    resolution: Literal["cleared_on_retest", "confirmed_by_lab", "normal_variation",
                        "instrument_or_process_issue", "farmer_unreachable", "inconclusive", "other"] | None = None

    @field_validator("action_id")
    @classmethod
    def _id(cls, v: str) -> str:
        return _uuid(v)


class LabResultIn(BaseModel):
    id: str | None = None
    sample_id: str = Field(max_length=64)
    test: str = Field(max_length=60)
    method: str | None = Field(default=None, max_length=120)
    value: float | None = None
    unit: str | None = Field(default=None, max_length=20)
    outcome: Literal["within_limits", "outside_limits", "inconclusive"]
    reported_at: datetime
    lab_ref: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("reported_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("reported_at must include a timezone offset")
        return v


class SampleIn(BaseModel):
    sample_id: str | None = Field(default=None, max_length=64)
    farmer_code: str | None = None
    record_id: str | None = None
    note: str | None = None


class FarmerIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=20)
    language: Literal["en", "hi", "gu"] = "en"
    notify_consent: bool = False
    society_id: str | None = None  # union_qa only
