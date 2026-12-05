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

export type SaveCheck = "ok" | "unchecked" | "range";

/**
 * The gate between "values proposed from a photo" and "a saved record".
 *
 * Every field that was flagged (not clean, missing, unknown farmer) must be explicitly confirmed ("this value is correct")
 * or edited, one by one. There is no "tap Save again" shortcut for these: `evaluate` returns "unchecked" for as long as
 * any flagged field is pending. The plausibility warning (fat/SNF/CLR outside the normal range) is a separate, second
 * kind of check: it asks for one deliberate second Save tap, and any edit asks again.
 */
export class ReviewGate {
  private flagged = new Set<string>();
  private rangeAsked = false;

  /** A new proposal replaces everything that was pending. */
  load(keys: Iterable<string>): void {
    this.flagged = new Set(keys);
    this.rangeAsked = false;
  }
  isFlagged(key: string): boolean {
    return this.flagged.has(key);
  }
  /** Pending (flagged and not yet confirmed or edited) keys, in the order given by `order` when supplied. */
  pending(order: readonly string[] = []): string[] {
    const keys = [...this.flagged];
    return keys.sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));
  }
  /** The person says "this value is correct". Returns true if the field was pending. */
  confirm(key: string): boolean {
    return this.flagged.delete(key);
  }
  /** Editing a field counts as having looked at it, and invalidates a previous plausibility confirmation. */
  edit(key: string): void {
    this.flagged.delete(key);
    this.rangeAsked = false;
  }
  evaluate(outOfRange: boolean): SaveCheck {
    if (this.flagged.size) return "unchecked";
    if (outOfRange && !this.rangeAsked) {
      this.rangeAsked = true;
      return "range";
    }
    return "ok";
  }
  reset(): void {
    this.flagged.clear();
    this.rangeAsked = false;
  }
}
