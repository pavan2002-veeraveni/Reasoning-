import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { UserProfile, UserRole } from "../types/api";

interface UserManagementPanelProps {
  currentUser: UserProfile;
}

const ROLE_OPTIONS: UserRole[] = ["admin", "assessor", "viewer"];

export function UserManagementPanel({ currentUser }: UserManagementPanelProps) {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("assessor");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadUsers() {
    setLoading(true);
    setError(null);
    try {
      setUsers(await api.listUsers());
    } catch (err: any) {
      setError(err.message || "Failed to load users");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setSubmitting(true);
    try {
      await api.createUser({ email, full_name: fullName, password, role });
      setEmail("");
      setFullName("");
      setPassword("");
      setRole("assessor");
      setNotice("User account created.");
      await loadUsers();
    } catch (err: any) {
      setError(err.message || "Failed to create user");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRoleChange(user: UserProfile, newRole: UserRole) {
    setError(null);
    setNotice(null);
    try {
      await api.updateUser(user.id, { role: newRole });
      setNotice(`Updated ${user.email} to role '${newRole}'.`);
      await loadUsers();
    } catch (err: any) {
      setError(err.message || "Failed to update role");
    }
  }

  async function handleToggleActive(user: UserProfile) {
    setError(null);
    setNotice(null);
    try {
      await api.updateUser(user.id, { is_active: !user.is_active });
      setNotice(`${user.is_active ? "Deactivated" : "Activated"} ${user.email}.`);
      await loadUsers();
    } catch (err: any) {
      setError(err.message || "Failed to update user status");
    }
  }

  async function handleDelete(user: UserProfile) {
    setError(null);
    setNotice(null);
    try {
      await api.deleteUser(user.id);
      setNotice(`Deleted ${user.email}.`);
      await loadUsers();
    } catch (err: any) {
      setError(err.message || "Failed to delete user");
    }
  }

  return (
    <div className="grid-layout">
      <section className="card">
        <h2>Create User Account</h2>
        <p className="muted">Admin-only provisioning for role-based console access.</p>

        {error && (
          <div className="alert-error" role="alert">
            <strong>Error:</strong> {error}
          </div>
        )}
        {notice && <div className="alert-info">{notice}</div>}

        <form onSubmit={handleCreate} className="form-stack">
          <label>
            Full Name
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Alex Rivera"
              minLength={2}
              required
            />
          </label>
          <label>
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="alex@example.com"
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              minLength={8}
              required
            />
          </label>
          <label>
            Role
            <select value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
              {ROLE_OPTIONS.map((r) => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? "Creating..." : "Create User"}
          </button>
        </form>
      </section>

      <section className="card">
        <h2>Users & Role Assignments</h2>
        <p className="muted">
          <strong>admin</strong>: full access · <strong>assessor</strong>: reasoning tasks & own runs · <strong>viewer</strong>: read-only
        </p>

        {loading ? (
          <p className="muted">Loading users...</p>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isSelf = u.id === currentUser.id;
                  return (
                    <tr key={u.id}>
                      <td>
                        {u.full_name} {isSelf && <span className="muted">(you)</span>}
                      </td>
                      <td>{u.email}</td>
                      <td>
                        <select
                          aria-label={`Role for ${u.email}`}
                          value={u.role}
                          disabled={isSelf}
                          onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                        >
                          {ROLE_OPTIONS.map((r) => (
                            <option key={r} value={r}>{r}</option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <span className={`badge ${u.is_active ? "badge-succeeded" : "badge-failed"}`}>
                          {u.is_active ? "active" : "disabled"}
                        </span>
                      </td>
                      <td className="action-cell">
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={isSelf}
                          onClick={() => handleToggleActive(u)}
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                        <button
                          type="button"
                          className="btn-danger"
                          disabled={isSelf}
                          onClick={() => handleDelete(u)}
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
