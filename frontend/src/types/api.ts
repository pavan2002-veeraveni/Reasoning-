export type TaskType = "structured" | "consistency" | "react" | "verifier" | "benchmark";
export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "timed_out" | "limit_reached";
export type UserRole = "admin" | "assessor" | "viewer";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  permissions: string[];
  allowed_tasks: TaskType[];
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserProfile;
}

export interface UserCreatePayload {
  email: string;
  full_name: string;
  password: string;
  role: UserRole;
}

export interface UserUpdatePayload {
  full_name?: string;
  role?: UserRole;
  is_active?: boolean;
  password?: string;
}

export interface RunCreateRequest {
  task_type: TaskType;
  question?: string;
  samples?: number;
  temperature?: number;
  max_steps?: number;
  timeout_seconds?: number;
  max_retries?: number;
  max_output_tokens?: number;
  proposed_steps?: string[];
  proposed_answer?: string;
  benchmark_limit?: number;
  run_sync?: boolean;
}

export interface RunRecord {
  id: string;
  task_type: TaskType;
  status: RunStatus;
  created_by_user_id: string | null;
  input_metadata: Record<string, unknown>;
  settings: Record<string, unknown>;
  result_json: Record<string, any> | null;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface TraceEvent {
  id: string;
  run_id: string;
  sequence: number;
  event_type: string;
  timestamp: string;
  call_id: string | null;
  duration_ms: number | null;
  attempt: number | null;
  token_usage: Record<string, number> | null;
  payload: Record<string, unknown>;
}

export interface ProviderConfig {
  provider_name: "fake" | "openai";
  model_name: string;
  default_timeout_seconds: number;
  default_max_retries: number;
  openai_api_key_configured: boolean;
  updated_at: string;
}
