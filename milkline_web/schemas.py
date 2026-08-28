"""Strict public request models for MilkLine's same-origin API."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
Identifier = Annotated[str, StringConstraints(pattern=ID_PATTERN, max_length=64)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EmptyRequest(StrictModel):
    pass


class ScreenRequest(StrictModel):
    validation_version: str = Field(pattern=ID_PATTERN, max_length=64)


class DraftRequest(StrictModel):
    run_id: str = Field(pattern=ID_PATTERN, max_length=64)
    evidence_version: str = Field(pattern=ID_PATTERN, max_length=64)
    action: Literal["controlled_resample"]
    reason: str = Field(min_length=1, max_length=500)


class CancelDraftRequest(StrictModel):
    capability: str = Field(min_length=40, max_length=4096)


class ApprovalRequest(StrictModel):
    capability: str = Field(min_length=40, max_length=4096)
    agent_proposal: str = Field(min_length=1, max_length=500)
    human_decision: str = Field(min_length=1, max_length=500)


class ResetRequest(StrictModel):
    confirmation: Literal["RESET_SYNTHETIC_DEMO"]
