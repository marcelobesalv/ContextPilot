/** Typed API client for the ContextPilot backend. */

const BASE = "/api";

// ---------------------------------------------------------------------------
// Types (mirror Pydantic schemas from the backend)
// ---------------------------------------------------------------------------

export interface Scan {
  id: number;
  repository_path: string;
  task: string;
  scorer_model: string | null;
  total_files: number;
  included_full: number;
  included_summary: number;
  dropped: number;
  total_tokens: number;
  output_path: string | null;
  created_at: string;
}

export interface FileScore {
  id: number;
  scan_id: number;
  rel_path: string;
  extension: string | null;
  token_count: number;
  relevance_score: number;
  summary: string | null;
}

export interface ScanDetail extends Scan {
  files: FileScore[];
}

export interface ScanRequest {
  repository_path: string;
  task: string;
  token_budget?: number | null;
  strip_comments?: boolean;
  top_n?: number | null;
  offline?: boolean;
}

export interface SettingsMap {
  settings: Record<string, string | null>;
}

export interface BundleResponse {
  path: string;
  content: string;
}

// ---------------------------------------------------------------------------
// Fetch helpers
// ---------------------------------------------------------------------------

async function request<T>(
  method: string,
  path: string,
  body?: unknown
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    const detail = await res
      .json()
      .then((d) => d.detail ?? res.statusText)
      .catch(() => res.statusText);
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }

  if (res.status === 204) return undefined as unknown as T;
  return res.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Scans
// ---------------------------------------------------------------------------

/** Start a new scan (returns immediately; processing is async). */
export const createScan = (body: ScanRequest): Promise<Scan> =>
  request<Scan>("POST", "/scans/", body);

/** List all scans, newest first. */
export const listScans = (limit = 50, offset = 0): Promise<Scan[]> =>
  request<Scan[]>("GET", `/scans/?limit=${limit}&offset=${offset}`);

/** Get a scan by ID with file scores. */
export const getScan = (id: number): Promise<ScanDetail> =>
  request<ScanDetail>("GET", `/scans/${id}`);

/** Delete a scan and its file scores. */
export const deleteScan = (id: number): Promise<void> =>
  request<void>("DELETE", `/scans/${id}`);

/** Get the raw bundle content for a scan. */
export const getBundle = (id: number): Promise<BundleResponse> =>
  request<BundleResponse>("GET", `/scans/${id}/bundle`);

// ---------------------------------------------------------------------------
// Files
// ---------------------------------------------------------------------------

/** List file scores for a scan, optionally filtered by minimum score. */
export const listFiles = (
  scanId: number,
  minScore = 0,
  limit = 200
): Promise<FileScore[]> =>
  request<FileScore[]>(
    "GET",
    `/files/scan/${scanId}?min_score=${minScore}&limit=${limit}`
  );

/** Override a file's relevance score. */
export const updateFileScore = (
  fileId: number,
  score: number
): Promise<FileScore> =>
  request<FileScore>("PATCH", `/files/${fileId}/score?score=${score}`);

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

/** Get all settings. */
export const getSettings = (): Promise<SettingsMap> =>
  request<SettingsMap>("GET", "/settings/");

/** Update a single setting. */
export const updateSetting = (
  key: string,
  value: string | null
): Promise<unknown> =>
  request("PUT", `/settings/${key}`, { value });
