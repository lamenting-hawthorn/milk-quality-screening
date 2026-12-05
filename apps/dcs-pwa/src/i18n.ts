import en from "./locales/en.json";
import hi from "./locales/hi.json";
import gu from "./locales/gu.json";
import type { Lang } from "./types";

type Dict = Record<string, unknown>;
const dicts: Record<Lang, Dict> = { en, hi, gu };
let current: Lang = ((typeof localStorage !== "undefined" && (localStorage.getItem("lang") as Lang)) || "en") as Lang;

export const LANGS: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "gu", label: "ગુજરાતી" },
];

export const getLang = () => current;
export function setLang(l: Lang) {
  current = l;
  localStorage.setItem("lang", l);
  document.documentElement.lang = l;
}
/** True for locales whose strings were machine-generated and still need native-speaker review. */
export const isMachineTranslated = (l: Lang) => (dicts[l]._meta as { status: string }).status !== "source";

export function t(key: string, vars: Record<string, string | number> = {}): string {
  const raw = (dicts[current][key] ?? dicts.en[key] ?? key) as string;
  return raw.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));
}

export const localeKeys = (l: Lang) => Object.keys(dicts[l]).filter((k) => k !== "_meta");
