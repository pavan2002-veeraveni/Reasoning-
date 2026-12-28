import { useEffect, useState } from "react";
import { api, getStoredToken, setStoredToken, setUnauthorizedHandler } from "./api/client";
import { LoginPage } from "./components/LoginPage";
import { ResultViewer } from "./components/ResultViewer";
import { StatusBadge } from "./components/StatusBadge";
import { TraceTimeline } from "./components/TraceTimeline";
import { UserManagementPanel } from "./components/UserManagementPanel";
import type { ProviderConfig, RunRecord, TaskType, TraceEvent, UserProfile } from "./types/api";

const TASK_LABELS: Record<TaskType, string> = {
  structured: "1. Structured Reasoning Summary",
  consistency: "2. Self-Consistency (n=5, T=0.8)",
  react: "3. ReAct (Allowlisted Tools)",
  verifier: "4. Verifier (Second-Call Check)",
  benchmark: "5. Benchmark (20 Items x 3 Modes)",
};

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [activeTab, setActiveTab] = useState<"console" | "users">("console");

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
  const [proposedAnswer, setProposedAnswer] = useState("");
  const [proposedStepsText, setProposedStepsText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canWriteConfig = Boolean(user?.permissions.includes("config:write"));
  const canManageUsers = Boolean(user?.permissions.includes("users:manage"));
  const allowedTasks: TaskType[] = user?.allowed_tasks || [];
  const canLaunchAnyTask = allowedTasks.length > 0;
  const canDeleteRunRecord = (run: RunRecord) => {
    if (!user) return false;
    if (user.permissions.includes("runs:delete_any")) return true;
    return user.permissions.includes("runs:delete_own") && run.created_by_user_id === user.id;
  };

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setConfig(null);
    setRuns([]);
    setSelectedRun(null);
    setTraces([]);
    setActiveTab("console");
    setError(null);
  }

  // Register global 401 handler so expired tokens return to login cleanly
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setStoredToken(null);
      setUser(null);
      setConfig(null);
      setRuns([]);
      setSelectedRun(null);
      setTraces([]);
      setActiveTab("console");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Restore session on mount
  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe()
      .then((me) => setUser(me))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  // Ensure selected taskType is allowed for the signed-in role
  useEffect(() => {
    if (user && user.allowed_tasks.length > 0 && !user.allowed_tasks.includes(taskType)) {
      setTaskType(user.allowed_tasks[0]);
    }
    if (user && !user.permissions.includes("users:manage") && activeTab === "users") {
      setActiveTab("console");
    }
  }, [user, taskType, activeTab]);

  async function loadRuns() {
    if (!user) return;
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
    if (!user) return;
    api.getConfig().then(setConfig).catch(() => {});
  }, [user]);

  useEffect(() => {
    if (!user) return;
    loadRuns();
  }, [user, filterTask, filterStatus]);

  // Poll active run if queued/running
  useEffect(() => {
    if (!user || !selectedRun || (selectedRun.status !== "queued" && selectedRun.status !== "running")) return;
    const timer = setInterval(() => {
      loadSelected(selectedRun.id);
      loadRuns();
    }, 800);
    return () => clearInterval(timer);
  }, [user, selectedRun]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const parsedSteps = proposedStepsText
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await api.createRun({
        task_type: taskType,
        question: taskType === "benchmark" ? undefined : question,
        samples,
        temperature,
        max_steps: maxSteps,
        benchmark_limit: benchmarkLimit,
        proposed_answer: taskType === "verifier" && proposedAnswer.trim() ? proposedAnswer.trim() : undefined,
        proposed_steps: taskType === "verifier" && parsedSteps.length > 0 ? parsedSteps : undefined,
        run_sync: false,
      });
      setSelectedRun(created);
      setTraces([]);
      if (created.status !== "queued" && created.status !== "running") {
        await loadSelected(created.id);
      }
      await loadRuns();
    } catch (err: any) {
      setError(err.message || "Run submission failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteRun(runId: string) {
    setError(null);
    try {
      await api.deleteRun(runId);
      if (selectedRun?.id === runId) {
        setSelectedRun(null);
        setTraces([]);
      }
      await loadRuns();
    } catch (err: any) {
      setError(err.message || "Failed to delete run");
    }
  }

  async function handleProviderToggle(provider_name: "fake" | "openai") {
    if (!config || !canWriteConfig) return;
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

  if (authChecking) {
    return (
      <div className="auth-shell">
        <p className="muted">Restoring session...</p>
      </div>
    );
  }

  if (!user) {
    return <LoginPage onAuthenticated={(u) => { setUser(u); setError(null); }} />;
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>Topic 3 — Reasoning in Code</h1>
          <p className="muted">
            RBAC assessment console · Signed in as <strong>{user.full_name}</strong> ({user.email})
          </p>
        </div>

        <div className="topbar-controls">
          {config && (
            <div className="provider-bar">
              <label htmlFor="provider-select">Provider</label>
              <select
                id="provider-select"
                value={config.provider_name}
                disabled={!canWriteConfig}
                title={canWriteConfig ? "Switch model provider" : "Admin role required to change provider"}
                onChange={(e) => handleProviderToggle(e.target.value as "fake" | "openai")}
              >
                <option value="fake">Deterministic Fake (Offline)</option>
                <option value="openai" disabled={!config.openai_api_key_configured}>
                  OpenAI ({config.openai_api_key_configured ? config.model_name : "Set OPENAI_API_KEY in backend env"})
                </option>
              </select>
            </div>
          )}

          <div className="user-bar">
            <span className={`role-badge role-${user.role}`}>{user.role}</span>
            <button type="button" className="btn-secondary" onClick={handleLogout}>
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Primary modules">
        <button
          type="button"
          className={`tab-btn ${activeTab === "console" ? "active" : ""}`}
          onClick={() => setActiveTab("console")}
        >
          Assessment Console
        </button>
        {canManageUsers && (
          <button
            type="button"
            className={`tab-btn ${activeTab === "users" ? "active" : ""}`}
            onClick={() => setActiveTab("users")}
          >
            Users & Roles (Admin)
          </button>
        )}
        <span className="muted nav-perms">
          Permissions: {user.permissions.join(", ")}
        </span>
      </nav>

      {error && (
        <div className="alert-error" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      {activeTab === "users" && canManageUsers ? (
        <UserManagementPanel currentUser={user} />
      ) : (
        <main className="grid-layout">
          <section className="card" aria-label="Run Workbench">
            <h2>Launch Assessment Task</h2>
            {!canLaunchAnyTask ? (
              <div className="alert-info">
                <strong>Read-Only Access:</strong> Your <code>{user.role}</code> role can inspect runs, results, and
                sanitized traces, but cannot launch new reasoning tasks or change configuration. Ask an administrator
                for <code>assessor</code> or <code>admin</code> access.
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="form-stack">
                <label>
                  Task Mode
                  <select value={taskType} onChange={(e) => setTaskType(e.target.value as TaskType)}>
                    {allowedTasks.map((k) => (
                      <option key={k} value={k}>{TASK_LABELS[k]}</option>
                    ))}
                  </select>
                </label>

                {!allowedTasks.includes("benchmark") && (
                  <p className="muted small-note">
                    Note: The 20-item <strong>benchmark</strong> module is restricted to the <code>admin</code> role.
                  </p>
                )}

                {taskType !== "benchmark" && (
                  <>
                    <label>
                      Question
                      <textarea
                        rows={3}
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        placeholder="Ask an informational, conceptual, logic, or arithmetic question..."
                        required
                      />
                    </label>
                    <div className="prompt-chips">
                      {[
                        { label: "Explain ReAct", q: "Explain how the ReAct pattern works." },
                        { label: "HTTP 401 vs 403", q: "What is the difference between HTTP 401 and 403?" },
                        { label: "What is RBAC?", q: "Explain role-based access control (RBAC)." },
                        { label: "Math: 17*23+9", q: "What is 17 * 23 + 9?" },
                      ].map((ex) => (
                        <button
                          key={ex.label}
                          type="button"
                          className="chip-btn"
                          onClick={() => setQuestion(ex.q)}
                        >
                          {ex.label}
                        </button>
                      ))}
                    </div>
                  </>
                )}

                {config?.provider_name === "fake" && taskType !== "benchmark" && (
                  <p className="muted small-note">
                    Running offline deterministic mode (answers math, logic, and built-in AI/web/science topics).
                    Set <code>OPENAI_API_KEY</code> and switch Provider to <strong>OpenAI</strong> for open-ended real-world answers.
                  </p>
                )}

                <div className="form-row">
                  {(taskType === "consistency" || taskType === "benchmark") && (
                    <>
                      <label>
                        Samples (1-10)
                        <input
                          type="number"
                          min={1}
                          max={10}
                          value={samples}
                          onChange={(e) => setSamples(Number(e.target.value))}
                        />
                      </label>
                      <label>
                        Temperature
                        <input
                          type="number"
                          step="0.1"
                          min={0}
                          max={1.5}
                          value={temperature}
                          onChange={(e) => setTemperature(Number(e.target.value))}
                        />
                      </label>
                    </>
                  )}
                  {taskType === "react" && (
                    <label>
                      Max Steps (1-8)
                      <input
                        type="number"
                        min={1}
                        max={8}
                        value={maxSteps}
                        onChange={(e) => setMaxSteps(Number(e.target.value))}
                      />
                    </label>
                  )}
                  {taskType === "benchmark" && (
                    <label>
                      Items (1-20)
                      <input
                        type="number"
                        min={1}
                        max={20}
                        value={benchmarkLimit}
                        onChange={(e) => setBenchmarkLimit(Number(e.target.value))}
                      />
                    </label>
                  )}
                </div>

                {taskType === "verifier" && (
                  <details className="details-block">
                    <summary>Optional: Supply custom candidate to verify (e.g. test FAIL verdict)</summary>
                    <div className="form-stack details-inner">
                      <label>
                        Proposed Answer
                        <input
                          type="text"
                          value={proposedAnswer}
                          onChange={(e) => setProposedAnswer(e.target.value)}
                          placeholder="Leave blank to auto-generate, or enter e.g. 999999"
                        />
                      </label>
                      <label>
                        Proposed Steps (one per line)
                        <textarea
                          rows={3}
                          value={proposedStepsText}
                          onChange={(e) => setProposedStepsText(e.target.value)}
                          placeholder="Leave blank to auto-generate candidate steps..."
                        />
                      </label>
                    </div>
                  </details>
                )}

                <button type="submit" className="btn-primary" disabled={submitting}>
                  {submitting ? "Submitting..." : "Run Task"}
                </button>
              </form>
            )}

            <hr className="divider" />

            <div className="runs-header">
              <h3>{user.permissions.includes("runs:read_all") ? "All Runs" : "Your Runs"}</h3>
              <div className="filters">
                <select aria-label="Filter by task" value={filterTask} onChange={(e) => setFilterTask(e.target.value)}>
                  <option value="">All Tasks</option>
                  {Object.keys(TASK_LABELS).map((k) => (
                    <option key={k} value={k}>{k}</option>
                  ))}
                </select>
                <select aria-label="Filter by status" value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
                  <option value="">All Statuses</option>
                  <option value="queued">queued</option>
                  <option value="running">running</option>
                  <option value="succeeded">succeeded</option>
                  <option value="failed">failed</option>
                  <option value="timed_out">timed_out</option>
                  <option value="limit_reached">limit_reached</option>
                </select>
              </div>
            </div>

            {runs.length === 0 ? (
              <p className="muted">No runs recorded yet.</p>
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
                <p className="muted">
                  Select a run from the list or submit a permitted task to inspect results, metrics, and sanitized JSON traces.
                </p>
              </div>
            ) : (
              <div>
                <div className="inspector-header">
                  <div>
                    <h2>{TASK_LABELS[selectedRun.task_type]}</h2>
                    <code className="muted">run_id: {selectedRun.id}</code>
                  </div>
                  <div className="inspector-actions">
                    <StatusBadge status={selectedRun.status} />
                    {canDeleteRunRecord(selectedRun) && (
                      <button
                        type="button"
                        className="btn-danger"
                        onClick={() => handleDeleteRun(selectedRun.id)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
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
      )}
    </div>
  );
}
