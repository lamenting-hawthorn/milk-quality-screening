import * as db from "../db";
import { t } from "../i18n";
import { getStatus, kick, syncNow } from "../sync";
import type { AlertAction, AlertActionRec, AlertRec } from "../types";
import { isoLocal, uuid } from "../util";
import { h, toast } from "../ui";

// Local mirror of the server's transition table so offline taps give instant feedback.
const NEXT: Record<AlertAction, Record<string, string>> = {
  acknowledge: { open: "acknowledged" },
  request_retest: { open: "retest_pending", acknowledged: "retest_pending" },
  lab_sample_taken: { open: "lab_pending", acknowledged: "lab_pending", retest_pending: "lab_pending" },
};

export function effectiveStatus(a: AlertRec, actions: AlertActionRec[]): { status: string; queued: boolean } {
  let status = a.status;
  let queued = false;
  for (const x of actions.filter((x) => x.alert_id === a.id && x.sync === "pending").sort((p, q) => p.created_at.localeCompare(q.created_at))) {
    status = NEXT[x.action][status] ?? status;
    queued = true;
  }
  return { status, queued };
}

export async function alertsView(): Promise<HTMLElement> {
  const [alerts, actions, farmers, records] = await Promise.all([db.alerts.all(), db.alertActions.all(), db.farmers.all(), db.records.all()]);
  const fById = new Map(farmers.map((f) => [f.id, f]));
  const rById = new Map(records.map((r) => [r.id, r]));

  const act = async (a: AlertRec, action: AlertAction) => {
    let sample_id: string | undefined;
    if (action === "lab_sample_taken") sample_id = prompt(t("alert.sampleId"))?.trim() || undefined;
    await db.alertActions.put({ id: uuid(), alert_id: a.id, action, sample_id, created_at: isoLocal(), sync: "pending", attempts: 0 });
    toast(t("alert.act.queued"));
    kick();
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };

  const card = (a: AlertRec) => {
    const { status, queued } = effectiveStatus(a, actions);
    const f = fById.get(a.farmer_id);
    const rec = rById.get(a.record_id);
    const btn = (action: AlertAction) => h("button", { class: "btn", disabled: !NEXT[action][status], onclick: () => act(a, action) }, t("alert.act." + action));
    return h("li", { class: `item alert ${a.severity}` },
      h("div", { class: "grow" },
        h("div", {}, h("strong", {}, `${f ? f.code + " " + f.name : ""}`), " ", h("span", { class: `sev ${a.severity}` }, t("alert.severity." + a.severity)),
          " ", h("span", { class: "badge" }, t("alert.status." + status)), queued ? h("span", { class: "badge pending" }, t("status.pending")) : null),
        h("div", { class: "meta" }, `${a.day} ${t("shift." + a.shift)}`),
        h("div", {}, a.message),
        h("div", { class: "row wrap" },
          btn("acknowledge"), btn("request_retest"), btn("lab_sample_taken"),
          h("a", { class: "btn", href: `#/rapid?alert=${a.id}&farmer=${f?.code ?? ""}` }, t("nav.rapid")),
          rec ? h("a", { class: "btn small", href: `#/receipt/${rec.id}` }, t("common.receipt")) : null)));
  };

  return h("section", {},
    h("h2", {}, t("alerts.title")),
    h("p", { class: "note" }, t("alerts.note")),
    h("div", { class: "row" }, h("button", { class: "btn", onclick: async () => { await syncNow(); window.dispatchEvent(new HashChangeEvent("hashchange")); } }, t("alerts.refresh")),
      getStatus().online ? null : h("span", { class: "hint" }, t("alerts.offlineCached"))),
    alerts.length === 0 ? h("p", { class: "empty" }, t("alerts.empty")) : null,
    h("ul", { class: "list" }, alerts.sort((x, y) => y.day.localeCompare(x.day)).map(card)));
}
