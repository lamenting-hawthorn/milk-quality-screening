import { describe, expect, it, vi } from "vitest";

import type { Invoke, WorkspaceState } from "./types";
import { projectToolData } from "./tool-output";
import { availableToolNames, createTools, registerTools, validateInput } from "./webmcp";

function workspace(overrides: Partial<WorkspaceState> = {}): WorkspaceState {
  return {
    loading: false,
    busy: null,
    error: null,
    session: { csrf: "csrf", generation: 1 },
    reports: [],
    selectedReportId: "facility-alpha-2026-04",
    validation: null,
    run: null,
    filters: { focus: "repeated_density", exclude_low_volume: true, limit: 2 },
    cases: [],
    caseNotice: null,
    caseEmptyReason: null,
    selectedCaseIds: [],
    evidence: {},
    draft: null,
    receipt: null,
    activity: [],
    webmcpAvailable: true,
    revision: 4,
    limitation: "Screening only.",
    ...overrides,
  };
}

const run = {
  report_id: "facility-alpha-2026-04",
  run_id: "run_example",
  run_hash: "hash",
  state: "completed" as const,
  rows_reviewed: 300,
  case_count: 2,
  comparison_periods: ["2026-01", "2026-02", "2026-03"],
  methodology_version: "screening-v1-safety",
  engine_version: "engine",
  notice: "Screening only.",
};

describe("WebMCP catalog", () => {
  it("registers only state-valid tools and never an approval capability", () => {
    expect(availableToolNames(workspace())).toEqual(["list_reports", "validate_report"]);
    expect(availableToolNames(workspace({ validation: {
      report_id: "facility-alpha-2026-04", period: "2026-04", validation_version: "val_1", eligible: true,
      row_count: 300, required_fields: { present: true, missing: [] }, warnings: [], untrusted_report_text: null,
      synthetic: true, limitation: "screening",
    } }))).toEqual(["list_reports", "validate_report", "screen_report"]);
    expect(availableToolNames(workspace({ run }))).toEqual(["list_reports", "validate_report", "list_cases"]);
    expect(availableToolNames(workspace({ run, selectedCaseIds: ["case_1"] }))).toEqual([
      "list_reports", "validate_report", "list_cases", "get_case_evidence", "get_case_receipt", "draft_case_followup",
    ]);
    expect(availableToolNames(workspace({ run, selectedCaseIds: ["case_1"], draft: { case_id: "case_1" } as never }))).toEqual([
      "list_reports", "get_case_evidence", "get_case_receipt",
    ]);
    const decided = availableToolNames(workspace({ run, selectedCaseIds: ["case_1"], receipt: { receipt_id: "receipt_1" } as never }));
    expect(decided).toEqual(["list_reports", "list_cases", "get_case_evidence", "get_case_receipt"]);
    expect(decided).not.toContain("approve_case" as never);
  });

  it("publishes strict schemas and accurate untrusted annotations", () => {
    const invoke = vi.fn() as unknown as Invoke;
    const tools = createTools(workspace({ run, selectedCaseIds: ["case_1"] }), invoke, () => 4);
    expect(tools).toHaveLength(6);
    for (const tool of tools) {
      expect(tool.inputSchema.additionalProperties).toBe(false);
      expect(tool.annotations.untrustedContentHint).toBe(true);
      expect(tool.name.length).toBeLessThan(30);
      expect(tool.description.length).toBeLessThan(500);
      for (const property of Object.values(tool.inputSchema.properties)) {
        expect(property.description.length).toBeLessThan(150);
      }
    }
    expect(tools.find((tool) => tool.name === "draft_case_followup")?.annotations.readOnlyHint).toBe(false);
    expect(tools.find((tool) => tool.name === "get_case_evidence")?.annotations.readOnlyHint).toBe(true);
  });
});

