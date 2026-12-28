import type {
  ProviderConfig,
  RunCreateRequest,
  RunRecord,
  TokenResponse,
  TraceEvent,
  UserCreatePayload,
  UserProfile,
  UserUpdatePayload,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");
const TOKEN_STORAGE_KEY = "topic3_auth_token";

let unauthorizedHandler: (() => void) | null = null;

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore storage errors
  }
}

export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn;
}

async function request<T>(path: string, init?: RequestInit, opts?: { skipAuth?: boolean }): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (!opts?.skipAuth) {
    const token = getStoredToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (res.status === 401 && !opts?.skipAuth && unauthorizedHandler) {
    unauthorizedHandler();
  }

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
  login: (email: string, password: string) =>
    request<TokenResponse>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
      { skipAuth: true }
    ),
  register: (email: string, full_name: string, password: string) =>
    request<TokenResponse>(
      "/api/v1/auth/register",
      { method: "POST", body: JSON.stringify({ email, full_name, password }) },
      { skipAuth: true }
    ),
  getMe: () => request<UserProfile>("/api/v1/auth/me"),

  listUsers: () => request<UserProfile[]>("/api/v1/users"),
  createUser: (body: UserCreatePayload) =>
    request<UserProfile>("/api/v1/users", { method: "POST", body: JSON.stringify(body) }),
  updateUser: (userId: string, body: UserUpdatePayload) =>
    request<UserProfile>(`/api/v1/users/${userId}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteUser: (userId: string) =>
    request<{ deleted: boolean; user_id: string }>(`/api/v1/users/${userId}`, { method: "DELETE" }),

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
