export type Source = "manual" | "webmcp" | "system";
export type ActivityStatus = "started" | "completed" | "stopped" | "attention";
export type ToolName =
  | "list_reports"
  | "validate_report"
  | "screen_report"
  | "list_cases"
  | "get_case_evidence"
  | "draft_case_followup"
  | "get_case_receipt";

export interface Meta {
  state_version: number | null;
  report_id: string | null;
  run_id: string | null;
  case_id: string | null;
  evidence_version: string | null;
}

export interface ApiSuccess<T> {
  ok: true;
  data: T;
  meta: Meta;
}

export interface ApiFailure {
  ok: false;
  error: { code: string; message: string; retryable: boolean; details: unknown[] };
  meta: { state_version: null };
}

export type ApiResponse<T> = ApiSuccess<T> | ApiFailure;

export interface Report {
  report_id: string;
  period: string;
  label: string;
  row_count: number;
  report_hash: string;
  synthetic: true;
  status: string;
}

export interface Bootstrap {
  reports: Report[];
  selected_report_id: string;
  session_generation: number;
  csrf_token: string;
  synthetic: true;
  limitation: string;
}

export interface Validation {
  report_id: string;
  period: string;
  validation_version: string;
  eligible: boolean;
  row_count: number;
  required_fields: { present: boolean; missing: string[] };
  warnings: string[];
  untrusted_report_text: string | null;
  synthetic: true;
  limitation: string;
}

export interface ScreenRun {
  report_id: string;
  run_id: string;
  run_hash: string;
  state: "completed";
  rows_reviewed: number;
  case_count: number;
  comparison_periods: string[];
  methodology_version: string;
  engine_version: string;
  notice: string;
}

export interface CaseSummary {
  case_id: string;
  society_id: string;
  period: string;
  category: string;
  priority: string;
  reason: string;
  status: "OPEN" | "DECIDED";
  evidence_complete: boolean;
  evidence_version: string;
  low_volume: boolean;
}

export interface CaseList {
  report_id: string;
  run_id: string;
  focus: "all" | "repeated_density";
  exclude_low_volume: boolean;
  cases: CaseSummary[];
  empty_reason: "none_in_run" | "filtered" | null;
  notice: string;
}

export interface Evidence {
  report_id: string;
  run_id: string;
  case_id: string;
  case_version: number;
  evidence_version: string;
  evidence_digest: string;
  society_id: string;
  society_name: string;
  period: string;
  category: string;
  priority: string;
  reason: string;
  evidence: {
    measurements: Record<string, number | null>;
    baseline: Record<string, number | null>;
    z_scores: Record<string, number | null>;
    rule_ids: string[];
    low_volume: boolean;
    screening_date: string;
    shift: string;
    source: string;
    missing_evidence: string[];
    limitation: string;
  };
  rule_thresholds: Record<string, string>;
  status: "OPEN" | "DECIDED";
  receipt_id: string | null;
}

export interface Draft {
  report_id: string;
  run_id: string;
  case_id: string;
  action: "controlled_resample";
  agent_proposal: string;
  evidence_summary: string;
  missing_evidence: string[];
  limitation: string;
  requires_user_confirmation: true;
  capability: string;
}

export interface Receipt {
  receipt_id: string;
  decision_id: string;
  report_id: string;
  run_id: string;
  period: string;
  engine_version: string;
  methodology_version: string;
  case_id: string;
  case_version: number;
  evidence_version: string;
  rule_ids: string[];
  action: "controlled_resample";
  agent_proposal: string;
  human_decision: string;
  approval_source: "BROWSER_CONFIRMATION";
  actor_authenticated: false;
  report_hash: string;
  run_hash: string;
  evidence_digest: string;
  recorded_at: string;
  limitation: string;
}

export interface Activity {
  id: string;
  source: Source;
  operation: string;
  label: string;
  status: ActivityStatus;
  context: string;
  at: string;
}

export interface Filters {
  focus: "all" | "repeated_density";
  exclude_low_volume: boolean;
  limit: number;
}

export interface Session {
  csrf: string;
  generation: number;
}

export interface WorkspaceState {
  loading: boolean;
  busy: string | null;
  error: { code: string; message: string } | null;
  session: Session | null;
  reports: Report[];
  selectedReportId: string;
  validation: Validation | null;
  run: ScreenRun | null;
  filters: Filters;
  cases: CaseSummary[];
  caseNotice: string | null;
  caseEmptyReason: "none_in_run" | "filtered" | null;
  selectedCaseIds: string[];
  evidence: Record<string, Evidence>;
  draft: Draft | null;
  receipt: Receipt | null;
  activity: Activity[];
  webmcpAvailable: boolean;
  revision: number;
  limitation: string;
}

export interface ToolEnvelope<T = unknown> {
  ok: boolean;
  tool: ToolName;
  state_version: number;
  context: {
    report_id: string | null;
    run_id: string | null;
    case_id: string | null;
    evidence_version: string | null;
  };
  data?: T;
  error?: { code: string; message: string; retryable: boolean; details: unknown[] };
  notice: string;
}

export type OperationInput = Record<string, unknown>;
export type Invoke = (
  operation: ToolName,
  input: OperationInput,
  source: Source,
  signal?: AbortSignal,
) => Promise<ToolEnvelope>;
