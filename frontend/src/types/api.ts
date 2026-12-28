export type TaskType = "structured" | "consistency" | "react" | "verifier" | "benchmark";
export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "timed_out" | "limit_reached";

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
