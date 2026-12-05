import { t } from "../i18n";
import { h } from "../ui";
import type { Syncable } from "../types";

export function syncBadge(x: Syncable) {
  return h("span", { class: `badge ${x.sync}`, title: x.error ?? "" }, t(`status.${x.sync}`));
}

export function field(label: string, input: HTMLElement, hint?: string) {
  return h("label", { class: "field" }, h("span", { class: "label" }, label), input, hint ? h("span", { class: "hint" }, hint) : null);
}

export function numInput(name: string, opts: { step?: string; max?: string; placeholder?: string } = {}) {
  return h("input", {
    name, type: "text", inputMode: "decimal", autocomplete: "off", step: opts.step ?? "0.1",
    placeholder: opts.placeholder ?? "", enterKeyHint: "next",
  });
}
