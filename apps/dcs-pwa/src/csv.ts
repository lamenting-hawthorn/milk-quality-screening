// Import of an AMCU export. AMCU vendors differ, so columns are matched by alias.
// TODO(field): collect real exports from the AMCU makes in use and add vendor-specific profiles.
export interface CsvRow {
  farmer_code: string;
  quantity_l: number;
  fat_pct: number;
  snf_pct: number;
  clr: number;
  amount_inr: number | null;
  time?: string; // HH:MM if present
  shift?: "AM" | "PM";
}
export interface CsvResult {
  rows: CsvRow[];
  errors: { line: number; message: string }[];
}

const ALIASES: Record<string, string[]> = {
  farmer_code: ["farmer", "farmer code", "farmer_code", "member", "member code", "member id", "code", "id", "pourer", "supplier"],
  quantity_l: ["qty", "quantity", "milk qty", "milk quantity", "litres", "liters", "volume", "weight"],
  fat_pct: ["fat", "fat%", "fat %", "fat_pct"],
  snf_pct: ["snf", "snf%", "snf %", "snf_pct"],
  clr: ["clr", "lr"],
  amount_inr: ["amount", "amt", "value", "total", "amount (rs)", "amount_inr"],
  time: ["time", "collected at", "timestamp"],
  shift: ["shift", "session"],
};

export function splitCsvLine(line: string, delim: string): string[] {
  const out: string[] = [];
  let cur = "";
  let q = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (q) {
      if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (c === '"') q = false;
      else cur += c;
    } else if (c === '"') q = true;
    else if (c === delim) { out.push(cur.trim()); cur = ""; }
    else cur += c;
  }
  out.push(cur.trim());
  return out;
}

export function parseAmcuCsv(text: string): CsvResult {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/).filter((l) => l.trim() !== "");
  const result: CsvResult = { rows: [], errors: [] };
  if (lines.length < 2) {
    result.errors.push({ line: 1, message: "File has no data rows" });
    return result;
  }
  const delim = [",", ";", "\t"].sort((a, b) => lines[0].split(b).length - lines[0].split(a).length)[0];
  const header = splitCsvLine(lines[0], delim).map((h) => h.toLowerCase());
  const idx: Record<string, number> = {};
  for (const [field, names] of Object.entries(ALIASES)) {
    const i = header.findIndex((h) => names.includes(h));
    if (i >= 0) idx[field] = i;
  }
  for (const req of ["farmer_code", "quantity_l", "fat_pct", "snf_pct", "clr"]) {
    if (!(req in idx)) {
      result.errors.push({ line: 1, message: `Missing column for ${req}` });
    }
  }
  if (result.errors.length) return result;
  const num = (s: string | undefined) => (s === undefined || s === "" ? NaN : Number(s.replace(",", ".")));
  for (let n = 1; n < lines.length; n++) {
    const cells = splitCsvLine(lines[n], delim);
    const get = (f: string) => (f in idx ? cells[idx[f]] : undefined);
    const row: CsvRow = {
      farmer_code: (get("farmer_code") ?? "").trim(),
      quantity_l: num(get("quantity_l")),
      fat_pct: num(get("fat_pct")),
      snf_pct: num(get("snf_pct")),
      clr: num(get("clr")),
      amount_inr: "amount_inr" in idx && get("amount_inr") ? num(get("amount_inr")) : null,
    };
    const t = get("time");
    if (t) row.time = t.match(/(\d{1,2}):(\d{2})/)?.[0];
    const s = (get("shift") ?? "").toUpperCase();
    if (s.startsWith("M") || s === "AM") row.shift = "AM";
    else if (s.startsWith("E") || s === "PM") row.shift = "PM";
    const bad =
      !row.farmer_code ? "missing farmer code"
      : !(row.quantity_l > 0 && row.quantity_l <= 500) ? "quantity out of range"
      : !(row.fat_pct >= 0 && row.fat_pct <= 15) ? "fat out of range"
      : !(row.snf_pct >= 0 && row.snf_pct <= 15) ? "SNF out of range"
      : Number.isNaN(row.clr) || row.clr < 0 || row.clr > 45 ? "CLR out of range"
      : row.amount_inr !== null && Number.isNaN(row.amount_inr) ? "amount not a number"
      : null;
    if (bad) result.errors.push({ line: n + 1, message: bad });
    else result.rows.push(row);
  }
  return result;
}
