// Minimal promise wrapper over IndexedDB. All data entered by the secretary lives here first.
import type { AlertActionRec, AlertRec, CollectionRec, Farmer, RapidTestRec } from "./types";

const DB_NAME = "dcs-pwa";
const STORES = ["records", "rapidTests", "alertActions", "alerts", "farmers", "kv"] as const;
type Store = (typeof STORES)[number];

let dbp: Promise<IDBDatabase> | null = null;

export function openDb(): Promise<IDBDatabase> {
  if (dbp) return dbp;
  dbp = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      db.createObjectStore("records", { keyPath: "id" }).createIndex("day", "day");
      db.createObjectStore("rapidTests", { keyPath: "id" });
      db.createObjectStore("alertActions", { keyPath: "id" });
      db.createObjectStore("alerts", { keyPath: "id" });
      db.createObjectStore("farmers", { keyPath: "code" });
      db.createObjectStore("kv");
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbp;
}

/** Test helper: forget the cached connection. */
export function _resetDbForTests() {
  dbp = null;
}

function wrap<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((res, rej) => {
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function tx(stores: Store | Store[], mode: IDBTransactionMode) {
  const db = await openDb();
  return db.transaction(stores, mode);
}

export async function put<T>(store: Store, value: T, key?: IDBValidKey): Promise<void> {
  const t = await tx(store, "readwrite");
  await wrap(t.objectStore(store).put(value, key));
}
export async function get<T>(store: Store, key: IDBValidKey): Promise<T | undefined> {
  const t = await tx(store, "readonly");
  return wrap<T | undefined>(t.objectStore(store).get(key));
}
export async function all<T>(store: Store): Promise<T[]> {
  const t = await tx(store, "readonly");
  return wrap<T[]>(t.objectStore(store).getAll());
}
export async function replaceAll<T>(store: Store, values: T[]): Promise<void> {
  const t = await tx(store, "readwrite");
  const s = t.objectStore(store);
  s.clear();
  for (const v of values) s.put(v);
  await new Promise<void>((res, rej) => {
    t.oncomplete = () => res();
    t.onerror = () => rej(t.error);
  });
}

// ---- key/value settings
export const kvGet = <T>(k: string) => get<T>("kv", k);
export const kvSet = <T>(k: string, v: T) => put("kv", v, k);

export const kvDelete = (k: string) => tx("kv", "readwrite").then((t) => wrap(t.objectStore("kv").delete(k)));

/** Asks the server for the highest device_seq it accepted for this device (null = none/unknown/offline). */
type SeqSeeder = () => Promise<number | null>;
let seeder: SeqSeeder | null = null;
export function setSeqSeeder(fn: SeqSeeder | null) { seeder = fn; }

/** Make sure the local counter is at least `floor` (the last allocated seq). Never lowers it. */
export async function raiseSeq(floor: number): Promise<void> {
  const t = await tx("kv", "readwrite");
  const s = t.objectStore("kv");
  const cur = (await wrap<number | undefined>(s.get("device_seq"))) ?? -1;
  if (floor > cur) await wrap(s.put(floor, "device_seq"));
}

/** Allocate the next per-device record sequence number atomically (one readwrite txn).
 *  On first run / after local state was lost the counter is seeded from the server first (if reachable). */
export async function nextSeq(): Promise<number> {
  if (seeder && (await kvGet<number>("device_seq")) === undefined) {
    try {
      const max = await seeder();
      if (max !== null) await raiseSeq(max);
    } catch { /* offline: fall through; the next sync reconciles the counter */ }
  }
  const t = await tx("kv", "readwrite");
  const s = t.objectStore("kv");
  const cur = ((await wrap<number | undefined>(s.get("device_seq"))) ?? -1) + 1;
  await wrap(s.put(cur, "device_seq"));
  return cur;
}

// ---- typed helpers
export const records = {
  put: (r: CollectionRec) => put("records", r),
  all: () => all<CollectionRec>("records"),
  byDay: async (day: string) =>
    (await all<CollectionRec>("records")).filter((r) => r.day === day).sort((a, b) => b.device_seq - a.device_seq),
};
export const rapidTests = { put: (r: RapidTestRec) => put("rapidTests", r), all: () => all<RapidTestRec>("rapidTests") };
export const alertActions = { put: (r: AlertActionRec) => put("alertActions", r), all: () => all<AlertActionRec>("alertActions") };
export const alerts = { all: () => all<AlertRec>("alerts"), replace: (a: AlertRec[]) => replaceAll("alerts", a) };
export const farmers = {
  all: async () => (await all<Farmer>("farmers")).sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true })),
  get: (code: string) => get<Farmer>("farmers", code),
  replace: (f: Farmer[]) => replaceAll("farmers", f),
  put: (f: Farmer) => put("farmers", f),
};
