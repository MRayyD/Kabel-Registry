import type {
  Bundle,
  Capture,
  Claim,
  ClaimState,
  ClaimStatus,
  CutList,
  Detection,
  Dispute,
  DisputeStatus,
  Evidence,
  Hazard,
  HazardStatus,
  Klass,
  Operator,
  Pole,
  PoleBrief,
  PortalBundle,
  Segment,
  Summary,
  User,
  Verification,
} from "./types";

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";
const TOKEN_KEY = "kr_token";

// shortcut: token disimpan di localStorage supaya petugas tidak perlu login ulang tiap tab.
// Untuk produksi, pertimbangkan cookie httpOnly.
export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function detailMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((e: { loc?: unknown[]; msg?: string }) => {
          const field = Array.isArray(e.loc) ? e.loc.filter((x) => x !== "body").join(".") : "";
          return field ? `${field}: ${e.msg}` : e.msg;
        })
        .join("; ");
    }
  }
  return `Permintaan gagal (${status}).`;
}

type Query = Record<string, string | number | boolean | null | undefined>;

async function request<T>(
  method: string,
  path: string,
  opts: { json?: unknown; form?: FormData | URLSearchParams; query?: Query; raw?: boolean } = {},
): Promise<T> {
  const url = new URL(BASE + path, window.location.origin);
  for (const [k, v] of Object.entries(opts.query ?? {})) {
    if (v !== null && v !== undefined && v !== "") url.searchParams.set(k, String(v));
  }
  const headers: Record<string, string> = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  } else if (opts.form) {
    body = opts.form;
  }
  let res: Response;
  try {
    res = await fetch(url, { method, headers, body });
  } catch {
    throw new ApiError(0, "Tidak dapat terhubung ke server. Pastikan backend berjalan.");
  }
  if (res.status === 401 && token) {
    window.dispatchEvent(new Event("kr:unauthorized"));
  }
  if (!res.ok) {
    let parsed: unknown = null;
    try {
      parsed = await res.json();
    } catch {
      /* bukan JSON */
    }
    throw new ApiError(res.status, detailMessage(parsed, res.status));
  }
  if (opts.raw) return (await res.blob()) as T;
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const get = <T>(path: string, query?: Query) => request<T>("GET", path, { query });
const post = <T>(path: string, json?: unknown) => request<T>("POST", path, { json: json ?? {} });

export const api = {
  // auth
  login: (email: string, password: string) =>
    request<{ access_token: string }>("POST", "/auth/login", {
      form: new URLSearchParams({ username: email, password }),
    }),
  me: () => get<User>("/auth/me"),
  users: () => get<User[]>("/users"),
  createUser: (b: { email: string; name: string; password: string; role: string; operator_id: number | null }) =>
    post<User>("/users", b),

  // master
  operators: () => get<Operator[]>("/operators"),
  createOperator: (b: { name: string; kind: string; aliases: string[]; contact: string | null }) =>
    post<Operator>("/operators", b),
  updateOperator: (id: number, b: { aliases?: string[]; contact?: string | null }) =>
    request<Operator>("PATCH", `/operators/${id}`, { json: b }),
  segments: () => get<Segment[]>("/segments"),
  createSegment: (b: { name: string; claim_window_start: string | null; claim_window_end: string | null }) =>
    post<Segment>("/segments", b),
  setClaimWindow: (id: number, b: { claim_window_start: string | null; claim_window_end: string | null }) =>
    request<Segment>("PUT", `/segments/${id}/claim-window`, { json: b }),

  // tiang & bundel
  poles: (q: { segment_id?: number | null; klass?: Klass | ""; limit?: number } = {}) =>
    get<PoleBrief[]>("/poles", { limit: 1000, ...q }),
  queue: () => get<PoleBrief[]>("/poles/queue", { limit: 500 }),
  pole: (id: number) => get<Pole>(`/poles/${id}`),
  createPole: (b: {
    pole_code: string;
    latitude: number;
    longitude: number;
    segment_id: number | null;
    pole_type: string;
    street_name: string | null;
    notes: string | null;
  }) => post<Pole>("/poles", b),
  bundle: (id: number) => get<Bundle>(`/bundles/${id}`),
  createBundle: (poleId: number, b: Record<string, unknown>) => post<Bundle>(`/poles/${poleId}/bundles`, b),
  updateBundle: (id: number, b: Record<string, unknown>) => request<Bundle>("PATCH", `/bundles/${id}`, { json: b }),
  evidence: (bundleId: number) => get<Evidence[]>(`/bundles/${bundleId}/evidence`),
  addEvidence: (bundleId: number, b: { type: string; assertion: string; detail: string | null; capture_id: number | null }) =>
    post<Evidence>(`/bundles/${bundleId}/evidence`, b),
  verify: (poleId: number, notes: string | null) => post<Verification>(`/poles/${poleId}/verify`, { notes }),
  verifications: (poleId: number) => get<Verification[]>(`/poles/${poleId}/verifications`),

  // foto & deteksi
  captures: (poleId: number) => get<Capture[]>(`/poles/${poleId}/captures`),
  uploadCapture: (poleId: number, form: FormData) => request<Capture>("POST", `/poles/${poleId}/captures`, { form }),
  photo: (captureId: number) => request<Blob>("GET", `/captures/${captureId}/photo`, { raw: true }),
  detections: (captureId: number) => get<Detection[]>(`/captures/${captureId}/detections`),

  // alur kerja
  claims: (status?: ClaimStatus | "") => get<Claim[]>("/claims", { status }),
  submitClaim: (bundleId: number, b: { declared_state: ClaimState; proof: string; migration_date: string | null; operator_id?: number | null }) =>
    post<Claim>(`/bundles/${bundleId}/claims`, b),
  reviewClaim: (id: number, accept: boolean, note: string | null) => post<Claim>(`/claims/${id}/review`, { accept, note }),
  disputes: (status?: DisputeStatus | "") => get<Dispute[]>("/disputes", { status }),
  openDispute: (bundleId: number, reason: string, operator_id?: number | null) =>
    post<Dispute>(`/bundles/${bundleId}/disputes`, { reason, operator_id }),
  resolveDispute: (id: number, note: string) => post<Dispute>(`/disputes/${id}/resolve`, { note }),
  hazards: (status: HazardStatus) => get<Hazard[]>("/hazards", { status, limit: 1000 }),
  reportHazard: (b: Record<string, unknown>) => post<Hazard>("/hazards", b),
  resolveHazard: (id: number) => post<Hazard>(`/hazards/${id}/resolve`),

  // laporan
  summary: () => get<Summary>("/dashboard/summary"),
  cutList: () => get<CutList>("/reports/cut-list"),
  geojson: () => get<unknown>("/map/poles.geojson"),
  portal: () => get<PortalBundle[]>("/portal/bundles", { limit: 1000 }),
};

/** Jalankan banyak permintaan dengan batas paralel, supaya server pilot tidak dibanjiri. */
export async function mapLimit<T, R>(items: T[], limit: number, fn: (item: T) => Promise<R>): Promise<R[]> {
  const out: R[] = new Array(items.length);
  let next = 0;
  async function worker() {
    while (next < items.length) {
      const i = next++;
      out[i] = await fn(items[i]);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return out;
}
