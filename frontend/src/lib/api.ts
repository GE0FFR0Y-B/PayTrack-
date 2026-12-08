// Client HTTP : cookies de session, en-tête CSRF (double-submit), organisation courante et langue.
let currentLang: "fr" | "en" = "fr";
let currentOrg: string | null = typeof localStorage !== "undefined" ? localStorage.getItem("pt_org") : null;

export const setApiLang = (l: "fr" | "en") => { currentLang = l; };
export const setApiOrg = (id: string | null) => {
  currentOrg = id;
  if (typeof localStorage !== "undefined") { if (id) localStorage.setItem("pt_org", id); else localStorage.removeItem("pt_org"); }
};
export const getApiOrg = () => currentOrg;

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: any, public correlationId?: string) {
    super(message);
  }
}

function csrfToken(): string | null {
  const m = typeof document !== "undefined" ? document.cookie.match(/(?:^|; )pt_csrf=([^;]+)/) : null;
  return m ? decodeURIComponent(m[1]) : null;
}

export type Params = Record<string, string | number | boolean | null | undefined>;

export function qs(params?: Params): string {
  if (!params) return "";
  const u = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") u.set(k, String(v)); });
  const s = u.toString();
  return s ? `?${s}` : "";
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; params?: Params; form?: FormData; headers?: Record<string, string>; raw?: boolean } = {}): Promise<T> {
  const method = opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = { "Accept-Language": currentLang, ...(opts.headers ?? {}) };
  if (currentOrg) headers["X-Organization-Id"] = currentOrg;
  const csrf = csrfToken();
  if (csrf && method !== "GET") headers["X-CSRF-Token"] = csrf;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  const res = await fetch(`/api/v1${path}${qs(opts.params)}`, { method, headers, body, credentials: "same-origin" });
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  let data: any = null;
  try { data = await res.json(); } catch { /* corps vide */ }
  if (!res.ok) {
    const e = data?.error ?? {};
    const err = new ApiError(res.status, e.code ?? "ERROR", e.message ?? res.statusText, e.details, e.correlation_id);
    if (res.status === 401 && typeof window !== "undefined") window.dispatchEvent(new CustomEvent("pt-unauthorized"));
    throw err;
  }
  return data as T;
}
