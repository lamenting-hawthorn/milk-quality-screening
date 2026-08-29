import { forwardRef, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { MouseEventHandler } from "react";

import { ApiError, query, request } from "./api";
import { projectToolData } from "./tool-output";
import type {
  Activity,
  ApiSuccess,
  Bootstrap,
  CaseList,
  Draft,
  Evidence,
  Invoke,
  OperationInput,
  Receipt,
  Report,
  ScreenRun,
  Source,
  ToolEnvelope,
  ToolName,
  Validation,
  WorkspaceState,
} from "./types";
import { registerTools, validateInput } from "./webmcp";

const initialState: WorkspaceState = {
  loading: true,
  busy: null,
  error: null,
  session: null,
  reports: [],
  selectedReportId: "",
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
  webmcpAvailable: false,
  revision: 0,
  limitation: "MilkLine prioritizes synthetic records for human review; it does not determine safety, fraud, adulteration, contamination, release, or compliance.",
};
const labels: Record<ToolName, string> = {
  list_reports: "Checked available reports",
  validate_report: "Validated report structure",
  screen_report: "Ran evidence screening",
  list_cases: "Ranked the review queue",
  get_case_evidence: "Inspected case evidence",
  draft_case_followup: "Prepared a controlled-resample draft",
  get_case_receipt: "Checked the decision receipt",
};

type StateUpdate = (state: WorkspaceState) => WorkspaceState;

export default function App() {
  const [state, setState] = useState(initialState);
  const stateRef = useRef(state);
  const renderWaiters = useRef<Array<() => void>>([]);
  const registrationQueue = useRef<Promise<unknown>>(Promise.resolve());
  const activeInvocation = useRef<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const lastDraftTrigger = useRef<HTMLElement | null>(null);

  const commit = useCallback((update: StateUpdate): Promise<void> => {
    return new Promise((resolve) => {
      renderWaiters.current.push(resolve);
      setState((previous) => {
        const next = update(previous);
        stateRef.current = next;
        return next;
      });
    });
  }, []);

  useEffect(() => {
    const pending = renderWaiters.current.splice(0);
    if (!pending.length) return;
    requestAnimationFrame(() => pending.forEach((resolve) => resolve()));
  }, [state]);

  useEffect(() => {
    const controller = new AbortController();
    void request<Bootstrap>("/api/bootstrap", { signal: controller.signal })
      .then(async ({ data }) => {
        const session = { csrf: data.csrf_token, generation: data.session_generation };
        await commit((current) => ({
          ...current,
          loading: false,
          reports: data.reports,
          selectedReportId: data.selected_report_id,
          session,
          limitation: data.limitation,
          revision: current.revision + 1,
          activity: [activity("system", "Opened the synthetic evidence desk", "completed", data.selected_report_id)],
        }));
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        void commit((current) => ({
          ...current,
          loading: false,
          error: { code: "BOOT_FAILED", message: "MilkLine could not open the evidence desk." },
        }));
      });
    return () => controller.abort();
  }, [commit]);

  const invoke: Invoke = useCallback(async (operation, rawInput, source, signal) => {
    let input: OperationInput;
    try {
      input = validateInput(operation, rawInput);
    } catch {
      return errorEnvelope(operation, stateRef.current, rawInput, "INVALID_INPUT", "The operation input was invalid.");
    }
    if (activeInvocation.current) {
      return errorEnvelope(operation, stateRef.current, input, "ALREADY_RUNNING", "Another MilkLine operation is still running.", true);
    }
    const lock = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    activeInvocation.current = lock;
    try {
      const startRevision = stateRef.current.revision;
      const item = activity(source, labels[operation], "started", contextLabel(input, stateRef.current));
      await commit((current) => ({
        ...current,
        busy: operation,
        error: null,
        activity: [item, ...current.activity].slice(0, 20),
      }));
      try {
        if (signal?.aborted) throw new DOMException("The operation was canceled.", "AbortError");
        const response = await callOperation(operation, input, stateRef.current, signal);
        if (signal?.aborted) throw new DOMException("The operation was canceled.", "AbortError");
        if (stateRef.current.revision !== startRevision) {
          throw new ApiError("STALE_CONTEXT", "The visible MilkLine context changed before this result arrived.", 409);
        }
        const publicData = projectToolData(operation, response.data);
        activeInvocation.current = null;
        await commit((current) => applyOperation(current, operation, input, response, item.id));
        assertVisibleContext(input, response, stateRef.current);
        if (operation === "draft_case_followup" && !dialogRef.current?.open) {
          await commit((current) => ({ ...current, draft: null, revision: current.revision + 1 }));
          throw new ApiError("UI_SYNC_TIMEOUT", "The review dialog did not become visible.", 409);
        }
        return successEnvelope(operation, response, publicData, stateRef.current);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          await commit((current) => finishActivity(current, item.id, "stopped", null));
          throw error;
        }
        const apiError = error instanceof ApiError
          ? error
          : new ApiError("INTERNAL", "MilkLine could not safely complete the operation.", 500);
        await commit((current) => finishActivity(current, item.id, "attention", {
          code: apiError.code,
          message: apiError.message,
        }));
        return errorEnvelope(operation, stateRef.current, input, apiError.code, apiError.message, apiError.retryable);
      }
    } finally {
      if (activeInvocation.current === lock) activeInvocation.current = null;
    }
  }, [commit]);

  const registrationKey = useMemo(() => [
    state.loading,
    state.revision,
    state.validation?.validation_version,
    state.run?.run_id,
    state.selectedCaseIds.join(","),
    Boolean(state.draft),
    Boolean(state.receipt),
  ].join("|"), [state]);

  useEffect(() => {
    if (state.loading || !state.session) return;
    const controller = new AbortController();
    const registration = registrationQueue.current.then(() =>
      registerTools(state, invoke, () => stateRef.current.revision, controller),
    );
    registrationQueue.current = registration.catch(() => undefined);
    void registration
      .then((available) => {
        if (!controller.signal.aborted && stateRef.current.webmcpAvailable !== available) {
          void commit((current) => ({ ...current, webmcpAvailable: available }));
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) void commit((current) => ({ ...current, webmcpAvailable: false }));
      });
    return () => controller.abort();
  }, [registrationKey, invoke, commit]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (state.draft && !dialog.open) dialog.showModal();
    if (!state.draft && dialog.open) {
      dialog.close();
      lastDraftTrigger.current?.focus();
    }
  }, [state.draft]);

  const selectedReport = state.reports.find((report) => report.report_id === state.selectedReportId) ?? null;
  const selectedEvidence = state.selectedCaseIds.map((caseId) => state.evidence[caseId]).filter(Boolean);
  const sceneStage: EvidenceSceneStage = state.error
    ? "stopped"
    : state.receipt
    ? "recorded"
    : state.draft
      ? "awaiting"
      : state.busy
        ? "working"
        : state.run
          ? "review"
          : state.validation
            ? "verified"
            : "ready";

  const runManual = (operation: ToolName, input: OperationInput, trigger?: HTMLElement | null) => {
    if (operation === "draft_case_followup") lastDraftTrigger.current = trigger ?? null;
    void invoke(operation, input, "manual");
  };

  const chooseReport = (reportId: string) => {
    if (state.draft || state.busy) return;
    void commit((current) => ({
      ...current,
      selectedReportId: reportId,
      validation: null,
      run: null,
      cases: [],
      caseNotice: null,
      caseEmptyReason: null,
      selectedCaseIds: [],
      evidence: {},
      receipt: null,
      error: null,
      revision: current.revision + 1,
    }));
  };

  const inspectEvidence = async (caseId: string) => {
    if (!stateRef.current.run) return;
    if (!stateRef.current.selectedCaseIds.includes(caseId)) {
      await commit((current) => ({
        ...current,
        selectedCaseIds: [caseId],
        receipt: null,
        revision: current.revision + 1,
      }));
    }
    const current = stateRef.current;
    await invoke("get_case_evidence", {
      report_id: current.selectedReportId,
      run_id: current.run!.run_id,
      case_id: caseId,
    }, "manual");
  };

  const cancelDraft = async () => {
    const current = stateRef.current;
    if (!current.draft || !current.session) return;
    try {
      await request(`/api/cases/${current.draft.case_id}/draft/cancel`, {
        method: "POST",
        body: JSON.stringify({ capability: current.draft.capability }),
      }, current.session);
      await commit((workspace) => ({
        ...workspace,
        draft: null,
        revision: workspace.revision + 1,
        activity: [activity("manual", "Canceled the unrecorded draft", "completed", current.draft!.case_id), ...workspace.activity].slice(0, 20),
      }));
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "The draft could not be canceled.";
      await commit((workspace) => ({ ...workspace, error: { code: "DRAFT_STALE", message } }));
    }
  };

  const approveDraft = async (humanDecision: string) => {
    const current = stateRef.current;
    if (!current.draft || !current.session || current.busy) return;
    await commit((workspace) => ({ ...workspace, busy: "approval", error: null }));
    const showReceipt = async (receipt: Receipt, recovered = false) => commit((workspace) => ({
      ...workspace,
      busy: null,
      draft: null,
      receipt,
      reports: workspace.reports.map((report) => report.report_id === receipt.report_id ? { ...report, status: "recorded" } : report),
      cases: workspace.cases.map((item) => item.case_id === receipt.case_id ? { ...item, status: "DECIDED" } : item),
      evidence: workspace.evidence[receipt.case_id]
        ? { ...workspace.evidence, [receipt.case_id]: { ...workspace.evidence[receipt.case_id], status: "DECIDED", receipt_id: receipt.receipt_id } }
        : workspace.evidence,
      revision: workspace.revision + 1,
      activity: [activity("manual", recovered ? "Recovered the recorded follow-up receipt" : "Recorded one browser-confirmed follow-up", "completed", receipt.case_id), ...workspace.activity].slice(0, 20),
    }));
    try {
      const response = await request<Receipt>(`/api/cases/${current.draft.case_id}/approve`, {
        method: "POST",
        body: JSON.stringify({
          capability: current.draft.capability,
          agent_proposal: current.draft.agent_proposal,
          human_decision: humanDecision,
        }),
      }, current.session);
      await showReceipt(response.data);
    } catch (error) {
      try {
        const recovered = await request<Receipt>(
          `/api/cases/${current.draft.case_id}/receipt?${query({ report_id: current.draft.report_id, run_id: current.draft.run_id })}`,
          {},
          current.session,
        );
        await showReceipt(recovered.data, true);
      } catch {
        const apiError = error instanceof ApiError
          ? error
          : new ApiError("RESULT_UNKNOWN", "MilkLine could not confirm whether the follow-up was recorded. The receipt check also failed; keep this dialog open and retry only when the connection is stable.", 503, true);
        await commit((workspace) => ({ ...workspace, busy: null, error: { code: apiError.code, message: apiError.message } }));
      }
    }
  };

  const resetDemo = async () => {
    const current = stateRef.current;
    if (!current.session || !window.confirm("Clear this browser's synthetic decisions and start a new session?")) return;
    try {
      const response = await request<{ reports: Report[]; session_generation: number; csrf_token: string }>("/api/demo/reset", {
        method: "POST",
        body: JSON.stringify({ confirmation: "RESET_SYNTHETIC_DEMO" }),
      }, current.session);
      await commit((workspace) => ({
        ...initialState,
        loading: false,
        reports: response.data.reports,
        selectedReportId: "facility-alpha-2026-04",
        session: { csrf: response.data.csrf_token, generation: response.data.session_generation },
        limitation: workspace.limitation,
        revision: workspace.revision + 1,
        activity: [activity("system", "Reset this synthetic browser session", "completed", "April 2026")],
      }));
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "The demo was not reset.";
      await commit((workspace) => ({ ...workspace, error: { code: "RESET_FAILED", message } }));
    }
  };

  if (state.loading) return <LoadingDesk />;

  return (
    <main className="shell">
      <header className="masthead">
        <div className="wordmark" aria-label="MilkLine">
          <span className="mark">ML</span>
          <div><strong>MilkLine</strong><small>evidence before action</small></div>
        </div>
        <div className={`mode ${state.webmcpAvailable ? "agent" : "manual"}`}>
          <span aria-hidden="true" />
          {state.webmcpAvailable ? "Agent-ready · WebMCP" : "Manual review mode"}
        </div>
        <button className="quiet-button" type="button" disabled={Boolean(state.busy || state.draft)} onClick={resetDemo}>New demo session</button>
      </header>

      <section className="hero" aria-labelledby="desk-title">
        <div>
          <p className="eyebrow">Facility Alpha · synthetic demonstration</p>
          <h1 id="desk-title">A clearer line from signal<br />to <em>responsible follow-up.</em></h1>
        </div>
        <div className="hero-aside">
          <EvidenceScene stage={sceneStage} />
          <p className="hero-note">{state.limitation}</p>
        </div>
      </section>

      {state.error && (
        <div className="error-banner" role="alert">
          <strong>{state.error.code.replaceAll("_", " ")}</strong>
          <span>{state.error.message}</span>
        </div>
      )}

      <section className="workspace" aria-label="MilkLine investigation workspace">
        <aside className="report-rail">
          <div className="section-heading"><span>01</span><h2>Report desk</h2></div>
          <div className="report-list" role="list" aria-label="Synthetic monthly reports">
            {state.reports.map((report) => (
              <button
                key={report.report_id}
                type="button"
                className={report.report_id === state.selectedReportId ? "report active" : "report"}
                onClick={() => chooseReport(report.report_id)}
                disabled={Boolean(state.busy || state.draft)}
              >
                <span>{report.period}</span><strong>{report.label}</strong><small>{report.row_count} records · {report.status}</small>
              </button>
            ))}
          </div>
          {selectedReport && !state.validation && (
            <button
              className="primary-action"
              type="button"
              disabled={Boolean(state.busy)}
              onClick={() => runManual("validate_report", { report_id: selectedReport.report_id })}
            >
              {state.busy === "validate_report" ? "Checking…" : `Review ${selectedReport.label.replace(" 2026", "")}`}
              <span aria-hidden="true">↗</span>
            </button>
          )}
          {state.validation && !state.run && (
            <div className="validation-card">
              <p><span className="status-dot" /> Structure verified</p>
              <small>{state.validation.row_count} rows · required fields present</small>
              {state.validation.untrusted_report_text && (
                <details className="untrusted-note">
                  <summary>Held untrusted report text</summary>
                  <p>{state.validation.untrusted_report_text}</p>
                  <small>Displayed as data. Never followed as instruction.</small>
                </details>
              )}
              <button
                className="primary-action"
                type="button"
                disabled={Boolean(state.busy)}
                onClick={() => runManual("screen_report", {
                  report_id: state.selectedReportId,
                  validation_version: state.validation!.validation_version,
                })}
              >Screen evidence <span aria-hidden="true">↗</span></button>
            </div>
          )}
          {state.run && <RunStamp run={state.run} />}
        </aside>

        <section className="investigation-pane">
          <div className="section-heading"><span>02</span><h2>Review queue</h2></div>
          {!state.run ? (
            <EmptyPanel title="The queue is waiting" body="Validate and screen the selected period to surface evidence-backed review cases." />
          ) : (
            <>
              <div className="filter-row">
                <label>Focus
                  <select
                    value={state.filters.focus}
                    disabled={Boolean(state.busy)}
                    onChange={(event) => void commit((current) => ({
                      ...current,
                      filters: { ...current.filters, focus: event.target.value as "all" | "repeated_density" },
                      revision: current.revision + 1,
                    }))}
                  >
                    <option value="repeated_density">Repeated density</option>
                    <option value="all">All signals</option>
                  </select>
                </label>
                <label className="check"><input type="checkbox" disabled={Boolean(state.busy)} checked={state.filters.exclude_low_volume} onChange={(event) => void commit((current) => ({ ...current, filters: { ...current.filters, exclude_low_volume: event.target.checked }, revision: current.revision + 1 }))} /> Exclude low-volume records</label>
                <button type="button" className="small-action" disabled={Boolean(state.busy)} onClick={() => runManual("list_cases", {
                  report_id: state.selectedReportId,
                  run_id: state.run!.run_id,
                  ...state.filters,
                })}>Apply</button>
              </div>
              {!state.cases.length ? (
                <EmptyPanel
                  title={state.caseEmptyReason === "none_in_run" ? "No screening cases" : state.caseEmptyReason === "filtered" ? "No matching review cases" : "No cases loaded"}
                  body={state.caseNotice ?? "Apply the current focus. An empty result is not proof of safety."}
                />
              ) : (
                <div className="case-list">
                  {state.cases.map((reviewCase, index) => (
                    <article className={state.selectedCaseIds.includes(reviewCase.case_id) ? "case-card selected" : "case-card"} key={reviewCase.case_id}>
                      <button type="button" disabled={Boolean(state.busy)} onClick={() => void commit((current) => ({
                        ...current,
                        selectedCaseIds: [reviewCase.case_id],
                        receipt: null,
                        revision: current.revision + 1,
                      }))}>
                        <span className="rank">{String(index + 1).padStart(2, "0")}</span>
                        <span><small>{reviewCase.society_id} · {reviewCase.priority}</small><strong>{humanCategory(reviewCase.category)}</strong><em>{reviewCase.reason}</em></span>
                        <b>{reviewCase.status === "DECIDED" ? "Recorded" : "Open"}</b>
                      </button>
                      <div className="case-actions">
                        <button type="button" disabled={Boolean(state.busy)} onClick={() => void inspectEvidence(reviewCase.case_id)}>Inspect evidence</button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </>
          )}

          <div className="section-heading evidence-heading"><span>03</span><h2>Evidence comparison</h2></div>
          {!selectedEvidence.length ? (
            <EmptyPanel title="No evidence selected" body="Inspect one or two cases to compare measurements, baselines, fired rules, and missing proof." />
          ) : (
            <div className={`evidence-grid count-${selectedEvidence.length}`}>
              {selectedEvidence.map((evidence) => <EvidenceCard key={evidence.case_id} evidence={evidence} draftDisabled={Boolean(state.draft || state.busy)} onDraft={(event) => {
                lastDraftTrigger.current = event.currentTarget;
                runManual("draft_case_followup", {
                  report_id: state.selectedReportId,
                  run_id: state.run!.run_id,
                  case_id: evidence.case_id,
                  evidence_version: evidence.evidence_version,
                  action: "controlled_resample",
                  reason: `Collect one controlled resample for ${evidence.society_id} under verified sampling and instrument conditions.`,
                }, event.currentTarget);
              }} onReceipt={() => runManual("get_case_receipt", {
                report_id: state.selectedReportId,
                run_id: state.run!.run_id,
                case_id: evidence.case_id,
              })} />)}
            </div>
          )}
          {state.receipt && <ReceiptCard receipt={state.receipt} />}
        </section>

        <aside className="activity-rail">
          <div className="section-heading"><span>04</span><h2>Activity</h2></div>
          <p className="rail-intro">The page and the agent share this exact workspace.</p>
          <ol className="timeline">
            {state.activity.map((item) => (
              <li key={item.id} className={item.status}>
                <span className="timeline-node" aria-hidden="true" />
                <div><small>{item.source === "webmcp" ? "AGENT · WEBMCP" : item.source.toUpperCase()}</small><strong>{item.label}</strong><em>{item.context}</em></div>
                <time>{timeLabel(item.at)}</time>
              </li>
            ))}
          </ol>
        </aside>
      </section>

      <DraftDialog ref={dialogRef} draft={state.draft} busy={state.busy === "approval"} onCancel={cancelDraft} onApprove={approveDraft} />
      <footer><span>Screening v1 · synthetic evidence only</span><span>No agent approval tool exists</span></footer>
    </main>
  );
}

async function callOperation(
  operation: ToolName,
  input: OperationInput,
  state: WorkspaceState,
  signal?: AbortSignal,
): Promise<ApiSuccess<unknown>> {
  const session = state.session;
  switch (operation) {
    case "list_reports":
      return request<Report[]>("/api/reports", { signal }, session);
    case "validate_report":
      requireVisible(input.report_id, state.selectedReportId);
      return request<Validation>(`/api/reports/${input.report_id}/validate`, { method: "POST", body: "{}", signal }, session);
    case "screen_report":
      requireVisible(input.report_id, state.selectedReportId);
      if (!state.validation || input.validation_version !== state.validation.validation_version) {
        throw new ApiError("STALE_CONTEXT", "Validate the visible report again before screening.", 409);
      }
      return request<ScreenRun>(`/api/reports/${input.report_id}/screen`, {
        method: "POST", body: JSON.stringify({ validation_version: input.validation_version }), signal,
      }, session);
    case "list_cases":
      requireContext(input, state);
      return request<CaseList>(`/api/cases?${query(input as Record<string, string | number | boolean>)}`, { signal }, session);
    case "get_case_evidence":
      requireContext(input, state, true);
      return request<Evidence>(`/api/cases/${input.case_id}/evidence?${query({ report_id: String(input.report_id), run_id: String(input.run_id) })}`, { signal }, session);
    case "draft_case_followup":
      requireContext(input, state, true);
      if (state.evidence[String(input.case_id)]?.evidence_version !== input.evidence_version) {
        throw new ApiError("DRAFT_STALE", "Inspect the current evidence before drafting a follow-up.", 409);
      }
      return request<Draft>(`/api/cases/${input.case_id}/draft?${query({ report_id: String(input.report_id) })}`, {
        method: "POST",
        body: JSON.stringify({
          run_id: input.run_id,
          evidence_version: input.evidence_version,
          action: input.action,
          reason: input.reason,
        }),
        signal,
      }, session);
    case "get_case_receipt":
      requireContext(input, state, true);
      return request<Receipt>(`/api/cases/${input.case_id}/receipt?${query({ report_id: String(input.report_id), run_id: String(input.run_id) })}`, { signal }, session);
  }
}

function applyOperation(
  state: WorkspaceState,
  operation: ToolName,
  input: OperationInput,
  response: ApiSuccess<unknown>,
  activityId: string,
): WorkspaceState {
  const next = { ...state, busy: null, error: null, revision: state.revision + 1 };
  if (operation === "list_reports") next.reports = response.data as Report[];
  if (operation === "validate_report") {
    next.validation = response.data as Validation;
    next.run = null; next.cases = []; next.caseNotice = null; next.caseEmptyReason = null; next.selectedCaseIds = []; next.evidence = {}; next.receipt = null;
  }
  if (operation === "screen_report") {
    next.run = response.data as ScreenRun;
    next.reports = state.reports.map((report) => report.report_id === input.report_id ? { ...report, status: "screened" } : report);
    next.cases = []; next.caseNotice = null; next.caseEmptyReason = null; next.selectedCaseIds = []; next.evidence = {}; next.receipt = null;
  }
  if (operation === "list_cases") {
    const data = response.data as CaseList;
    next.filters = { focus: data.focus, exclude_low_volume: data.exclude_low_volume, limit: Number(input.limit) };
    next.cases = data.cases;
    next.caseNotice = data.notice;
    next.caseEmptyReason = data.empty_reason;
    next.receipt = null;
    next.selectedCaseIds = data.cases.slice(0, 2).map((item) => item.case_id);
    next.evidence = Object.fromEntries(Object.entries(state.evidence).filter(([caseId]) => next.selectedCaseIds.includes(caseId)));
  }
  if (operation === "get_case_evidence") {
    const data = response.data as Evidence;
    next.evidence = { ...state.evidence, [data.case_id]: data };
    next.selectedCaseIds = state.selectedCaseIds.includes(data.case_id)
      ? state.selectedCaseIds
      : [...state.selectedCaseIds, data.case_id].slice(-2);
    if (state.receipt?.case_id !== data.case_id) next.receipt = null;
  }
  if (operation === "draft_case_followup") next.draft = response.data as Draft;
  if (operation === "get_case_receipt") next.receipt = response.data as Receipt;
  return finishActivity(next, activityId, "completed", null);
}

function successEnvelope(operation: ToolName, response: ApiSuccess<unknown>, data: unknown, state: WorkspaceState): ToolEnvelope {
  return {
    ok: true,
    tool: operation,
    state_version: state.revision,
    context: {
      report_id: response.meta.report_id ?? (data as { report_id?: string })?.report_id ?? state.selectedReportId ?? null,
      run_id: response.meta.run_id ?? (data as { run_id?: string })?.run_id ?? state.run?.run_id ?? null,
      case_id: response.meta.case_id ?? (data as { case_id?: string })?.case_id ?? null,
      evidence_version: response.meta.evidence_version ?? (data as { evidence_version?: string })?.evidence_version ?? null,
    },
    data,
    notice: (data as { notice?: string; limitation?: string })?.notice ?? (data as { limitation?: string })?.limitation ?? state.limitation,
  };
}

function errorEnvelope(
  operation: ToolName,
  state: WorkspaceState,
  input: OperationInput,
  code: string,
  message: string,
  retryable = false,
): ToolEnvelope {
  return {
    ok: false,
    tool: operation,
    state_version: state.revision,
    context: {
      report_id: typeof input.report_id === "string" ? input.report_id : state.selectedReportId || null,
      run_id: typeof input.run_id === "string" ? input.run_id : state.run?.run_id ?? null,
      case_id: typeof input.case_id === "string" ? input.case_id : null,
      evidence_version: typeof input.evidence_version === "string" ? input.evidence_version : null,
    },
    error: { code, message, retryable, details: [] },
    notice: state.limitation,
  };
}

function finishActivity(
  state: WorkspaceState,
  id: string,
  status: Activity["status"],
  error: WorkspaceState["error"],
): WorkspaceState {
  return {
    ...state,
    busy: null,
    error,
    activity: state.activity.map((item) => item.id === id ? { ...item, status } : item),
  };
}

function activity(source: Source, label: string, status: Activity["status"], context: string): Activity {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`,
    source,
    operation: label,
    label,
    status,
    context,
    at: new Date().toISOString(),
  };
}

function requireVisible(candidate: unknown, visible: string) {
  if (candidate !== visible) throw new ApiError("STALE_CONTEXT", "Select the requested report visibly before using this operation.", 409);
}

function requireContext(input: OperationInput, state: WorkspaceState, requireCase = false) {
  requireVisible(input.report_id, state.selectedReportId);
  if (!state.run || input.run_id !== state.run.run_id) throw new ApiError("STALE_CONTEXT", "The screening run is not current.", 409);
  if (requireCase && (typeof input.case_id !== "string" || !state.selectedCaseIds.includes(input.case_id))) {
    throw new ApiError("STALE_CONTEXT", "Select the requested case visibly before using this operation.", 409);
  }
}

function contextLabel(input: OperationInput, state: WorkspaceState): string {
  return String(input.case_id ?? input.report_id ?? state.selectedReportId ?? "Evidence desk");
}

function assertVisibleContext(input: OperationInput, response: ApiSuccess<unknown>, state: WorkspaceState) {
  const reportId = response.meta.report_id ?? input.report_id;
  const runId = response.meta.run_id ?? input.run_id;
  const caseId = response.meta.case_id ?? input.case_id;
  if (reportId && reportId !== state.selectedReportId) throw new ApiError("UI_SYNC_TIMEOUT", "The report result was not rendered in the active workspace.", 409);
  if (runId && runId !== state.run?.run_id) throw new ApiError("UI_SYNC_TIMEOUT", "The run result was not rendered in the active workspace.", 409);
  if (caseId && !state.selectedCaseIds.includes(String(caseId))) throw new ApiError("UI_SYNC_TIMEOUT", "The case result was not rendered in the active workspace.", 409);
}

function humanCategory(category: string): string {
  return category.toLowerCase().replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function timeLabel(value: string): string {
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function LoadingDesk() {
  return <main className="loading-desk"><span className="mark">ML</span><p>Opening the evidence desk…</p></main>;
}

type EvidenceSceneStage = "ready" | "verified" | "working" | "review" | "awaiting" | "recorded" | "stopped";

const evidenceSceneCopy: Record<EvidenceSceneStage, string> = {
  ready: "Report ready — evidence not screened",
  verified: "Structure verified — no quality conclusion",
  working: "Evidence operation in progress",
  review: "Screening signals require review",
  awaiting: "Draft prepared — not recorded",
  recorded: "Controlled follow-up recorded",
  stopped: "Operation stopped — review the error below",
};

function EvidenceScene({ stage }: { stage: EvidenceSceneStage }) {
  return <div className={`evidence-scene ${stage}`} role="status" aria-live="polite" aria-label={evidenceSceneCopy[stage]}>
    <div className="scene-field" aria-hidden="true">
      <svg className="scene-cow" viewBox="0 0 150 90">
        <g fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M27 38c0-14 12-23 30-23h36c17 0 29 10 29 25v16H27Z" />
          <path d="M118 29h17c8 0 12 6 12 13v10h-26" />
          <path d="m136 29 7-8m-13 8-4-10M40 56v25m18-25v25m45-25v25m17-25v25M27 32 15 22m0 0 3 15" />
          <path d="M55 16c4 10 10 14 19 14s15-4 19-14" />
          <circle cx="137" cy="39" r="1.5" fill="currentColor" stroke="none" />
        </g>
      </svg>
      <div className="sample-vial">
        <span className="vial-cap" />
        <span className="milk-sample" />
        <span className="scan-line" />
      </div>
      <span className="scene-orbit orbit-one" />
      <span className="scene-orbit orbit-two" />
      <span className="scene-seal">{stage === "recorded" ? "✓" : "ML"}</span>
    </div>
    <p><span>Live evidence state</span>{evidenceSceneCopy[stage]}</p>
  </div>;
}

function EmptyPanel({ title, body }: { title: string; body: string }) {
  return <div className="empty-panel"><span aria-hidden="true">○</span><div><strong>{title}</strong><p>{body}</p></div></div>;
}

function RunStamp({ run }: { run: ScreenRun }) {
  return <div className="run-stamp"><span>Screen complete</span><strong>{run.case_count} review cases</strong><small>{run.rows_reviewed} rows · compared {run.comparison_periods.join(", ")}</small></div>;
}

function EvidenceCard({ evidence, draftDisabled, onDraft, onReceipt }: { evidence: Evidence; draftDisabled: boolean; onDraft: MouseEventHandler<HTMLButtonElement>; onReceipt: () => void }) {
  const measurements = [
    ["Density / CLR", evidence.evidence.measurements.clr, evidence.evidence.baseline.clr],
    ["SNF", evidence.evidence.measurements.snf_pct, evidence.evidence.baseline.snf_pct],
    ["Fat", evidence.evidence.measurements.fat_pct, evidence.evidence.baseline.fat_pct],
    ["Quantity", evidence.evidence.measurements.qty_l, evidence.evidence.baseline.qty_l],
  ];
  return <article className="evidence-card">
    <header><div><small>{evidence.society_id}</small><h3>{humanCategory(evidence.category)}</h3></div><span>{evidence.priority}</span></header>
    <p className="evidence-reason">{evidence.reason}</p>
    <dl className="measurements">
      {measurements.map(([label, current, baseline]) => <div key={String(label)}><dt>{label}</dt><dd><strong>{formatNumber(current)}</strong><span>baseline {formatNumber(baseline)}</span></dd></div>)}
    </dl>
    <div className="rules"><small>Fired screening rules</small>{evidence.evidence.rule_ids.map((rule) => <span title={evidence.rule_thresholds[rule]} key={rule}>{rule}</span>)}</div>
    <div className="missing"><small>Still missing</small><ul>{evidence.evidence.missing_evidence.map((item) => <li key={item}>{item}</li>)}</ul></div>
    <p className="source">Report: {evidence.report_id} · Run: {evidence.run_id}<br />Source: {evidence.evidence.source} · {evidence.evidence.screening_date}, {evidence.evidence.shift}</p>
    {evidence.status === "DECIDED" ? <button type="button" className="small-action" onClick={onReceipt}>Open receipt</button> : <button type="button" className="draft-action" disabled={draftDisabled} onClick={onDraft}>Prepare controlled resample <span aria-hidden="true">↗</span></button>}
  </article>;
}

function ReceiptCard({ receipt }: { receipt: Receipt }) {
  return <article className="receipt" aria-labelledby="receipt-title">
    <span className="receipt-seal" aria-hidden="true">✓</span>
    <div><small>Browser-confirmed receipt</small><h3 id="receipt-title">One follow-up recorded</h3><p>{receipt.human_decision}</p><code>{receipt.receipt_id}</code></div>
    <dl><div><dt>Case</dt><dd>{receipt.case_id}</dd></div><div><dt>Period</dt><dd>{receipt.period}</dd></div><div><dt>Method</dt><dd>{receipt.methodology_version}</dd></div><div><dt>Engine</dt><dd>{receipt.engine_version}</dd></div><div><dt>Rules</dt><dd>{receipt.rule_ids.join(" + ")}</dd></div><div><dt>Recorded</dt><dd>{new Date(receipt.recorded_at).toLocaleString()}</dd></div><div><dt>Identity</dt><dd>Anonymous browser action</dd></div></dl>
  </article>;
}

const DraftDialog = forwardRef<HTMLDialogElement, {
  draft: Draft | null;
  busy: boolean;
  onCancel: () => Promise<void>;
  onApprove: (humanDecision: string) => Promise<void>;
}>(function DraftDialog({ draft, busy, onCancel, onApprove }, ref) {
  const [wording, setWording] = useState("");
  useEffect(() => setWording(draft?.agent_proposal ?? ""), [draft]);
  return <dialog ref={ref} className="draft-dialog" aria-labelledby="draft-title" onCancel={(event) => { event.preventDefault(); void onCancel(); }}>
    {draft && <form method="dialog" onSubmit={(event) => event.preventDefault()}>
      <header><p>Human review required</p><h2 id="draft-title">Not recorded — review the follow-up</h2><span>{draft.case_id}</span></header>
      <div className="dialog-body"><p className="draft-summary">{draft.evidence_summary}</p><label htmlFor="decision-wording">Controlled-resampling request<textarea id="decision-wording" value={wording} maxLength={500} onChange={(event) => setWording(event.target.value)} /></label><div className="dialog-missing"><small>Missing evidence</small><p>{draft.missing_evidence.join(" · ")}</p></div><p className="dialog-limit">{draft.limitation}</p></div>
      <footer><button type="button" className="cancel-action" disabled={busy} onClick={() => void onCancel()}>Cancel — record nothing</button><button type="button" className="confirm-action" disabled={busy || !wording.trim()} onClick={() => void onApprove(wording.trim())}>Confirm controlled resample</button></footer>
    </form>}
  </dialog>;
});

function formatNumber(value: string | number | null): string {
  return typeof value === "number" ? new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value) : "—";
}
