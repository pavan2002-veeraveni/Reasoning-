import type { ProviderConfig, RunCreateRequest, RunRecord, TraceEvent } from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err?.detail?.message) message = err.detail.message;
      else if (typeof err?.detail === "string") message = err.detail;
      else if (Array.isArray(err?.detail) && err.detail[0]?.msg) message = err.detail[0].msg;
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getConfig: () => request<ProviderConfig>("/api/v1/config"),
  updateConfig: (body: {
    provider_name: "fake" | "openai";
    model_name: string;
    default_timeout_seconds: number;
    default_max_retries: number;
  }) => request<ProviderConfig>("/api/v1/config", { method: "PUT", body: JSON.stringify(body) }),
  listRuns: (params?: { task_type?: string; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.task_type) qs.set("task_type", params.task_type);
    if (params?.status) qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<RunRecord[]>(`/api/v1/runs${suffix}`);
  },
  createRun: (body: RunCreateRequest) =>
    request<RunRecord>("/api/v1/runs", { method: "POST", body: JSON.stringify(body) }),
  getRun: (runId: string) => request<RunRecord>(`/api/v1/runs/${runId}`),
  getTraces: (runId: string) => request<TraceEvent[]>(`/api/v1/runs/${runId}/traces`),
  deleteRun: (runId: string) => request<{ deleted: boolean }>(`/api/v1/runs/${runId}`, { method: "DELETE" }),
};
