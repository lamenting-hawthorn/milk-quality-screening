import * as db from "../db";
import { t } from "../i18n";
import { kick } from "../sync";
import { defaultShift, isoLocal, today, uuid } from "../util";
import { h, toast } from "../ui";
import { api, HttpError, NetworkError } from "../api";
import { proposalToForm, ReviewGate, type ExtractionResp } from "../scan";
import type { CollectionRec, Shift } from "../types";
import { shrinkPhoto } from "./rapid";
import { field, numInput } from "./shared";

export async function entryView(): Promise<HTMLElement> {
  const farmers = await db.farmers.all();
  let shift: Shift = defaultShift();
  const code = h("input", { name: "code", type: "text", inputMode: "numeric", autocomplete: "off", enterKeyHint: "next", autofocus: true });
  const who = h("div", { class: "who" });
  const qty = numInput("qty"), fat = numInput("fat"), snf = numInput("snf"), clr = numInput("clr"), amt = numInput("amt");
  const warnUnchecked = h("div", { class: "warn", role: "alert" }); // flagged scan values still waiting for a person
  const warnRange = h("div", { class: "warn", role: "alert" }); // plausibility warning (separate from the above)
  const shiftBtns = (["AM", "PM"] as Shift[]).map((s) =>
    h("button", { type: "button", class: "btn seg" + (s === shift ? " on" : ""), onclick: () => {
      shift = s; shiftBtns.forEach((b, i) => b.classList.toggle("on", (["AM", "PM"] as Shift[])[i] === s));
    } }, t("shift." + s)));

  // "Scan slip": a photo is read on the server into PROPOSED values. Nothing is saved until the secretary taps Save, and
  // every value that is not clean stays highlighted and BLOCKS Save until that field has been confirmed with its own
  // "Value is correct" button or edited (ReviewGate; there is no "tap Save twice" shortcut for these). The range warning
  // below is a separate, second kind of check.
  const inputs: Record<string, HTMLInputElement> = { code, qty, fat, snf, clr, amt };
  const labelKey: Record<string, string> = { code: "entry.farmer", qty: "entry.qty", fat: "entry.fat", snf: "entry.snf", clr: "entry.clr", amt: "entry.amount" };
  const gate = new ReviewGate();
  const scanNote = h("div", { class: "note", hidden: true });
  const confirmBtns: Record<string, HTMLButtonElement> = {};
  for (const k of Object.keys(inputs)) {
    confirmBtns[k] = h("button", { type: "button", class: "btn confirm-field", hidden: true, onclick: () => { gate.confirm(k); paint(k); } }, t("scan.confirm"));
  }
  const paint = (k: string) => {
    const on = gate.isFlagged(k);
    inputs[k].closest("label")?.classList.toggle("review-field", on);
    confirmBtns[k].hidden = !on;
    if (!gate.pending().length) warnUnchecked.textContent = "";
  };
  Object.keys(inputs).forEach((k) => inputs[k].addEventListener("input", () => { gate.edit(k); warnRange.textContent = ""; paint(k); }));
  const withConfirm = (k: string, label: string, el: HTMLElement) => h("div", { class: "fieldwrap" }, field(label, el), confirmBtns[k]);
  const scanState = h("span", { class: "hint" });
  const cam = h("input", { type: "file", accept: "image/*", capture: "environment", hidden: true, onchange: async () => {
    const f = cam.files?.[0];
    cam.value = "";
    if (!f) return;
    scanState.textContent = t("scan.reading");
    try {
      const photo = await shrinkPhoto(f);
      const body = new FormData();
      body.append("doc_type", "receipt");
      body.append("photo", photo, "slip.jpg");
      const proposal = proposalToForm(await api<ExtractionResp>("/v1/extractions", { method: "POST", body }));
      gate.load(proposal.unchecked);
      warnUnchecked.textContent = ""; warnRange.textContent = "";
      (Object.keys(inputs) as (keyof typeof inputs)[]).forEach((k) => {
        inputs[k].value = proposal[k as "code"];
        paint(k);
      });
      if (proposal.shift) { shift = proposal.shift; shiftBtns.forEach((b, i) => b.classList.toggle("on", (["AM", "PM"] as Shift[])[i] === shift)); }
      refreshWho();
      const other = proposal.slipDate && proposal.slipDate !== today() ? t("scan.otherDate", { d: proposal.slipDate }) : "";
      scanNote.textContent = t("scan.done") + (other ? " " + other : "");
      scanNote.hidden = false;
      scanState.textContent = "";
    } catch (e) {
      scanNote.hidden = true;
      scanState.textContent = e instanceof NetworkError ? t("scan.offline")
        : e instanceof HttpError && e.status === 503 ? t("scan.unavailable") : t("scan.failed");
    }
  } });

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
    const check = gate.evaluate(odd);
    if (check === "unchecked") {
      const order = Object.keys(inputs);
      const pending = gate.pending(order);
      warnUnchecked.textContent = t("scan.unchecked", { fields: pending.map((k) => t(labelKey[k])).join(", ") });
      inputs[pending[0]].focus();
      return; // never saved with an unconfirmed scanned value
    }
    if (check === "range") { warnRange.textContent = t("entry.range"); return; } // one deliberate second tap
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
    warnUnchecked.textContent = ""; warnRange.textContent = ""; who.textContent = ""; scanNote.hidden = true;
    gate.reset();
    Object.keys(inputs).forEach((k) => paint(k));
    code.focus();
  } }, t("entry.save"));

  return h("section", {},
    h("h2", {}, t("entry.title")),
    h("div", { class: "row" }, shiftBtns),
    h("div", { class: "scan-row" }, h("button", { type: "button", class: "btn", onclick: () => cam.click() }, t("scan.button")), cam, scanState),
    scanNote,
    withConfirm("code", t("entry.farmer"), code), who,
    h("div", { class: "grid2" },
      withConfirm("qty", t("entry.qty"), qty), withConfirm("fat", t("entry.fat"), fat),
      withConfirm("snf", t("entry.snf"), snf), withConfirm("clr", t("entry.clr"), clr)),
    withConfirm("amt", t("entry.amount"), amt), warnUnchecked, warnRange, save);
}
