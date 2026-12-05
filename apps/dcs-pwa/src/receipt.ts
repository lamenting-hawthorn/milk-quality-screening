// Mirrors apps/api/dcs_api/receipts.py. Both read apps/shared/receipt_templates.json.
import tpl from "../../shared/receipt_templates.json";
import type { Lang, Shift } from "./types";

export const MAX_CHARS: number = tpl.max_chars;
type LangCfg = { review_status: string; shift: Record<Shift, string>; template: string };
const langs = tpl.languages as Record<Lang, LangCfg>;

export const needsNativeReview = (l: Lang) => langs[l].review_status !== "source";

const amount = (a: number | null) => {
  if (a === null) return "-";
  const t = a.toFixed(2);
  return t.endsWith(".00") ? t.slice(0, -3) : t;
};

export interface ReceiptInput {
  lang: Lang;
  name: string;
  day: string; // YYYY-MM-DD
  shift: Shift;
  quantity_l: number;
  fat_pct: number;
  snf_pct: number;
  amount_inr: number | null;
}

export function renderReceipt(i: ReceiptInput): string {
  const cfg = langs[i.lang] ?? langs.en;
  const [, mm, dd] = i.day.split("-");
  const fill = (name: string) =>
    cfg.template
      .replace("{date}", `${dd}/${mm}`)
      .replace("{shift}", cfg.shift[i.shift])
      .replace("{name}", name)
      .replace("{qty}", i.quantity_l.toFixed(1))
      .replace("{fat}", i.fat_pct.toFixed(1))
      .replace("{snf}", i.snf_pct.toFixed(1))
      .replace("{amount}", amount(i.amount_inr));
  let name = i.name.trim().split(/\s+/).join(" ");
  let text = fill(name);
  while ([...text].length > MAX_CHARS && name.length > 1) {
    const over = [...text].length - MAX_CHARS;
    name = name.slice(0, Math.max(1, name.length - over - 1)).trimEnd() + ".";
    text = fill(name);
  }
  return text;
}
