import * as db from "../db";
import { t } from "../i18n";
import { kick } from "../sync";
import { defaultShift, isoLocal, today, uuid } from "../util";
import { h, toast } from "../ui";
import type { CollectionRec, Shift } from "../types";
import { field, numInput } from "./shared";

export async function entryView(): Promise<HTMLElement> {
  const farmers = await db.farmers.all();
  let shift: Shift = defaultShift();
  const code = h("input", { name: "code", type: "text", inputMode: "numeric", autocomplete: "off", enterKeyHint: "next", autofocus: true });
  const who = h("div", { class: "who" });
  const qty = numInput("qty"), fat = numInput("fat"), snf = numInput("snf"), clr = numInput("clr"), amt = numInput("amt");
  const warn = h("div", { class: "warn" });
  const shiftBtns = (["AM", "PM"] as Shift[]).map((s) =>
    h("button", { type: "button", class: "btn seg" + (s === shift ? " on" : ""), onclick: () => {
      shift = s; shiftBtns.forEach((b, i) => b.classList.toggle("on", (["AM", "PM"] as Shift[])[i] === s));
    } }, t("shift." + s)));

  const lookup = () => farmers.find((f) => f.code === code.value.trim());
  const refreshWho = () => {
    const f = lookup();
    who.textContent = !code.value ? "" : f ? f.name : t("entry.farmerUnknown");
    who.className = "who" + (code.value && !f ? " bad" : "");
  };
  code.addEventListener("input", refreshWho);

  // Enter moves to the next field so the whole entry can be done from the numeric keypad.
  const order = [code, qty, fat, snf, clr, amt];
  order.forEach((el, i) => el.addEventListener("keydown", (e) => {
    if ((e as KeyboardEvent).key === "Enter") { e.preventDefault(); (order[i + 1] ?? save).focus(); }
  }));
  const n = (el: HTMLInputElement) => Number(el.value.replace(",", "."));

  const save = h("button", { type: "button", class: "btn primary big", onclick: async () => {
    const f = lookup();
    const vals = { q: n(qty), fa: n(fat), s: n(snf), c: n(clr) };
    const ok = f && vals.q > 0 && vals.q <= 500 && vals.fa >= 0 && vals.fa <= 15 && vals.s >= 0 && vals.s <= 15
      && vals.c >= 0 && vals.c <= 45 && [qty, fat, snf, clr].every((el) => el.value.trim() !== "");
    if (!ok) { toast(t("entry.invalid"), "err"); return; }
    const odd = vals.fa < 2 || vals.fa > 9 || vals.s < 6.5 || vals.s > 10.5 || vals.c < 20 || vals.c > 36;
    if (odd && warn.textContent === "") { warn.textContent = t("entry.range"); return; } // second tap confirms
    const now = new Date();
    const rec: CollectionRec = {
      id: uuid(), device_seq: await db.nextSeq(), farmer_code: f.code, shift, collected_at: isoLocal(now), day: today(),
      quantity_l: vals.q, fat_pct: vals.fa, snf_pct: vals.s, clr: vals.c,
      amount_inr: amt.value.trim() ? n(amt) : null, source: "manual", sync: "pending", attempts: 0,
    };
    await db.records.put(rec);
    kick();
    toast(t("entry.saved", { name: f.name }));
    [code, qty, fat, snf, clr, amt].forEach((el) => (el.value = ""));
    warn.textContent = ""; who.textContent = "";
    code.focus();
  } }, t("entry.save"));

  return h("section", {},
    h("h2", {}, t("entry.title")),
    h("div", { class: "row" }, shiftBtns),
    field(t("entry.farmer"), code), who,
    h("div", { class: "grid2" },
      field(t("entry.qty"), qty), field(t("entry.fat"), fat), field(t("entry.snf"), snf), field(t("entry.clr"), clr)),
    field(t("entry.amount"), amt), warn, save);
}
