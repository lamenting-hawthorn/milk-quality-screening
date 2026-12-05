import type { Shift } from "./types";

/** Shape of POST /v1/extractions (document type "receipt"). Values are PROPOSALS read from a photo. */
export interface ExtractionField {
  value: string | number | null;
  confidence: number;
  status: "ok" | "review" | "missing";
  issues: string[];
}
export interface ExtractionResp {
  status: "proposed";
  requires_confirmation: true;
  doc_type: string;
  proposed: Record<string, unknown>;
  fields: Record<string, ExtractionField>;
  warnings: string[];
}

export interface ScanForm {
  code: string; qty: string; fat: string; snf: string; clr: string; amt: string;
  shift: Shift | null;
  slipDate: string | null; // ISO date printed on the slip (the record is still saved for today)
  /** Form keys the secretary has not yet looked at: not "ok" (low confidence, implausible, unknown farmer, missing). */
  unchecked: Set<string>;
}

const MAP = { farmer_id: "code", quantity_l: "qty", fat_pct: "fat", snf_pct: "snf", clr: "clr", amount_inr: "amt" } as const;

/** Turn a proposal into form values. Nothing is saved; every field that is not clean stays flagged until edited. */
export function proposalToForm(r: ExtractionResp): ScanForm {
  const out: ScanForm = { code: "", qty: "", fat: "", snf: "", clr: "", amt: "", shift: null, slipDate: null, unchecked: new Set() };
  for (const [src, dst] of Object.entries(MAP) as [keyof typeof MAP, (typeof MAP)[keyof typeof MAP]][]) {
    const f = r.fields[src];
    if (f && f.value !== null && f.value !== undefined) out[dst] = String(f.value);
    if (!f || f.status !== "ok") { if (dst !== "amt" || f) out.unchecked.add(dst); }
  }
  const sh = r.fields.shift;
  if (sh && (sh.value === "AM" || sh.value === "PM")) out.shift = sh.value;
  const d = r.fields.date;
  if (d && typeof d.value === "string") out.slipDate = d.value;
  return out;
}
