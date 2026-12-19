import type { components } from "./api-schema";

type Schemas = components["schemas"];
export type UserOut = Schemas["UserOut"];
export type ActOut = Schemas["ActOut"];
export type AnalysisOut = Schemas["AnalysisOut"];
export type IssueOut = Schemas["IssueOut"];
export type IssueDetailOut = Schemas["IssueDetailOut"];
export type EvidenceOut = Schemas["EvidenceOut"];
export type ReviewOut = Schemas["ReviewOut"];
export type HistoryOut = Schemas["HistoryOut"];
export type ProvisionOut = Schemas["ProvisionOut"];
export type StructureOut = Schemas["StructureOut"];
export type SummaryOut = Schemas["SummaryOut"];
export type TopIssuesOut = Schemas["TopIssuesOut"];
export type JobOut = Schemas["JobOut"];
export type BudgetOut = Schemas["BudgetOut"];
export type EstimateOut = Schemas["EstimateOut"];
export type AnalysisType = "PHASE_A" | "BROKEN_REFERENCE" | "DEFINITION_INCONSISTENCY";
export type Page<T> = {
  items: T[];
  page: number;
  page_size: number;
  total: number;
};

export type IssueFilters = {
  issue_type?: string;
  status?: string;
  priority_class?: string;
  act_id?: string;
  page?: number;
};

export function queryString(params: Record<string, string | number | undefined>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
  return entries.length ? "?" + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString() : "";
}

/** DOM id of a provision in the act view, e.g. DU/1994/414:art-5 -> p-DU-1994-414--art-5 */
export function provisionAnchor(logicalId: string): string {
  return "p-" + logicalId.replaceAll("/", "-").replaceAll(":", "--");
}

export function provisionHref(actId: string, logicalId: string): string {
  return `/acts/${actId}#${provisionAnchor(logicalId)}`;
}

export type ApiErrorBody = {
  error: { code: string; message: string; details?: Record<string, unknown> };
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

export async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as Partial<ApiErrorBody>;
    if (body.error?.code) {
      return new ApiError(response.status, body.error.code, body.error.message);
    }
  } catch {
    // Body was not JSON; fall through to a generic error.
  }
  return new ApiError(response.status, "UNKNOWN", `Błąd serwera (${response.status})`);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!response.ok) {
    throw await parseError(response);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  login: (username: string, password: string) =>
    request<UserOut>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  me: () => request<UserOut>("/api/v1/auth/me"),
  summary: () => request<SummaryOut>("/api/v1/dashboard/summary"),
  topIssues: () => request<TopIssuesOut>("/api/v1/dashboard/top-issues"),
  issues: (filters: IssueFilters = {}) =>
    request<Page<IssueOut>>("/api/v1/issues" + queryString({ page_size: 50, ...filters })),
  issue: (id: string) => request<IssueDetailOut>(`/api/v1/issues/${id}`),
  evidence: (id: string) => request<EvidenceOut[]>(`/api/v1/issues/${id}/evidence`),
  reviews: (id: string) => request<ReviewOut[]>(`/api/v1/issues/${id}/reviews`),
  history: (id: string) => request<HistoryOut[]>(`/api/v1/issues/${id}/history`),
  setIssueStatus: (id: string, status: string, reason: string) =>
    request<IssueDetailOut>(`/api/v1/issues/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status, reason }),
    }),
  acts: () => request<Page<ActOut>>("/api/v1/acts?page_size=100"),
  actStructure: (id: string) => request<StructureOut>(`/api/v1/acts/${id}/structure`),
  syncActs: (scope: "starter" | "enabled" = "enabled") =>
    request<{ job_id: string; status: string }>("/api/v1/acts/sync", {
      method: "POST",
      body: JSON.stringify({ scope }),
    }),
  analyses: () => request<Page<AnalysisOut>>("/api/v1/analyses?page_size=50"),
  analysis: (id: string) => request<AnalysisOut>(`/api/v1/analyses/${id}`),
  startAnalysis: (analysisType: AnalysisType = "PHASE_A") =>
    request<{
      analysis_id: string;
      job_id: string;
      status: string;
      estimated_cost_usd: number;
    }>("/api/v1/analyses", {
      method: "POST",
      body: JSON.stringify({ analysis_type: analysisType }),
    }),
  estimate: (analysisType: AnalysisType) =>
    request<EstimateOut>("/api/v1/analyses/estimate" + queryString({ analysis_type: analysisType })),
  budget: () => request<BudgetOut>("/api/v1/budget"),
  jobs: () => request<Page<JobOut>>("/api/v1/jobs?page_size=20"),
};
