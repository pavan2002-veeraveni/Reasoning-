import { useState } from "react";
import { api, setStoredToken } from "../api/client";
import type { UserProfile } from "../types/api";

interface LoginPageProps {
  onAuthenticated: (user: UserProfile) => void;
}

const DEMO_ACCOUNTS = [
  { label: "Admin", email: "admin@example.com", pass: "Admin@1234", desc: "All tasks, benchmark, provider config & users" },
  { label: "Assessor", email: "assessor@example.com", pass: "Assessor@1234", desc: "Reasoning tasks & own runs" },
  { label: "Viewer", email: "viewer@example.com", pass: "Viewer@1234", desc: "Read-only runs & traces" },
];

export function LoginPage({ onAuthenticated }: LoginPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("admin@example.com");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("Admin@1234");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register(email, fullName, password);
      setStoredToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  function fillDemo(acct: (typeof DEMO_ACCOUNTS)[number]) {
    setMode("login");
    setEmail(acct.email);
    setPassword(acct.pass);
    setError(null);
  }

  return (
    <div className="auth-shell">
      <div className="card auth-card">
        <div className="auth-header">
          <h1>Topic 3 — Reasoning in Code</h1>
          <p className="muted">Sign in to access role-based assessment modules</p>
        </div>

        <div className="auth-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => { setMode("login"); setError(null); }}
          >
            Sign In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={`tab-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => { setMode("register"); setEmail(""); setPassword(""); setError(null); }}
          >
            Register
          </button>
        </div>

        {error && (
          <div className="alert-error" role="alert">
            <strong>Error:</strong> {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
          {mode === "register" && (
            <label>
              Full Name
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jane Doe"
                minLength={2}
                required
              />
            </label>
          )}

          <label>
            Email Address
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "At least 8 characters" : "Enter password"}
              minLength={mode === "register" ? 8 : 1}
              required
            />
          </label>

          {mode === "register" && (
            <p className="muted small-note">
              Self-registered accounts start with the read-only <strong>viewer</strong> role. An admin can promote roles.
            </p>
          )}

          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>

        <hr className="divider" />

        <div>
          <p className="muted demo-title">Seeded demo accounts (click to fill):</p>
          <div className="demo-grid">
            {DEMO_ACCOUNTS.map((acct) => (
              <button
                key={acct.email}
                type="button"
                className="demo-btn"
                onClick={() => fillDemo(acct)}
              >
                <span className={`role-badge role-${acct.label.toLowerCase()}`}>{acct.label}</span>
                <span className="demo-email">{acct.email}</span>
                <span className="muted small-note">{acct.desc}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
