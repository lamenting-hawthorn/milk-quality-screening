import type { ApiResponse, ApiSuccess, Session } from "./types";

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
    public readonly retryable = false,
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  options: RequestInit = {},
  session?: Session | null,
): Promise<ApiSuccess<T>> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.method && options.method !== "GET") {
    headers.set("Content-Type", "application/json");
    if (!session) throw new ApiError("NO_CONTEXT", "The browser session is not ready.", 401);
    headers.set("X-CSRF-Token", session.csrf);
    headers.set("X-Session-Generation", String(session.generation));
  }
  const response = await fetch(path, { credentials: "same-origin", ...options, headers });
  const body = (await response.json()) as ApiResponse<T>;
  if (!response.ok || !body.ok) {
    if (!body.ok) throw new ApiError(body.error.code, body.error.message, response.status, body.error.retryable);
    throw new ApiError("INTERNAL", "MilkLine returned an unexpected response.", response.status);
  }
  return body;
}

export function query(values: Record<string, string | number | boolean>): string {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => params.set(key, String(value)));
  return params.toString();
}
