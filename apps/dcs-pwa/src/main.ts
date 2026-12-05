import "./style.css";
import { registerSW } from "virtual:pwa-register";
import { getLang, setLang, t } from "./i18n";
import { getStatus, startSyncLoop, subscribe, syncNow } from "./sync";
import type { SyncStatus } from "./sync";
import { h } from "./ui";
import { alertsView } from "./views/alerts";
import { entryView } from "./views/entry";
import { rapidView } from "./views/rapid";
import { receiptView } from "./views/receipt";
import { settingsView } from "./views/settings";
import { todayView } from "./views/today";

registerSW({ immediate: true }); // service worker precaches the app shell for offline use
setLang(getLang());

const root = document.getElementById("app")!;
const bar = h("div", { class: "syncbar" });
const main = h("main", {});
const nav = h("nav", {});
root.append(bar, main, nav);

function fmtAgo(ms: number | null) {
  if (!ms) return t("sync.never");
  return t("sync.lastOk", { t: new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) });
}

let tick: ReturnType<typeof setInterval> | undefined;
function renderBar(s: SyncStatus) {
  const retry = s.nextRetryAt ? Math.max(0, Math.round((s.nextRetryAt - Date.now()) / 1000)) : null;
  bar.className = "syncbar " + (!s.online ? "off" : s.lastError ? "warn" : s.pending ? "wait" : "ok");
  bar.replaceChildren(...[
    h("span", {}, s.online ? t("sync.online") : t("sync.offline")),
    h("span", {}, s.syncing ? t("sync.syncing") : s.pending ? t("sync.pending", { n: s.pending }) : t("sync.allSynced")),
    s.failed ? h("span", { class: "bad" }, t("sync.failedItems", { n: s.failed })) : null,
    retry !== null ? h("span", {}, t("sync.retryIn", { s: retry })) : h("span", { class: "dim" }, fmtAgo(s.lastOkAt)),
    s.lastError ? h("span", { class: "dim", title: s.lastError }, s.lastError) : null,
    h("button", { class: "btn small", onclick: () => void syncNow() }, t("sync.now"))].filter((x): x is HTMLElement => x !== null));
  clearInterval(tick);
  if (s.nextRetryAt) tick = setInterval(() => renderBar(getStatus()), 1000);
}
subscribe(renderBar);

const TABS = [["today", "nav.today"], ["entry", "nav.entry"], ["rapid", "nav.rapid"], ["alerts", "nav.alerts"], ["settings", "nav.settings"]];

async function render() {
  const [, path = "today", arg] = location.hash.replace(/\?.*/, "").split("/");
  const params = new URLSearchParams(location.hash.split("?")[1] ?? "");
  nav.replaceChildren(...TABS.map(([p, k]) => h("a", { href: `#/${p}`, class: p === path ? "on" : "" }, t(k))));
  document.title = t("app.title");
  let view: HTMLElement;
  try {
    view = path === "entry" ? await entryView()
      : path === "rapid" ? await rapidView(params)
      : path === "alerts" ? await alertsView()
      : path === "receipt" ? await receiptView(arg)
      : path === "settings" ? await settingsView(render)
      : await todayView();
  } catch (e) {
    view = h("p", { class: "err" }, `${t("common.error")}: ${e}`);
  }
  main.replaceChildren(view);
  renderBar(getStatus());
}

window.addEventListener("hashchange", render);
let lastPending = -1;
subscribe((s) => { // refresh the visible list when a sync completes or the queue changes
  if (s.pending !== lastPending && !s.syncing && lastPending !== -1) void render();
  lastPending = s.pending;
});
void render();
startSyncLoop();
