import type { Invoke, OperationInput, ToolName, WorkspaceState } from "./types";

type SchemaProperty = {
  type: "string" | "integer" | "boolean";
  description: string;
  enum?: readonly string[];
  const?: string;
  pattern?: string;
  minLength?: number;
  maxLength?: number;
  minimum?: number;
  maximum?: number;
};

export type JsonSchema = {
  type: "object";
  properties: Record<string, SchemaProperty>;
  required: readonly string[];
  additionalProperties: false;
};

export interface NativeTool {
  name: ToolName;
  title: string;
  description: string;
  inputSchema: JsonSchema;
  annotations: { readOnlyHint: boolean; untrustedContentHint: true };
  execute(input: unknown, options: { signal: AbortSignal }): Promise<unknown>;
}

interface NativeModelContext {
  registerTool(tool: NativeTool, options?: { signal?: AbortSignal }): Promise<void>;
}

const ID = "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$";
const id = (description: string): SchemaProperty => ({ type: "string", pattern: ID, maxLength: 64, description });
const emptySchema: JsonSchema = { type: "object", properties: {}, required: [], additionalProperties: false };
const annotations = (readOnlyHint: boolean) => ({ readOnlyHint, untrustedContentHint: true as const });

const schemas: Record<ToolName, JsonSchema> = {
  list_reports: emptySchema,
  validate_report: {
    type: "object",
    properties: { report_id: id("Visible synthetic report identifier.") },
    required: ["report_id"],
    additionalProperties: false,
  },
  screen_report: {
    type: "object",
    properties: {
      report_id: id("Validated visible report identifier."),
      validation_version: id("Version returned by validate_report."),
    },
    required: ["report_id", "validation_version"],
    additionalProperties: false,
  },
  list_cases: {
    type: "object",
    properties: {
      report_id: id("Screened visible report identifier."),
      run_id: id("Run returned by screen_report."),
      focus: { type: "string", enum: ["all", "repeated_density"], description: "Review focus." },
      exclude_low_volume: { type: "boolean", description: "Exclude measured records below ten litres." },
      limit: { type: "integer", minimum: 1, maximum: 3, description: "Maximum cases to return." },
    },
    required: ["report_id", "run_id", "focus", "exclude_low_volume", "limit"],
    additionalProperties: false,
  },
  get_case_evidence: {
    type: "object",
    properties: {
      report_id: id("Current report identifier."),
      run_id: id("Current screening run identifier."),
      case_id: id("Visible review case identifier."),
    },
    required: ["report_id", "run_id", "case_id"],
    additionalProperties: false,
  },
  draft_case_followup: {
    type: "object",
    properties: {
      report_id: id("Current report identifier."),
      run_id: id("Current screening run identifier."),
      case_id: id("Selected review case identifier."),
      evidence_version: id("Version returned with the selected evidence."),
      action: { type: "string", const: "controlled_resample", description: "Only supported bounded action." },
      reason: { type: "string", minLength: 1, maxLength: 500, description: "Evidence-grounded draft wording." },
    },
    required: ["report_id", "run_id", "case_id", "evidence_version", "action", "reason"],
    additionalProperties: false,
  },
  get_case_receipt: {
    type: "object",
    properties: {
      report_id: id("Current report identifier."),
      run_id: id("Current screening run identifier."),
      case_id: id("Selected review case identifier."),
    },
    required: ["report_id", "run_id", "case_id"],
    additionalProperties: false,
  },
};

const descriptions: Record<ToolName, { title: string; description: string; readOnly: boolean }> = {
  list_reports: {
    title: "List synthetic reports",
    description: "List the bounded synthetic monthly reports visible in MilkLine and their current availability.",
    readOnly: true,
  },
  validate_report: {
    title: "Validate visible report",
    description: "Validate the currently visible synthetic report before screening. Does not select another period.",
    readOnly: true,
  },
  screen_report: {
    title: "Screen report",
    description: "Run the pinned evidence screening engine for a validated report. Produces review cases, never a safety verdict.",
    readOnly: false,
  },
  list_cases: {
    title: "List review cases",
    description: "List and filter bounded review cases from the current screening run, including an honest empty-result caution.",
    readOnly: true,
  },
  get_case_evidence: {
    title: "Inspect case evidence",
    description: "Show measured values, baselines, fired rules, provenance, missing evidence, and limitations for one visible case.",
    readOnly: true,
  },
  draft_case_followup: {
    title: "Draft controlled resample",
    description: "Prepare an editable controlled-resampling request and open the visible confirmation dialog. This never records a decision.",
    readOnly: false,
  },
  get_case_receipt: {
    title: "Read case receipt",
    description: "Read the current browser session's receipt for one visible case. Returns NO_RECEIPT when none exists.",
    readOnly: true,
  },
};

