import { getConfig, setConfig } from "../api";
import * as db from "../db";
import { LANGS, getLang, setLang, t } from "../i18n";
import { syncNow } from "../sync";
import type { Lang } from "../types";
import { h, toast } from "../ui";
import { field } from "./shared";

export async function settingsView(rerender: () => void): Promise<HTMLElement> {
  const cfg = await getConfig();
  const url = h("input", { type: "url", value: cfg.apiUrl });
  const key = h("input", { type: "password", value: cfg.apiKey, autocomplete: "off" });
  const nFarmers = (await db.farmers.all()).length;
  return h("section", {},
    h("h2", {}, t("settings.title")),
    h("div", { class: "label" }, t("settings.language")),
    h("div", { class: "row" }, LANGS.map((l) => h("button", { class: "btn seg" + (l.code === getLang() ? " on" : ""),
      onclick: () => { setLang(l.code as Lang); rerender(); } }, l.label))),
    h("p", { class: "note" }, t("settings.reviewNote")),
    field(t("settings.apiUrl"), url), field(t("settings.apiKey"), key),
    h("button", { class: "btn primary", onclick: async () => { await setConfig({ apiUrl: url.value.trim(), apiKey: key.value.trim() }); toast("OK"); void syncNow(); } }, t("settings.save")),
    h("p", {}, t("settings.farmers", { n: nFarmers })),
    h("button", { class: "btn", onclick: async () => { await syncNow(); rerender(); } }, t("settings.refreshFarmers")));
}
