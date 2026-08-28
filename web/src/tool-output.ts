import type { CaseList, Draft, Evidence, Receipt, Report, ScreenRun, ToolName, Validation } from "./types";

export function projectToolData(operation: ToolName, data: unknown): unknown {
  if (operation === "list_reports") {
    return (data as Report[]).map(({ report_id, period, label, row_count, status, synthetic }) => ({
      report_id, period, label, row_count, status, synthetic,
    }));
  }
  if (operation === "validate_report") {
    const { report_id, period, validation_version, eligible, row_count, required_fields, warnings, untrusted_report_text, synthetic, limitation } = data as Validation;
    return { report_id, period, validation_version, eligible, row_count, required_fields, warnings, untrusted_report_text, synthetic, limitation };
  }
  if (operation === "screen_report") {
    const { report_id, run_id, state, rows_reviewed, case_count, comparison_periods, methodology_version, engine_version, notice } = data as ScreenRun;
    return { report_id, run_id, state, rows_reviewed, case_count, comparison_periods, methodology_version, engine_version, notice };
  }
  if (operation === "list_cases") {
    const { report_id, run_id, focus, exclude_low_volume, cases, empty_reason, notice } = data as CaseList;
    return {
      report_id, run_id, focus, exclude_low_volume,
      cases: cases.slice(0, 3).map(({ case_id, society_id, period, category, priority, reason, status, evidence_complete, evidence_version, low_volume }) => ({
        case_id, society_id, period, category, priority, reason: clip(reason), status, evidence_complete, evidence_version, low_volume,
      })),
      empty_reason, notice,
    };
  }
  if (operation === "draft_case_followup") {
    const { capability: _capability, ...publicDraft } = data as Draft;
    return {
      ...publicDraft,
      agent_proposal: clip(publicDraft.agent_proposal),
      evidence_summary: clip(publicDraft.evidence_summary),
      missing_evidence: publicDraft.missing_evidence.slice(0, 5).map(clip),
      limitation: clip(publicDraft.limitation),
    };
  }
  if (operation === "get_case_evidence") {
    const evidence = data as Evidence;
    return {
      case_id: evidence.case_id,
      report_id: evidence.report_id,
      run_id: evidence.run_id,
      evidence_version: evidence.evidence_version,
      society_id: evidence.society_id,
      period: evidence.period,
      category: evidence.category,
      priority: evidence.priority,
      reason: evidence.reason,
      measurements: evidence.evidence.measurements,
      baseline: evidence.evidence.baseline,
      z_scores: evidence.evidence.z_scores,
      rule_ids: evidence.evidence.rule_ids,
      rule_thresholds: evidence.rule_thresholds,
      source: evidence.evidence.source,
      missing_evidence: evidence.evidence.missing_evidence,
      limitation: evidence.evidence.limitation,
      status: evidence.status,
    };
  }
  if (operation === "get_case_receipt") {
    const receipt = data as Receipt;
    return {
      receipt_id: receipt.receipt_id,
      decision_id: receipt.decision_id,
      report_id: receipt.report_id,
      run_id: receipt.run_id,
      period: receipt.period,
      engine_version: receipt.engine_version,
      methodology_version: receipt.methodology_version,
      case_id: receipt.case_id,
      case_version: receipt.case_version,
      evidence_version: receipt.evidence_version,
      rule_ids: receipt.rule_ids,
      action: receipt.action,
      agent_proposal: clip(receipt.agent_proposal),
      human_decision: clip(receipt.human_decision),
      approval_source: receipt.approval_source,
      actor_authenticated: receipt.actor_authenticated,
      recorded_at: receipt.recorded_at,
      limitation: clip(receipt.limitation),
    };
  }
  return data;
}

function clip(value: string): string {
  return value.length <= 300 ? value : `${value.slice(0, 297)}...`;
}
