import * as db from "../db";
import { parseAmcuCsv } from "../csv";
import { t } from "../i18n";
import { kick, requeueRecord } from "../sync";
import { defaultShift, isoLocal, today, uuid } from "../util";
import { h, toast } from "../ui";
import type { CollectionRec } from "../types";
import { syncBadge } from "./shared";

export async function todayView(): Promise<HTMLElement> {
  const day = today();
  const rows = await db.records.byDay(day);
  const farmers = new Map((await db.farmers.all()).map((f) => [f.code, f]));
  const litres = rows.reduce((s, r) => s + r.quantity_l, 0);

  const file = h("input", { type: "file", accept: ".csv,text/csv,text/plain", hidden: true, onchange: async () => {
    const f = file.files?.[0];
    if (!f) return;
    const res = parseAmcuCsv(await f.text());
    const known = new Set((await db.farmers.all()).map((x) => x.code));
    const errors = [...res.errors];
    let n = 0;
    for (const row of res.rows) {
      if (known.size && !known.has(row.farmer_code)) {
        errors.push({ line: 0, message: `unknown farmer ${row.farmer_code}` });
        continue;
      }
      const now = new Date();
      let when = isoLocal(now);
      if (row.time) when = `${day}T${row.time.padStart(5, "0")}:00${when.slice(19)}`;
      const rec: CollectionRec = {
        id: uuid(), device_seq: await db.nextSeq(), farmer_code: row.farmer_code, shift: row.shift ?? defaultShift(now),
        collected_at: when, day, quantity_l: row.quantity_l, fat_pct: row.fat_pct, snf_pct: row.snf_pct, clr: row.clr,
        amount_inr: row.amount_inr, source: "csv", sync: "pending", attempts: 0,
      };
      await db.records.put(rec);
      n++;
    }
    kick();
    toast(t("today.importDone", { n, e: errors.length }), errors.length ? "err" : "ok");
    if (errors.length) alert(t("today.importErrors") + ":\n" + errors.slice(0, 20).map((e) => `${e.line ? "line " + e.line + ": " : ""}${e.message}`).join("\n"));
    location.hash = "#/today";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } });

  return h("section", {},
    h("h2", {}, t("today.title"), " ", h("small", {}, day)),
    h("p", { class: "summary" }, t("today.total", { n: new Set(rows.map((r) => r.farmer_code)).size, l: litres.toFixed(1) })),
    h("div", { class: "row" },
      h("a", { class: "btn primary", href: "#/entry" }, "+ " + t("nav.entry")),
      h("button", { class: "btn", onclick: () => file.click() }, t("today.import")), file),
    rows.length === 0 ? h("p", { class: "empty" }, t("today.empty")) : null,
    h("ul", { class: "list" }, rows.map((r) => {
      const f = farmers.get(r.farmer_code);
      return h("li", { class: "item" },
        h("div", { class: "grow" },
          h("strong", {}, `${r.farmer_code} ${f?.name ?? ""}`),
          h("div", { class: "meta" }, `${t("shift." + r.shift)} | ${r.quantity_l} L | F ${r.fat_pct} | SNF ${r.snf_pct} | CLR ${r.clr}`),
          r.error ? h("div", { class: "err" }, r.error) : null),
        syncBadge(r),
        r.sync === "rejected" ? h("button", { class: "btn small", onclick: async () => {
          await requeueRecord(r.id);
          window.dispatchEvent(new HashChangeEvent("hashchange"));
        } }, t("common.requeue")) : null,
        h("a", { class: "btn small", href: `#/receipt/${r.id}` }, t("common.receipt")));
    })));
}
