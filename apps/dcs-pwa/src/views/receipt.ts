import * as db from "../db";
import { MAX_CHARS, needsNativeReview, renderReceipt } from "../receipt";
import { LANGS, t } from "../i18n";
import type { Lang } from "../types";
import { h, toast } from "../ui";

export async function receiptView(recordId: string): Promise<HTMLElement> {
  const rec = (await db.records.all()).find((r) => r.id === recordId);
  if (!rec) return h("p", { class: "empty" }, t("common.error"));
  const farmer = await db.farmers.get(rec.farmer_code);
  let lang: Lang = farmer?.language ?? "en";
  const body = h("pre", { class: "receipt" });
  const chars = h("div", { class: "hint" });
  const review = h("div", { class: "warn" });
  const render = () => {
    const text = renderReceipt({ lang, name: farmer?.name ?? rec.farmer_code, day: rec.day, shift: rec.shift,
      quantity_l: rec.quantity_l, fat_pct: rec.fat_pct, snf_pct: rec.snf_pct, amount_inr: rec.amount_inr });
    body.textContent = text;
    chars.textContent = t("receipt.chars", { n: [...text].length }) + (MAX_CHARS ? "" : "");
    review.textContent = needsNativeReview(lang) ? t("receipt.review") : "";
    return text;
  };
  const phone = farmer?.phone?.replace(/[^\d]/g, "");
  const langBtns = LANGS.map((l) => h("button", { class: "btn seg" + (l.code === lang ? " on" : ""), onclick: () => {
    lang = l.code; langBtns.forEach((b, i) => b.classList.toggle("on", LANGS[i].code === lang)); render();
  } }, l.label));
  render();
  return h("section", {},
    h("h2", {}, t("receipt.title")),
    h("div", { class: "label" }, t("receipt.language")), h("div", { class: "row" }, langBtns),
    body, chars, review,
    h("div", { class: "row wrap" },
      h("button", { class: "btn", onclick: async () => { await navigator.clipboard?.writeText(body.textContent ?? ""); toast(t("receipt.copied")); } }, t("receipt.copy")),
      phone ? h("a", { class: "btn", href: `https://wa.me/${phone}?text=${encodeURIComponent(body.textContent ?? "")}`, target: "_blank", rel: "noopener" }, t("receipt.whatsapp"))
            : h("span", { class: "hint" }, t("receipt.noPhone")),
      phone ? h("a", { class: "btn", href: `sms:+${phone}?body=${encodeURIComponent(body.textContent ?? "")}` }, t("receipt.sms")) : null,
      h("a", { class: "btn small", href: "#/today" }, t("common.back"))));
}
