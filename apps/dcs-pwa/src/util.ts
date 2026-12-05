export function uuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16)); // insecure-context fallback
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/** ISO-8601 with the device's local UTC offset, e.g. 2026-11-02T06:00:00+05:30 */
export function isoLocal(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  const off = -d.getTimezoneOffset();
  const sign = off >= 0 ? "+" : "-";
  const a = Math.abs(off);
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}${sign}${p(Math.floor(a / 60))}:${p(a % 60)}`;
}
export const dayOf = (iso: string) => iso.slice(0, 10);
export const today = () => isoLocal().slice(0, 10);
export const defaultShift = (d = new Date()) => (d.getHours() < 12 ? "AM" : "PM") as "AM" | "PM";

/** Exponential backoff with jitter: 5s, 10s, 20s ... capped at 5 min. */
export function backoffMs(failures: number, rnd = Math.random): number {
  const base = Math.min(5000 * 2 ** Math.max(0, failures - 1), 300_000);
  return Math.round(base * (0.75 + rnd() * 0.5));
}
