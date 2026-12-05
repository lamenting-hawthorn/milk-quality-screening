import * as db from "../db";
import { t } from "../i18n";
import { kick } from "../sync";
import { ANALYTES, type Analyte, type RapidResult, type RapidTestRec } from "../types";
import { isoLocal, uuid } from "../util";
import { h, toast } from "../ui";
import { field, syncBadge } from "./shared";

/** Downscale phone-camera photos (often 5-12 MB) to ~1280px JPEG before queueing: saves storage and mobile data. */
export async function shrinkPhoto(file: File, maxSide = 1280, quality = 0.8): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d")!.drawImage(bmp, 0, 0, c.width, c.height);
    const blob = await new Promise<Blob | null>((res) => c.toBlob(res, "image/jpeg", quality));
    return blob ?? file;
  } catch { return file; }
}

export async function rapidView(params: URLSearchParams): Promise<HTMLElement> {
  const farmers = await db.farmers.all();
  let analyte: Analyte | null = null;
  let result: RapidResult | null = null;
  let photo: Blob | undefined;
  const alertId = params.get("alert") ?? undefined;

  const dl = h("datalist", { id: "farmer-codes" }, farmers.map((f) => h("option", { value: f.code }, f.name)));
  const code = h("input", { type: "text", inputMode: "numeric", list: "farmer-codes", value: params.get("farmer") ?? "", autocomplete: "off" });
  const photoState = h("span", { class: "hint" });
  const cam = h("input", { type: "file", accept: "image/*", capture: "environment", hidden: true, onchange: async () => {
    const f = cam.files?.[0];
    if (f) { photo = await shrinkPhoto(f); photoState.textContent = t("rapid.photoDone") + ` (${Math.round(photo.size / 1024)} KB)`; }
  } });

  const group = <T extends string>(items: readonly T[], label: (x: T) => string, set: (x: T) => void, cls = "") => {
    const btns = items.map((x) => h("button", { type: "button", class: `btn seg ${cls}`, onclick: () => {
      set(x); btns.forEach((b, i) => b.classList.toggle("on", items[i] === x));
    } }, label(x)));
    return h("div", { class: "row wrap" }, btns);
  };

  const recent = (await db.rapidTests.all()).sort((a, b) => b.tested_at.localeCompare(a.tested_at)).slice(0, 8);

  return h("section", {},
    h("h2", {}, t("rapid.title")), dl,
    field(t("entry.farmer"), code),
    h("div", { class: "label" }, t("rapid.analyte")),
    group(ANALYTES, (a) => t("analyte." + a), (a) => (analyte = a)),
    h("div", { class: "label" }, t("rapid.result")),
    group(["positive", "negative", "unclear"] as const, (r) => t("result." + r), (r) => (result = r), "r"),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn", onclick: () => cam.click() }, t("rapid.photo")), cam, photoState),
    h("button", { type: "button", class: "btn primary big", onclick: async () => {
      if (!analyte || !result || !code.value.trim()) { toast(t("entry.invalid"), "err"); return; }
      const rec: RapidTestRec = { id: uuid(), farmer_code: code.value.trim(), analyte, result, tested_at: isoLocal(),
        alert_id: alertId, photo, sync: "pending", attempts: 0 };
      await db.rapidTests.put(rec);
      kick();
      toast(t("rapid.saved"));
      location.hash = alertId ? "#/alerts" : "#/today";
    } }, t("rapid.save")),
    h("h3", {}, t("rapid.recent")),
    h("ul", { class: "list" }, recent.map((r) => h("li", { class: "item" },
      h("div", { class: "grow" }, `${r.farmer_code} | ${t("analyte." + r.analyte)}: ${t("result." + r.result)}`, r.photo ? " (photo)" : "",
        r.error ? h("div", { class: "err" }, r.error) : null),
      syncBadge(r)))));
}