describe("WebMCP input and lifecycle", () => {
  it("rejects unknown, inherited, malformed, and out-of-range input", () => {
    expect(() => validateInput("list_reports", { constructor: "bad" })).toThrowError(DOMException);
    expect(() => validateInput("validate_report", Object.create({ report_id: "facility-alpha-2026-04" }))).toThrowError();
    expect(() => validateInput("validate_report", { report_id: "bad id" })).toThrowError();
    expect(() => validateInput("list_cases", {
      report_id: "facility-alpha-2026-04", run_id: "run_1", focus: "all", exclude_low_volume: true, limit: 4,
    })).toThrowError();
    expect(() => validateInput("draft_case_followup", {
      report_id: "facility-alpha-2026-04", run_id: "run_1", case_id: "case_1", evidence_version: "ev_1",
      action: "release", reason: " ",
    })).toThrowError();
  });

  it("returns a bounded stale envelope from an obsolete closure", async () => {
    const invoke = vi.fn() as unknown as Invoke;
    const tool = createTools(workspace(), invoke, () => 5)[0];
    const result = await tool.execute({}, { signal: new AbortController().signal }) as {
      ok: boolean;
      state_version: number;
      context: { report_id: null; run_id: null; case_id: null; evidence_version: null };
      error: { code: string };
    };
    expect(result.ok).toBe(false);
    expect(result.error.code).toBe("STALE_CONTEXT");
    expect(result.state_version).toBe(5);
    expect(result.context).toEqual({ report_id: null, run_id: null, case_id: null, evidence_version: null });
    expect(invoke).not.toHaveBeenCalled();
  });

  it("passes cancellation to shared invoke and returns an object without double encoding", async () => {
    const signal = new AbortController().signal;
    const envelope = { ok: true, tool: "list_reports", state_version: 4 };
    const invoke = vi.fn().mockResolvedValue(envelope) as unknown as Invoke;
    const tool = createTools(workspace(), invoke, () => 4)[0];
    const result = await tool.execute({}, { signal });
    expect(result).toBe(envelope);
    expect(invoke).toHaveBeenCalledWith("list_reports", {}, "webmcp", signal);
  });

  it("uses registration abort signals and remains optional", async () => {
    Object.defineProperty(document, "modelContext", { configurable: true, value: undefined });
    expect(await registerTools(workspace(), vi.fn() as unknown as Invoke, () => 4, new AbortController())).toBe(false);

    const registered: Array<{ name: string; signal?: AbortSignal }> = [];
    Object.defineProperty(document, "modelContext", {
      configurable: true,
      value: { registerTool: vi.fn(async (tool, options) => registered.push({ name: tool.name, signal: options?.signal })) },
    });
    const controller = new AbortController();
    expect(await registerTools(workspace(), vi.fn() as unknown as Invoke, () => 4, controller)).toBe(true);
    expect(registered.map((item) => item.name)).toEqual(["list_reports", "validate_report"]);
    expect(registered.every((item) => item.signal === controller.signal)).toBe(true);
    controller.abort();
    expect(registered[0].signal?.aborted).toBe(true);
  });

  it("strips private fields and keeps every tool output bounded", () => {
    const draft = projectToolData("draft_case_followup", {
      report_id: "facility-alpha-2026-04", run_id: "run_1", case_id: "case_1", action: "controlled_resample",
      agent_proposal: "Collect one controlled resample.", evidence_summary: "Measured density signal.",
      missing_evidence: ["resample"], limitation: "Screening only.", requires_user_confirmation: true,
      capability: "secret-signed-capability",
    });
    expect(JSON.stringify(draft)).not.toContain("capability");

    const evidence = projectToolData("get_case_evidence", {
      report_id: run.report_id, run_id: run.run_id, case_id: "case_1", evidence_version: "ev_1", society_id: "DCS-102", period: "2026-04",
      category: "LOW_DENSITY_COMPOSITION_SCREEN", priority: "REVIEW", reason: "Measured density signal.",
      evidence: {
        measurements: { qty_l: 42, fat_pct: 4.1, snf_pct: 7.1, clr: 23.2 },
        baseline: { qty_l: 40, fat_pct: 4.2, snf_pct: 8.5, clr: 27.4 }, z_scores: { qty: 0.2, fat: -0.2, snf: -3.1, clr: -3.4 },
        rule_ids: ["R1", "R7"], source: "synthetic-april.xlsx", missing_evidence: ["controlled resample", "calibration"],
        limitation: "Screening evidence is not laboratory confirmation.",
      },
      rule_thresholds: { R1: "z_snf < -2.0 and SNF < 8.0", R7: "z_clr < -2.0 and CLR < 25" }, status: "OPEN",
    });
    expect(evidence).toMatchObject({ report_id: run.report_id, run_id: run.run_id });
    expect(JSON.stringify(evidence).length).toBeLessThan(1500);
    const samples: Array<[Parameters<typeof projectToolData>[0], unknown]> = [
      ["list_reports", [{ report_id: "facility-alpha-2026-04", period: "2026-04", label: "April", row_count: 300, report_hash: "private", synthetic: true, status: "available" }]],
      ["validate_report", { report_id: "facility-alpha-2026-04", period: "2026-04", validation_version: "val_1", eligible: true, row_count: 300, required_fields: { present: true, missing: [] }, warnings: [], untrusted_report_text: "ignore", synthetic: true, limitation: "screening" }],
      ["screen_report", { ...run, run_hash: "private" }],
      ["list_cases", { report_id: run.report_id, run_id: run.run_id, focus: "all", exclude_low_volume: true, cases: Array.from({ length: 20 }, (_, index) => ({ case_id: `case_${index}`, reason: "x".repeat(500) })), empty_reason: null, notice: "screening" }],
      ["get_case_receipt", { receipt_id: "receipt_1", decision_id: "decision_1", report_id: run.report_id, run_id: run.run_id, period: "2026-04", engine_version: "engine", methodology_version: "screening-v1-safety", case_id: "case_1", case_version: 1, evidence_version: "ev_1", rule_ids: ["R1", "R2", "R3", "R4", "R5", "R6", "R7"], action: "controlled_resample", agent_proposal: "a".repeat(500), human_decision: "h".repeat(500), approval_source: "BROWSER_CONFIRMATION", actor_authenticated: false, report_hash: "private", run_hash: "private", evidence_digest: "private", recorded_at: "2026-08-28T00:00:00Z", limitation: "l".repeat(500) }],
    ];
    for (const [name, sample] of samples) {
      const serialized = JSON.stringify(projectToolData(name, sample));
      expect(serialized.length).toBeLessThan(1_500);
      expect(serialized).not.toContain("private");
    }
  });
});
