// Background sync: local IndexedDB is the source of truth until the server accepts a record.
// - every unsynced item has sync="pending"; the server dedupes by client UUID, so retries are safe
// - network/5xx failures back off exponentially with jitter; permanent rejections are surfaced, not retried;
//   a rejection the server marks retryable (unknown_farmer) is re-queued after the next farmer-list pull
import { HttpError, NetworkError, api, getConfig, postJson } from "./api";
import * as db from "./db";
import type { AlertRec, CollectionRec, Farmer } from "./types";
import { backoffMs } from "./util";

export interface SyncStatus {
  online: boolean;
  syncing: boolean;
  pending: number;
  failed: number; // rejected/conflict items that need the secretary's attention
  lastOkAt: number | null;
  nextRetryAt: number | null;
  lastError: string | null;
}

let status: SyncStatus = {
  online: typeof navigator === "undefined" ? true : navigator.onLine,
  syncing: false, pending: 0, failed: 0, lastOkAt: null, nextRetryAt: null, lastError: null,
};
const listeners = new Set<(s: SyncStatus) => void>();
let timer: ReturnType<typeof setTimeout> | null = null;
let failures = 0;
let running: Promise<void> | null = null;

export const getStatus = () => status;
export function subscribe(fn: (s: SyncStatus) => void) {
  listeners.add(fn);
  fn(status);
  return () => listeners.delete(fn);
}
function emit(patch: Partial<SyncStatus>) {
  status = { ...status, ...patch };
  listeners.forEach((l) => l(status));
}

export async function refreshCounts() {
  const [r, rt, aa] = await Promise.all([db.records.all(), db.rapidTests.all(), db.alertActions.all()]);
  const items = [...r, ...rt, ...aa];
  emit({
    pending: items.filter((x) => x.sync === "pending").length,
    failed: items.filter((x) => x.sync === "rejected" || x.sync === "conflict").length,
  });
}

function scheduleRetry() {
  failures += 1;
  const ms = backoffMs(failures);
  emit({ nextRetryAt: Date.now() + ms });
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => void syncNow(), ms);
}

/** Call after any local save: tries immediately if online, otherwise leaves it queued. */
export function kick() {
  void refreshCounts();
  if (status.online && !status.syncing && !status.nextRetryAt) void syncNow();
}

export function syncNow(): Promise<void> {
  if (running) return running;
  running = run().finally(() => { running = null; });
  return running;
}

const CHUNK = 100;

async function run(): Promise<void> {
  emit({ online: navigator.onLine });
  await refreshCounts();
  const cfg = await getConfig();
  if (!navigator.onLine || !cfg.apiKey) {
    emit({ lastError: cfg.apiKey ? null : "No API key configured" });
    return;
  }
  if (timer) { clearTimeout(timer); timer = null; }
  emit({ syncing: true, nextRetryAt: null, lastError: null });
  try {
    await reconcileSeq();
    await pushRecords();
    await pushRapidTests();
    await pushAlertActions();
    await pull();
    if ((await requeueRetryable()) > 0) await pushRecords(); // farmer list just refreshed: retry once now
    failures = 0;
    emit({ lastOkAt: Date.now(), lastError: null });
  } catch (e) {
    const msg = e instanceof HttpError ? e.message : e instanceof NetworkError ? "Network unreachable" : String(e);
    emit({ lastError: msg });
    // 401/403 will not fix themselves, but keep retrying slowly: the key may be corrected in Settings.
    scheduleRetry();
  } finally {
    emit({ syncing: false });
    await refreshCounts();
  }
}

interface BatchResult { results: { id: string; status: string; error?: string; retryable?: boolean }[] }

/** Highest device_seq the server accepted for this device, or null if none/unknown. */
export async function fetchServerMaxSeq(): Promise<number | null> {
  const r = await api<{ max_device_seq?: number | null }>("/v1/device/seq");
  return typeof r?.max_device_seq === "number" ? r.max_device_seq : null;
}
db.setSeqSeeder(async () => ((await getConfig()).apiKey && navigator.onLine ? fetchServerMaxSeq() : null));

/** Keep the local counter above anything the server already accepted (lost/cleared local state). */
async function reconcileSeq() {
  try {
    const max = await fetchServerMaxSeq();
    if (max !== null) await db.raiseSeq(max);
  } catch (e) {
    if (!(e instanceof HttpError && [404, 405].includes(e.status))) throw e; // older server: skip
  }
}

const MAX_AUTO_RETRIES = 5; // automatic re-queues of a retryable rejection; manual re-queue is unlimited

