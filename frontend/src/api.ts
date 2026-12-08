// All calls go to /api on the same address as the page, so users never see a second website.
// The sign-in cookie is HttpOnly: scripts cannot read it, and no TA'AL token ever reaches the browser.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function messageFrom(body: any, fallback: string): string {
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg);
  return fallback;
}

/** True in the GitHub Pages build: no hub server; the page talks to TA'AL directly (see static/taal.ts). */
export const STATIC_MODE = Boolean(import.meta.env.VITE_TAAL_API);

/** The license, billing, seat, alert and audit screens. Off unless the server version is built with VITE_LICENSE_SCREENS=on (they need the hub database, so never in the browser-only build). */
export const LICENSE_SCREENS = !STATIC_MODE && import.meta.env.VITE_LICENSE_SCREENS === "on";

export async function api<T = any>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  if (STATIC_MODE) {
    const { staticApi, StaticApiError } = await import("./static/taal");
    try {
      return (await staticApi(options.method ?? (options.body !== undefined ? "POST" : "GET"), path, options.body)) as T;
    } catch (e) {
      if (e instanceof StaticApiError) throw new ApiError(e.status, e.message);
      throw e;
    }
  }
  let resp: Response;
  try {
    resp = await fetch(path, {
      method: options.method ?? (options.body !== undefined ? "POST" : "GET"),
      headers: options.body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  const text = await resp.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!resp.ok) throw new ApiError(resp.status, messageFrom(data, `Something went wrong (${resp.status}).`));
  return data as T;
}

export const get = <T = any>(path: string) => api<T>(path);
export const post = <T = any>(path: string, body: unknown = {}) => api<T>(path, { method: "POST", body });
export const put = <T = any>(path: string, body: unknown) => api<T>(path, { method: "PUT", body });
export const patch = <T = any>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body });
export const del = <T = any>(path: string) => api<T>(path, { method: "DELETE" });

/** Sends one file as multipart form data (the browser sets the content type and boundary). Needs the backend; the browser-only build does not use it. */
export async function upload<T = any>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  let resp: Response;
  try {
    resp = await fetch(path, { method: "POST", body: form, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  const text = await resp.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!resp.ok) throw new ApiError(resp.status, messageFrom(data, `Something went wrong (${resp.status}).`));
  return data as T;
}
