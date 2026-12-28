import { useEffect, useState } from "react";
import { api } from "./api/client";
import { ResultViewer } from "./components/ResultViewer";
import { StatusBadge } from "./components/StatusBadge";
import { TraceTimeline } from "./components/TraceTimeline";
import type { ProviderConfig, RunRecord, TaskType, TraceEvent } from "./types/api";

const TASK_LABELS: Record<TaskType, string> = {
  structured: "1. Structured Reasoning Summary",
  consistency: "2. Self-Consistency (n=5, T=0.8)",
  react: "3. ReAct (Allowlisted Tools)",
  verifier: "4. Verifier (Second-Call Check)",
  benchmark: "5. Benchmark (20 Items x 3 Modes)",
};

export function App() {
  const [config, setConfig] = useState<ProviderConfig | null>(null);
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [selectedRun, setSelectedRun] = useState<RunRecord | null>(null);
  const [traces, setTraces] = useState<TraceEvent[]>([]);
  const [filterTask, setFilterTask] = useState<string>("");
  const [filterStatus, setFilterStatus] = useState<string>("");

  // Form state
  const [taskType, setTaskType] = useState<TaskType>("structured");
  const [question, setQuestion] = useState("What is 17 * 23 + 9?");
  const [samples, setSamples] = useState(5);
  const [temperature, setTemperature] = useState(0.8);
  const [maxSteps, setMaxSteps] = useState(6);
  const [benchmarkLimit, setBenchmarkLimit] = useState(20);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadRuns() {
    try {
      const list = await api.listRuns({
        task_type: filterTask || undefined,
        status: filterStatus || undefined,
      });
      setRuns(list);
    } catch (e: any) {
      setError(e.message || "Failed to load runs");
    }
  }

  async function loadSelected(runId: string) {
    try {
      const [r, tr] = await Promise.all([api.getRun(runId), api.getTraces(runId)]);
      setSelectedRun(r);
      setTraces(tr);
    } catch (e: any) {
      setError(e.message || "Failed to load run details");
    }
  }

  useEffect(() => {
    api.getConfig().then(setConfig).catch(() => {});
  }, []);

  useEffect(() => {
    loadRuns();
  }, [filterTask, filterStatus]);

  // Poll active run if queued/running
  useEffect(() => {
    if (!selectedRun || (selectedRun.status !== "queued" && selectedRun.status !== "running")) return;
    const timer = setInterval(() => {
      loadSelected(selectedRun.id);
      loadRuns();
    }, 800);
    return () => clearInterval(timer);
  }, [selectedRun]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await api.createRun({
        task_type: taskType,
        question: taskType === "benchmark" ? undefined : question,
        samples,
        temperature,
        max_steps: maxSteps,
        benchmark_limit: benchmarkLimit,
        run_sync: false,
      });
      setSelectedRun(created);
      setTraces([]);
      await loadRuns();
    } catch (err: any) {
      setError(err.message || "Run submission failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleProviderToggle(provider_name: "fake" | "openai") {
    if (!config) return;
    try {
      const updated = await api.updateConfig({
        provider_name,
        model_name: config.model_name,
        default_timeout_seconds: config.default_timeout_seconds,
        default_max_retries: config.default_max_retries,
      });
      setConfig(updated);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Topic 3 — Reasoning in Code</h1>
          <p className="muted">Local-first assessment console · Structured, Self-Consistency, ReAct, Verifier & Benchmark</p>
        </div>
        {config && (
          <div className="provider-bar">
            <label htmlFor="provider-select">Provider:</label>
            <select
              id="provider-select"
              value={config.provider_name}
              onChange={(e) => handleProviderToggle(e.target.value as "fake" | "openai")}
            >
              <option value="fake">Deterministic Fake (Offline)</option>
              <option value="openai" disabled={!config.openai_api_key_configured}>
                OpenAI ({config.openai_api_key_configured ? config.model_name : "Set OPENAI_API_KEY in backend env"})
              </option>
            </select>
          </div>
        )}
      </header>

      {error && (
        <div className="alert-error" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      <main className="grid-layout">
        <section className="card" aria-label="Run Workbench">
          <h2>Launch Assessment Task</h2>
          <form onSubmit={handleSubmit} className="form-stack">
            <label>
              Task Mode
              <select value={taskType} onChange={(e) => setTaskType(e.target.value as TaskType)}>
                {Object.entries(TASK_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>{label}</option>
                ))}
              </select>
            </label>

            {taskType !== "benchmark" && (
              <label>
                Question
                <textarea
                  rows={3}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Enter an arithmetic or logic question..."
                  required
                />
              </label>
            )}

            <div className="form-row">
              {(taskType === "consistency" || taskType === "benchmark") && (
                <>
                  <label>
                    Samples (1-10)
                    <input type="number" min={1} max={10} value={samples} onChange={(e) => setSamples(Number(e.target.value))} />
                  </label>
                  <label>
                    Temperature
                    <input type="number" step="0.1" min={0} max={1.5} value={temperature} onChange={(e) => setTemperature(Number(e.target.value))} />
                  </label>
                </>
              )}
              {taskType === "react" && (
                <label>
                  Max Steps (1-8)
                  <input type="number" min={1} max={8} value={maxSteps} onChange={(e) => setMaxSteps(Number(e.target.value))} />
                </label>
              )}
              {taskType === "benchmark" && (
                <label>
                  Items (1-20)
                  <input type="number" min={1} max={20} value={benchmarkLimit} onChange={(e) => setBenchmarkLimit(Number(e.target.value))} />
                </label>
              )}
            </div>

            <button type="submit" className="btn-primary" disabled={submitting}>
              {submitting ? "Submitting..." : "Run Task"}
            </button>
          </form>

          <hr className="divider" />

          <div className="runs-header">
            <h3>Recent Runs</h3>
            <div className="filters">
              <select aria-label="Filter by task" value={filterTask} onChange={(e) => setFilterTask(e.target.value)}>
                <option value="">All Tasks</option>
                {Object.keys(TASK_LABELS).map((k) => (
                  <option key={k} value={k}>{k}</option>
                ))}
              </select>
              <select aria-label="Filter by status" value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
                <option value="">All Statuses</option>
                <option value="succeeded">succeeded</option>
                <option value="failed">failed</option>
                <option value="timed_out">timed_out</option>
                <option value="limit_reached">limit_reached</option>
              </select>
            </div>
          </div>

          {runs.length === 0 ? (
            <p className="muted">No runs recorded yet. Submit a task above to begin.</p>
          ) : (
            <ul className="run-list">
              {runs.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    className={`run-item ${selectedRun?.id === r.id ? "active" : ""}`}
                    onClick={() => loadSelected(r.id)}
                  >
                    <span className="run-task">{r.task_type}</span>
                    <StatusBadge status={r.status} />
                    <span className="muted">{r.duration_ms ? `${r.duration_ms} ms` : "..."}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card" aria-label="Run Inspector">
          {!selectedRun ? (
            <div className="empty-state">
              <h2>Run Inspector</h2>
              <p className="muted">Select a run from the list or submit a new task to inspect results, metrics, and sanitized JSON traces.</p>
            </div>
          ) : (
            <div>
              <div className="inspector-header">
                <div>
                  <h2>{TASK_LABELS[selectedRun.task_type]}</h2>
                  <code className="muted">run_id: {selectedRun.id}</code>
                </div>
                <StatusBadge status={selectedRun.status} />
              </div>

              {selectedRun.error_message && (
                <div className="alert-error">
                  <strong>{selectedRun.error_code}:</strong> {selectedRun.error_message}
                </div>
              )}

              <ResultViewer run={selectedRun} />

              <h3 className="section-title">Sanitized Structured Trace ({traces.length} events)</h3>
              <TraceTimeline traces={traces} />
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