/** After a farmer-list pull: records rejected as unknown_farmer whose farmer is now known go back to pending. */
export async function requeueRetryable(): Promise<number> {
  const known = new Set((await db.farmers.all()).map((f) => f.code));
  let n = 0;
  for (const r of await db.records.all()) {
    if (r.sync === "rejected" && r.retryable && known.has(r.farmer_code) && r.attempts < MAX_AUTO_RETRIES) {
      await db.records.put({ ...r, sync: "pending", error: undefined, retryable: false });
      n++;
    }
  }
  return n;
}

/** UI action: put a rejected record back in the queue (the server dedupes by id, so this is safe). */
export async function requeueRecord(id: string): Promise<void> {
  const r = (await db.records.all()).find((x) => x.id === id);
  if (!r || r.sync !== "rejected") return;
  await db.records.put({ ...r, sync: "pending", error: undefined, retryable: false });
  kick();
}

async function pushRecords() {
  const pending = (await db.records.all()).filter((r) => r.sync === "pending").sort((a, b) => a.device_seq - b.device_seq);
  for (let i = 0; i < pending.length; i += CHUNK) {
    const chunk = pending.slice(i, i + CHUNK);
    const body = chunk.map(({ sync: _s, attempts: _a, error: _e, day: _d, ...wire }) => wire);
    const out = await postJson<BatchResult>("/v1/collections/batch", { records: body });
    const byId = new Map(out.results.map((r) => [r.id, r]));
    for (const rec of chunk) {
      const res = byId.get(rec.id);
      const next: CollectionRec = { ...rec, attempts: rec.attempts + 1 };
      if (!res) { await db.records.put(next); continue; }
      if (res.status === "created" || res.status === "duplicate") next.sync = "synced";
      else if (res.status === "conflict") { next.sync = "conflict"; next.error = res.error; }
      else { next.sync = "rejected"; next.error = res.error; next.retryable = res.retryable === true; }
      await db.records.put(next);
    }
  }
}

async function pushRapidTests() {
  for (const t of (await db.rapidTests.all()).filter((x) => x.sync === "pending")) {
    const f = new FormData();
    f.set("id", t.id); f.set("analyte", t.analyte); f.set("result", t.result);
    f.set("tested_at", t.tested_at); f.set("farmer_code", t.farmer_code);
    if (t.alert_id) f.set("alert_id", t.alert_id);
    if (t.record_id) f.set("record_id", t.record_id);
    if (t.note) f.set("note", t.note);
    // read_strip asks the server for an optional machine PROPOSAL stored beside the human-entered result.
    if (t.photo) { f.set("photo", t.photo, `${t.id}.jpg`); f.set("read_strip", "true"); }
    try {
      await api("/v1/rapid-tests", { method: "POST", body: f });
      await db.rapidTests.put({ ...t, sync: "synced", attempts: t.attempts + 1, error: undefined });
    } catch (e) {
      if (e instanceof HttpError && [404, 409, 413, 415, 422].includes(e.status)) {
        await db.rapidTests.put({ ...t, sync: "rejected", attempts: t.attempts + 1, error: e.detail });
      } else throw e;
    }
  }
}

async function pushAlertActions() {
  const pending = (await db.alertActions.all()).filter((x) => x.sync === "pending")
    .sort((a, b) => a.created_at.localeCompare(b.created_at));
  for (const a of pending) {
    try {
      await postJson(`/v1/alerts/${a.alert_id}/actions`, {
        action_id: a.id, action: a.action, note: a.note, sample_id: a.sample_id || undefined,
      });
      await db.alertActions.put({ ...a, sync: "synced", attempts: a.attempts + 1, error: undefined });
    } catch (e) {
      if (e instanceof HttpError && [403, 404, 409, 422].includes(e.status)) {
        await db.alertActions.put({ ...a, sync: "rejected", attempts: a.attempts + 1, error: e.detail });
      } else throw e;
    }
  }
}

export async function pull() {
  const farmers = await api<Farmer[]>("/v1/farmers");
  await db.farmers.replace(farmers);
  const alerts = await api<AlertRec[]>("/v1/alerts?status=open,acknowledged,retest_pending,lab_pending");
  await db.alerts.replace(alerts);
}

export function startSyncLoop() {
  window.addEventListener("online", () => { emit({ online: true, nextRetryAt: null }); void syncNow(); });
  window.addEventListener("offline", () => emit({ online: false }));
  document.addEventListener("visibilitychange", () => { if (!document.hidden) void syncNow(); });
  setInterval(() => { if (!status.nextRetryAt) void syncNow(); }, 60_000);
  void syncNow();
}

/** Test hook. */
export function _resetSyncForTests() {
  failures = 0; running = null;
  if (timer) clearTimeout(timer);
  timer = null;
  status = { ...status, syncing: false, pending: 0, failed: 0, lastOkAt: null, nextRetryAt: null, lastError: null };
}
