// One fetch wrapper for the whole UI. Admin auth: JWT in sessionStorage (per tab), or localStorage with "Ingat saya".
// Kiosk auth: device token in localStorage (set once per kiosk PC). Errors surface as ApiError with the backend's
// stable `detail` code.

const STAFF_KEY = "djp-vms-staff-token";
const KIOSK_KEY = "djp-vms-kiosk-token";

export type Auth = "staff" | "kiosk" | "none";

export class ApiError extends Error {
  constructor(public status: number, public code: string) {
    super(code);
  }
}

export const tokens = {
  staff: () => sessionStorage.getItem(STAFF_KEY) ?? localStorage.getItem(STAFF_KEY),
  remembered: () => localStorage.getItem(STAFF_KEY) !== null, // signed in with "Ingat saya"
  setStaff: (t: string | null, remember = false) => {
    sessionStorage.removeItem(STAFF_KEY);
    localStorage.removeItem(STAFF_KEY);
    if (t) (remember ? localStorage : sessionStorage).setItem(STAFF_KEY, t);
  },
  kiosk: () => localStorage.getItem(KIOSK_KEY),
  setKiosk: (t: string) => localStorage.setItem(KIOSK_KEY, t),
};

let unauthorized: (() => void) | null = null;
export const onUnauthorized = (fn: (() => void) | null) => (unauthorized = fn);
let serverDown: (() => void) | null = null;
export const onServerDown = (fn: (() => void) | null) => (serverDown = fn);

/** The API can't be reached: no connection, or the proxy answering for a stopped backend. */
export const isDown = (e: unknown) => e instanceof ApiError && e.code === "network";

function down(auth: Auth): never {
  if (auth === "staff") serverDown?.();
  throw new ApiError(0, "network");
}

function headers(auth: Auth, json: boolean): HeadersInit {
  const h: Record<string, string> = json ? { "Content-Type": "application/json" } : {};
  if (auth === "staff" && tokens.staff()) h.Authorization = `Bearer ${tokens.staff()}`;
  if (auth === "kiosk" && tokens.kiosk()) h["X-Kiosk-Token"] = tokens.kiosk()!;
  return h;
}

const url = (path: string) => (path.startsWith("/api/") ? path : `/api/v1${path}`);

async function fail(res: Response, auth: Auth): Promise<never> {
  let code = `http_${res.status}`;
  try {
    const body = await res.json();
    const d = body?.detail;
    code = typeof d === "string" ? d : Array.isArray(d) ? "validation" : (d?.reason ?? code);
  } catch {
    /* not JSON: keep the HTTP status code */
  }
  if (res.status === 502 || res.status === 503 || res.status === 504) down(auth); // proxy up, backend down
  if (res.status === 401 && auth === "staff") unauthorized?.();
  throw new ApiError(res.status, code);
}

export async function raw(method: string, path: string, body?: unknown, auth: Auth = "staff"): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(url(path), {
      method,
      headers: headers(auth, body !== undefined),
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(60_000), // a hung connection must end in an error, never an endless spinner
    });
  } catch {
    down(auth);
  }
  return res.ok ? res : fail(res, auth);
}

export async function request<T>(method: string, path: string, body?: unknown, auth: Auth = "staff"): Promise<T> {
  const res = await raw(method, path, body, auth);
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const qs = (params: Record<string, string | number | boolean | null | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};
export { qs };

/** Authenticated binary (images, PDF, Excel) as an object URL; the caller revokes it. */
export async function blobUrl(path: string): Promise<string> {
  const res = await raw("GET", path);
  return URL.createObjectURL(await res.blob());
}

export async function download(path: string, filename: string): Promise<void> {
  const href = await blobUrl(path);
  const a = Object.assign(document.createElement("a"), { href, download: filename });
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}
