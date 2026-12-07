"""Response models. They define the API contract, and the console builds its TypeScript types from them
(`apps/console`, `npm run gen:api`). A change here changes the OpenAPI schema; the CI check on the generated
file fails until the console types are regenerated."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas import _uuid

Role = Literal["device", "dcs_secretary", "union_qa", "lab"]
AlertStatus = Literal["open", "acknowledged", "retest_pending", "lab_pending", "resolved"]
AlertAction = Literal["acknowledge", "request_retest", "lab_sample_taken", "resolve", "reopen"]
Severity = Literal["info", "watch", "review"]
MilkClass = Literal["cow", "mixed", "buffalo"]


# ---------------------------------------------------------------- existing endpoints (shapes unchanged)
class MeOut(BaseModel):
    role: Role
    union_id: str
    society_id: str | None
    device_id: str | None
    society_name: str | None
    enabled_report_providers: list[str]


class FarmerOut(BaseModel):
    id: str
    society_id: str
    code: str
    name: str
    phone: str | None
    language: Literal["en", "hi", "gu"]
    notify_consent: bool
    active: bool


class FarmerCodeOut(BaseModel):
    """Codes only. No name and no phone number reach the browser through this shape."""

    id: str
    society_id: str
    code: str
    language: Literal["en", "hi", "gu"]
    notify_consent: bool = Field(description="True when the farmer agreed to receipt messages. The send route checks it again.")


class DecisionLayerOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    priority: int
    next_action: Literal["re_test", "lab_sample", "monitor"]
    confidence: float
    escalate_to_human: bool
    lowered: bool = False
    engine_priority: int | None = None
    engine_next_action: str | None = None
    backend: str | None = None
    model_version: str | None = None
    degraded: bool = False
    notes: list[str] = Field(default_factory=list)
    policy_version: str | None = None


class AlertEventOut(BaseModel):
    id: str
    action: AlertAction
    from_: AlertStatus = Field(alias="from")
    to: AlertStatus
    note: str | None
    actor_role: Role
    at: str

    model_config = ConfigDict(populate_by_name=True)


class AlertOut(BaseModel):
    id: str
    society_id: str
    farmer_id: str
    record_id: str
    day: str
    shift: Literal["AM", "PM"]
    kind: str
    severity: Severity
    score: float
    message: str
    details: dict[str, Any]
    status: AlertStatus
    resolution: str | None
    sample_id: str | None
    scorer: str
    scorer_version: str
    decision: DecisionLayerOut | None
    created_at: str
    updated_at: str
    events: list[AlertEventOut] | None = None
    idempotent_replay: bool | None = None


class CollectionOut(BaseModel):
    id: str
    society_id: str
    device_id: str
    farmer_code: str
    shift: Literal["AM", "PM"]
    collected_at: str
    day: str
    device_seq: int
    quantity_l: float
    fat_pct: float
    snf_pct: float
    clr: float
    amount_inr: float | None
    source: str
    chain_index: int
    record_hash: str
    received_at: str


class ChainProblem(BaseModel):
    chain_index: int
    id: str
    problem: str


class ChainReportOut(BaseModel):
    device_id: str
    ok: bool
    records: int
    head_hash: str
    problems: list[ChainProblem]
    missing_device_seqs: list[int]


class ProposedReadingOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    agrees_with_entered_result: bool | None = None


class RapidTestOut(BaseModel):
    id: str
    society_id: str
    farmer_code: str | None
    record_id: str | None
    alert_id: str | None
    analyte: str
    result: Literal["positive", "negative", "unclear"]
    tested_at: str
    kit_lot: str | None
    note: str | None
    has_photo: bool
    photo_sha256: str | None
    proposed_reading: ProposedReadingOut | None


class SampleOut(BaseModel):
    id: str
    sample_id: str
    society_id: str
    alert_id: str | None
    record_id: str | None
    taken_at: str


class LabResultOut(BaseModel):
    id: str
    sample_id: str
    society_id: str
    test: str
    method: str | None
    value: float | None
    unit: str | None
    outcome: Literal["within_limits", "outside_limits", "inconclusive"]
    reported_at: str
    lab_ref: str | None
    note: str | None


class LabResultCreated(BaseModel):
    id: str
    sample_id: str
    duplicate: bool | None = None


class AuditOut(BaseModel):
    id: int
    at: str
    actor_role: Role
    action: str
    entity_type: str
    entity_id: str | None
    society_id: str | None
    detail: dict[str, Any]


class ReceiptOut(BaseModel):
    record_id: str
    farmer_code: str
    lang: str
    text: str
    chars: int
    sms_segments_estimate: int
    translation_review: str
    status: str | None = None


# ---------------------------------------------------------------- GET /v1/overview
class CountBy(BaseModel):
    key: str
    count: int


class DayCases(BaseModel):
    day: str
    urgent: int
    high: int
    medium: int
    low: int


class AttentionItem(BaseModel):
    id: str
    society_id: str
    society_name: str
    priority: int
    status: AlertStatus
    escalated: bool
    kind: str
    reason_codes: list[str]
    day: str
    score: float
    confidence: float | None = Field(description="Confidence of the decision layer, 0 to 1. Null without a decision.")
    updated_at: str


class LabConfirmation(BaseModel):
    rate: float | None = Field(description="Share of resolved cases with a lab sample that the lab confirmed")
    resolved_with_sample: int


class OverviewOut(BaseModel):
    days: int
    since: date
    until: date
    total_cases: int
    active_cases: int
    needs_attention_count: int
    escalations: int = Field(description="Active cases that the decision layer sent to a person")
    by_priority: list[CountBy] = Field(description="Keys 5 (urgent) down to 1 (minimal)")
    by_status: list[CountBy]
    lab_confirmation: LabConfirmation
    median_hours_to_resolve: float | None
    cases_per_day: list[DayCases]
    needs_attention: list[AttentionItem]


# ---------------------------------------------------------------- GET /v1/societies
class SocietyOut(BaseModel):
    id: str
    code: str
    name: str
    milk_class: MilkClass | None
    milk_class_source: Literal["supplied", "inferred", "inferred_from_records"] | None
    analyser_ids: list[str]
    member_farmers: int
    readings: int
    alerts: int
    alert_rate_per_1000: float | None
    baseline_readings: int
    baseline_alerts: int
    baseline_rate_per_1000: float | None
    rate_vs_baseline: float | None = Field(description="Window rate divided by baseline rate. Null when the baseline has no alerts.")
    baseline_status: Literal["ok", "insufficient"]
    last_collection_at: str | None


class SocietiesOut(BaseModel):
    days: int
    baseline_days: int
    min_baseline_readings: int
    societies: list[SocietyOut]


# ---------------------------------------------------------------- GET /v1/devices
class DeviceChain(BaseModel):
    ok: bool
    records: int
    head_hash: str
    problem_count: int


class DeviceOut(BaseModel):
    id: str
    label: str
    society_id: str
    society_code: str
    society_name: str
    last_sync: str | None
    last_collected_at: str | None
    records: int
    max_device_seq: int | None
    missing_seq_count: int
    missing_seqs: list[int] = Field(description="First 50 missing sequence numbers")
    chain: DeviceChain


class DevicesOut(BaseModel):
    devices: list[DeviceOut]


# ---------------------------------------------------------------- reference readings and GET /v1/drift
class ReferenceReadingIn(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    society_code: str = Field(min_length=1, max_length=32)
    farmer_code: str = Field(min_length=1, max_length=32)
    day: date
    shift: Literal["AM", "PM"]
    source: Literal["lab", "plant"] = "lab"
    ref_fat_pct: float | None = Field(default=None, ge=0, le=15, allow_inf_nan=False)
    ref_snf_pct: float | None = Field(default=None, ge=0, le=15, allow_inf_nan=False)
    lab_ref: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("id")
    @classmethod
    def _id(cls, v: str | None) -> str | None:
        return None if v is None else _uuid(v)


class ReferenceReadingOut(BaseModel):
    id: str
    society_id: str
    society_code: str
    record_id: str
    day: str
    source: str
    ref_fat_pct: float | None
    ref_snf_pct: float | None
    lab_ref: str | None
    duplicate: bool | None = None


class DriftPoint(BaseModel):
    date: str
    bias: float = Field(description="Daily mean of analyser minus reference, in percentage points")


class DriftUnitOut(BaseModel):
    unit: str
    society_id: str
    society_code: str
    society_name: str
    device_id: str
    device_label: str
    metric: Literal["fat", "snf"]
    days_observed: int
    pairs: int
    sigma: float | None
    threshold: float
    overall_mean_bias: float | None
    flagged: bool
    detection_date: str | None
    onset_estimate_date: str | None
    days_onset_to_detection: int | None
    bias_estimate: float | None
    ci_low: float | None
    ci_high: float | None
    prob_exceeds_threshold: float | None
    series: list[DriftPoint]


class DriftOut(BaseModel):
    method: Literal["cusum"]
    days: int
    thresholds: dict[str, float]
    pairs_total: int
    units: list[DriftUnitOut]
    caveat: str


# ---------------------------------------------------------------- screening runs
RunStatus = Literal["queued", "running", "done", "failed"]


class RunSummary(BaseModel):
    id: str
    status: RunStatus
    filename: str
    facility: str
    file_year: int
    file_month: int
    size_bytes: int
    created_at: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    mode: Literal["detection", "seed_only"] | None = None
    rows_seen: int | None = None
    accepted_rows: int | None = None
    rejected_rows: int | None = None
    review_case_count: int | None = None


class RejectedRow(BaseModel):
    source_row: int
    reason: str
    dcs: str | None
    society_name: str | None
    date: str | None
    shift: str | None


class RunCase(BaseModel):
    case_id: str
    scope: Literal["SOCIETY", "FACILITY", "ROUTE"]
    pattern: str | None
    dcs: str | None
    society_name: str
    screening_date: str
    shift: str
    category: str
    priority: str
    next_step: str
    vehicle: str | None
    societies_affected: int
    pct_flagged: float | None
    society_id: str | None = Field(description="The society in this union whose code equals the DCS number, if any")
    alert_ids: list[str] = Field(description="Open console cases of that society on that day, if any")


class RouteCell(BaseModel):
    dcs: str
    society_name: str
    clustered: bool


class RouteRow(BaseModel):
    vehicle: str
    societies: list[RouteCell]
    clustered: bool
    case_ids: list[str]
    pct_flagged: float | None


class CommonModeShift(BaseModel):
    case_id: str
    screening_date: str
    shift: str
    channel: str | None
    direction: str | None
    statistic: float | None
    shift_pct: float | None


class RunSociety(BaseModel):
    dcs: str
    society_name: str
    vehicle: str | None
    milk_class: MilkClass | None
    milk_class_source: str | None
    records: int
    flagged: int


class RunDetail(RunSummary):
    rejection_counts: dict[str, int] = Field(default_factory=dict)
    methodology_version: str | None = None
    disclaimer: str | None = None
    rejected: list[RejectedRow] = Field(default_factory=list)
    rejected_truncated: bool = False
    review_cases: list[RunCase] = Field(default_factory=list)
    facility_clusters: list[RunCase] = Field(default_factory=list)
    route_clusters: list[RunCase] = Field(default_factory=list)
    common_mode_shifts: list[CommonModeShift] = Field(default_factory=list)
    routes: list[RouteRow] = Field(default_factory=list)
    societies: list[RunSociety] = Field(default_factory=list)


class RunsOut(BaseModel):
    runs: list[RunSummary]


# ---------------------------------------------------------------- GET /healthz
class HealthOut(BaseModel):
    ok: bool
    version: str
    scorer: str
    decision_backend: str


class FactUsedOut(BaseModel):
    id: str
    label: str
    value: Any | None = None
    unit: str | None = None
    source: str
    display: str


class ReportProvenanceOut(BaseModel):
    model_config = ConfigDict(extra="allow")
    provider: str
    model: str | None = None
    mode: str
    attempts: int
    fallback_reason: str | None = None
    data_leaves_host: bool
    report_type: str


class ReportOut(BaseModel):
    """A generated report. `markdown` is the text. Every number in it has a row in `facts_used`."""

    report_type: Literal["case", "monthly"]
    lang: str
    title: str
    markdown: str
    review_status: str
    provenance: ReportProvenanceOut
    facts_used: list[FactUsedOut]


class VisionField(BaseModel):
    """One proposed value. `status` is ok, review or missing. A person confirms every field that is not ok."""

    model_config = ConfigDict(extra="allow")
    value: Any | None = None
    raw_text: str | None = None
    confidence: float = 0.0
    status: Literal["ok", "review", "missing"] = "missing"
    issues: list[str] = Field(default_factory=list)
    bbox: list[float] | None = None


class ExtractionOut(BaseModel):
    """Proposed values only. Nothing is saved. A person confirms each flagged field before anything is stored."""

    model_config = ConfigDict(extra="allow")
    schema_version: str | int | None = None
    doc_type: str
    status: str = "proposed"
    requires_confirmation: bool = True
    disclaimer: str | None = None
    backend: str
    ocr_latency_ms: float | None = None
    proposed: dict[str, Any] = Field(default_factory=dict)
    fields: dict[str, VisionField] = Field(default_factory=dict)
    rows: list[dict[str, VisionField]] = Field(default_factory=list)
    summary: Any | None = None
    review_fields: list[Any] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    photo_sha256: str


_ = (datetime,)  # keep the import for annotations on Python 3.11
