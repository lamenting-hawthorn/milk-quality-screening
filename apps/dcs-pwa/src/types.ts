export type Shift = "AM" | "PM";
export type Lang = "en" | "hi" | "gu";
export type SyncState = "pending" | "synced" | "rejected" | "conflict";
export const ANALYTES = ["urea", "detergent", "starch", "sugar", "neutraliser", "salt"] as const;
export type Analyte = (typeof ANALYTES)[number];
export type RapidResult = "positive" | "negative" | "unclear";

export interface Syncable {
  sync: SyncState;
  attempts: number;
  error?: string;
  retryable?: boolean; // server said the rejection may clear (e.g. unknown_farmer)
}

export interface Farmer {
  id: string;
  code: string;
  name: string;
  phone: string | null;
  language: Lang;
  notify_consent: boolean;
}

export interface CollectionRec extends Syncable {
  id: string; // client UUID => idempotency key
  device_seq: number;
  farmer_code: string;
  shift: Shift;
  collected_at: string; // ISO with offset
  day: string; // YYYY-MM-DD (local)
  quantity_l: number;
  fat_pct: number;
  snf_pct: number;
  clr: number;
  amount_inr: number | null;
  source: "manual" | "csv" | "amcu";
}

export interface RapidTestRec extends Syncable {
  id: string;
  farmer_code: string;
  analyte: Analyte;
  result: RapidResult;
  tested_at: string;
  alert_id?: string;
  record_id?: string;
  note?: string;
  photo?: Blob;
}

export type AlertAction = "acknowledge" | "request_retest" | "lab_sample_taken";

export interface AlertActionRec extends Syncable {
  id: string; // action_id
  alert_id: string;
  action: AlertAction;
  note?: string;
  sample_id?: string;
  created_at: string;
}

export interface AlertRec {
  id: string;
  record_id: string;
  farmer_id: string;
  day: string;
  shift: Shift;
  severity: "info" | "watch" | "review";
  message: string;
  status: string;
  sample_id: string | null;
}