export function availableToolNames(state: WorkspaceState): ToolName[] {
  if (state.draft && state.run && state.selectedCaseIds.length) {
    return ["list_reports", "get_case_evidence", "get_case_receipt"];
  }
  if (state.receipt && state.run && state.selectedCaseIds.length) {
    return ["list_reports", "list_cases", "get_case_evidence", "get_case_receipt"];
  }
  const tools: ToolName[] = ["list_reports", "validate_report"];
  if (state.validation && !state.run) tools.push("screen_report");
  if (state.run) tools.push("list_cases");
  if (state.run && state.selectedCaseIds.length) {
    tools.push("get_case_evidence", "get_case_receipt");
    if (!state.draft) tools.push("draft_case_followup");
  }
  return tools;
}

export function createTools(
  state: WorkspaceState,
  invoke: Invoke,
  getRevision: () => number,
): NativeTool[] {
  const capturedRevision = state.revision;
  return availableToolNames(state).map((name) => ({
    name,
    title: descriptions[name].title,
    description: descriptions[name].description,
    inputSchema: schemas[name],
    annotations: annotations(descriptions[name].readOnly),
    execute: async (rawInput, { signal }) => {
      if (getRevision() !== capturedRevision) {
        return toolError(name, state, "STALE_CONTEXT", "The visible MilkLine context changed.", getRevision(), true);
      }
      try {
        const input = validateInput(name, rawInput);
        return await invoke(name, input, "webmcp", signal);
      } catch (error) {
        if (error instanceof DOMException && error.name === "DataError") {
          return toolError(name, state, "INVALID_INPUT", error.message);
        }
        throw error;
      }
    },
  }));
}

export async function registerTools(
  state: WorkspaceState,
  invoke: Invoke,
  getRevision: () => number,
  controller: AbortController,
): Promise<boolean> {
  const modelContext = (document as Document & { modelContext?: NativeModelContext }).modelContext;
  if (!modelContext) return false;
  try {
    await Promise.all(
      createTools(state, invoke, getRevision).map((tool) =>
        modelContext.registerTool(tool, { signal: controller.signal }),
      ),
    );
  } catch (error) {
    controller.abort();
    throw error;
  }
  return true;
}

export function validateInput(name: ToolName, value: unknown): OperationInput {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw invalidInput();
  const prototype = Object.getPrototypeOf(value);
  if (prototype !== Object.prototype && prototype !== null) throw invalidInput();
  const input = value as Record<string, unknown>;
  const schema = schemas[name];
  if (Object.keys(input).some((key) => !Object.hasOwn(schema.properties, key))) throw invalidInput();
  if (schema.required.some((key) => !Object.hasOwn(input, key))) throw invalidInput();
  for (const [key, property] of Object.entries(schema.properties)) {
    const candidate = input[key];
    if (candidate === undefined) continue;
    if (property.type === "string") {
      if (typeof candidate !== "string") throw invalidInput();
      if (property.pattern && !new RegExp(property.pattern).test(candidate)) throw invalidInput();
      if (property.enum && !property.enum.includes(candidate)) throw invalidInput();
      if (property.const && candidate !== property.const) throw invalidInput();
      if (property.minLength && candidate.trim().length < property.minLength) throw invalidInput();
      if (property.maxLength && candidate.length > property.maxLength) throw invalidInput();
    } else if (property.type === "boolean" && typeof candidate !== "boolean") throw invalidInput();
    else if (
      property.type === "integer" &&
      (!Number.isInteger(candidate) || Number(candidate) < (property.minimum ?? -Infinity) || Number(candidate) > (property.maximum ?? Infinity))
    ) throw invalidInput();
  }
  return Object.freeze({ ...input });
}

function invalidInput(): DOMException {
  return new DOMException("The tool input did not match the registered schema.", "DataError");
}

function toolError(name: ToolName, state: WorkspaceState, code: string, message: string, stateVersion = state.revision, clearContext = false) {
  const caseId = clearContext ? null : state.selectedCaseIds[0] ?? null;
  return {
    ok: false,
    tool: name,
    state_version: stateVersion,
    context: {
      report_id: clearContext ? null : state.selectedReportId || null,
      run_id: clearContext ? null : state.run?.run_id ?? null,
      case_id: caseId,
      evidence_version: caseId ? state.evidence[caseId]?.evidence_version ?? null : null,
    },
    error: { code, message, retryable: false, details: [] },
    notice: state.limitation,
  };
}
