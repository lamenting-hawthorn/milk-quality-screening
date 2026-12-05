import { kvGet, kvSet } from "./db";

export interface ApiConfig { apiUrl: string; apiKey: string }

/** TODO(prod): do not keep long-lived keys in IndexedDB; use device enrolment + short-lived tokens. */
export async function getConfig(): Promise<ApiConfig> {
  return {
    apiUrl: ((await kvGet<string>("apiUrl")) ?? import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, ""),
    // The demo key is only ever read in dev builds; vite.config.ts refuses a production build that sets it.
    apiKey: (await kvGet<string>("apiKey")) ?? (import.meta.env.DEV ? import.meta.env.VITE_DEMO_API_KEY : undefined) ?? "",
  };
}
export async function setConfig(c: Partial<ApiConfig>) {
  if (c.apiUrl !== undefined) await kvSet("apiUrl", c.apiUrl);
  if (c.apiKey !== undefined) await kvSet("apiKey", c.apiKey);
}

export class HttpError extends Error {
  constructor(public status: number, public detail: string) {
    super(`HTTP ${status}: ${detail}`);
  }
}
export class NetworkError extends Error {}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const cfg = await getConfig();
  if (!cfg.apiKey) throw new HttpError(401, "No API key configured");
  let res: Response;
  try {
    res = await fetch(cfg.apiUrl + path, {
      ...init,
      headers: { ...(init.headers ?? {}), "X-API-Key": cfg.apiKey },
    });
  } catch (e) {
    throw new NetworkError(String(e));
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* non-JSON error body */ }
    throw new HttpError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const postJson = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
