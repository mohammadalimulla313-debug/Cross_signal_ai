import { useEffect, useState } from "react";
import { Database, Download, HardDrive, Moon, Save, Shield, Sliders, Sun, UserPlus } from "lucide-react";
import { api, downloadAuthenticatedFile } from "../api";
import type { HealthStatus, ScoringConfig, UserAccount } from "../types";

interface Props {
  theme: "dark" | "light";
  onChangeTheme: (t: "dark" | "light") => void;
  user: UserAccount;
  health: HealthStatus | null;
}

type SettingsTab = "correlation" | "appearance" | "ml" | "security" | "data" | "about";

interface ManagedUser {
  id: number;
  email: string;
  full_name: string;
  role: "administrator" | "investigator" | "viewer";
  is_active: boolean;
  last_login?: string | null;
}

export function SettingsView({ theme, onChangeTheme, user, health }: Props) {
  const [tab, setTab] = useState<SettingsTab>("correlation");
  const [cfg, setCfg] = useState<ScoringConfig | null>(null);
  const [savedMsg, setSavedMsg] = useState("");
  const [error, setError] = useState("");

  // General & Appearance preferences (persisted in localStorage)
  const [density, setDensity] = useState<"comfortable" | "compact">(
    () => (localStorage.getItem("crosssignal_density") === "compact" ? "compact" : "comfortable")
  );
  const [timezonePref, setTimezonePref] = useState(
    () => localStorage.getItem("crosssignal_timezone") || "UTC"
  );
  const [languagePref, setLanguagePref] = useState(
    () => localStorage.getItem("crosssignal_language") || "English (en-US)"
  );
  const [pageSizePref, setPageSizePref] = useState(
    () => localStorage.getItem("crosssignal_page_size") || "25"
  );

  // Admin User Management state
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState<"investigator" | "viewer" | "administrator">("investigator");
  const [newPassword, setNewPassword] = useState("");

  // Data Management / Backups state
  const [backups, setBackups] = useState<Record<string, unknown>[]>([]);

  useEffect(() => {
    void api.getScoringSettings().then(setCfg).catch(() => {});
  }, []);

  useEffect(() => {
    if (tab === "security" && user.role === "administrator") {
      void api.listUsers().then((r) => setUsers(r.items)).catch(() => {});
    }
    if (tab === "data") {
      void api.listBackups().then((r) => setBackups(r.items)).catch(() => {});
    }
  }, [tab, user.role]);

  const handleSave = async () => {
    if (!cfg) return;
    setError("");
    setSavedMsg("");
    try {
      const updated = await api.updateScoringSettings(cfg);
      setCfg(updated);
      setSavedMsg("Correlation weights and priority thresholds saved to SQLite.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save settings (Administrator role required)");
    }
  };

  const applyDensity = (next: "comfortable" | "compact") => {
    setDensity(next);
    document.documentElement.setAttribute("data-density", next);
    localStorage.setItem("crosssignal_density", next);
  };

  const saveGeneralPreferences = () => {
    localStorage.setItem("crosssignal_timezone", timezonePref);
    localStorage.setItem("crosssignal_language", languagePref);
    localStorage.setItem("crosssignal_page_size", pageSizePref);
    setError("");
    setSavedMsg("General preferences and UI density saved.");
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSavedMsg("");
    try {
      await api.createUser({
        email: newEmail,
        full_name: newName,
        role: newRole,
        password: newPassword,
      });
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      const res = await api.listUsers();
      setUsers(res.items);
      setSavedMsg("New RBAC user account created and recorded in audit log.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">System Settings &amp; Administration</h1>
          <div className="page-sub">
            Appearance, general preferences, correlation weights, ML/TI status, RBAC users, and data backups
          </div>
        </div>
      </div>

      {savedMsg && <div className="alert-banner alert-success">{savedMsg}</div>}
      {error && <div className="alert-banner alert-error">{error}</div>}

      <div className="controls-row">
        {(
          [
            ["correlation", "Correlation & Rarity"],
            ["appearance", "Appearance & General"],
            ["ml", "ML & Semantic / TI"],
            ["security", "Security & Users"],
            ["data", "Data Management"],
            ["about", "About"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            className={`btn btn-sm ${tab === id ? "btn-primary" : ""}`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "correlation" && cfg && (
        <div className="grid-2">
          <div className="card">
            <div className="card-title">
              <Sliders size={16} color="var(--accent)" /> Feature Weights (Normalized)
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 12 }}>
              {(
                [
                  ["weight_exact_entity", "Exact Entity Match Weight"],
                  ["weight_rarity", "Entity Rarity Weight"],
                  ["weight_semantic", "Semantic Similarity Weight"],
                  ["weight_temporal", "Temporal Proximity Weight"],
                  ["weight_threat_intel", "Threat Intelligence Weight"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: "0.84rem" }}>{label}</span>
                  <input
                    type="number"
                    step="0.02"
                    min="0"
                    max="1"
                    className="input mono"
                    style={{ width: 110 }}
                    value={cfg[key]}
                    onChange={(e) => setCfg({ ...cfg, [key]: Number(e.target.value) })}
                  />
                </label>
              ))}
            </div>
          </div>

          <div className="card">
            <div className="card-title">Priority Thresholds &amp; Temporal Window</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 12 }}>
              {(
                [
                  ["high_priority_threshold", "High-Priority Threshold (0–1)"],
                  ["medium_priority_threshold", "Medium-Priority Threshold (0–1)"],
                  ["low_priority_threshold", "Low-Priority Threshold (0–1)"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: "0.84rem" }}>{label}</span>
                  <input
                    type="number"
                    step="0.02"
                    min="0.01"
                    max="1"
                    className="input mono"
                    style={{ width: 110 }}
                    value={cfg[key]}
                    onChange={(e) => setCfg({ ...cfg, [key]: Number(e.target.value) })}
                  />
                </label>
              ))}
              <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "0.84rem" }}>Temporal Proximity Window (Hours)</span>
                <input
                  type="number"
                  min="1"
                  max="720"
                  className="input mono"
                  style={{ width: 110 }}
                  value={cfg.temporal_window_hours}
                  onChange={(e) => setCfg({ ...cfg, temporal_window_hours: Number(e.target.value) })}
                />
              </label>
            </div>
            <button className="btn btn-primary" style={{ marginTop: 14 }} onClick={() => void handleSave()}>
              <Save size={15} /> Save Scoring Configuration
            </button>
          </div>
        </div>
      )}

      {tab === "appearance" && (
        <div className="grid-2">
          <div className="card">
            <div className="card-title">Appearance &amp; Theme Preference</div>
            <div className="muted" style={{ marginTop: 4 }}>
              Two-theme system (Light &amp; Dark) with immediate live updates and persisted background artwork.
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 14 }}>
              <div>
                <div className="muted" style={{ marginBottom: 6 }}>Active Theme</div>
                <div className="segmented-theme" role="group" aria-label="Appearance theme selector">
                  <button
                    type="button"
                    className={`segmented-theme-btn ${theme === "light" ? "active" : ""}`}
                    aria-pressed={theme === "light"}
                    onClick={() => onChangeTheme("light")}
                  >
                    <Sun size={14} /> Light Mode
                  </button>
                  <button
                    type="button"
                    className={`segmented-theme-btn ${theme === "dark" ? "active" : ""}`}
                    aria-pressed={theme === "dark"}
                    onClick={() => onChangeTheme("dark")}
                  >
                    <Moon size={14} /> Dark Mode
                  </button>
                </div>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>Interface Density</div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className={`btn btn-sm ${density === "comfortable" ? "btn-primary" : ""}`}
                    onClick={() => applyDensity("comfortable")}
                  >
                    Comfortable
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${density === "compact" ? "btn-primary" : ""}`}
                    onClick={() => applyDensity("compact")}
                  >
                    Compact
                  </button>
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-title">General Workspace Preferences</div>
            <div style={{ display: "grid", gap: 10, marginTop: 12 }}>
              <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "0.84rem" }}>Display Language</span>
                <select className="select" value={languagePref} onChange={(e) => setLanguagePref(e.target.value)}>
                  <option value="English (en-US)">English (en-US)</option>
                  <option value="English (en-GB)">English (en-GB)</option>
                </select>
              </label>
              <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "0.84rem" }}>Forensic Timeline Timezone</span>
                <select className="select" value={timezonePref} onChange={(e) => setTimezonePref(e.target.value)}>
                  <option value="UTC">UTC</option>
                  <option value="Local Browser Time">Local Browser Time</option>
                  <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                </select>
              </label>
              <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "0.84rem" }}>Default Table Page Size</span>
                <select className="select" value={pageSizePref} onChange={(e) => setPageSizePref(e.target.value)}>
                  <option value="15">15 rows</option>
                  <option value="25">25 rows</option>
                  <option value="50">50 rows</option>
                </select>
              </label>
            </div>
            <button className="btn btn-primary btn-sm" style={{ marginTop: 14 }} onClick={saveGeneralPreferences}>
              <Save size={14} /> Save Workspace Preferences
            </button>
          </div>
        </div>
      )}

      {tab === "ml" && (
        <div className="card">
          <div className="card-title">ML Classifier, Semantic Engine &amp; Threat Intelligence</div>
          <div style={{ display: "grid", gap: 8, marginTop: 10, fontSize: "0.84rem" }}>
            <div>ML Model: <span className="mono">{health?.ml_model_version || "Unavailable"}</span></div>
            <div>Semantic Model: <span className="mono">{health?.subsystems?.semantic_model?.detail || "TF-IDF Cosine Fallback"}</span></div>
            <div>URLhaus API: <span className="mono">{health?.urlhaus_configured ? "Configured via environment" : "Not configured (URLHAUS_API_KEY unset)"}</span></div>
          </div>
        </div>
      )}

      {tab === "security" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <div className="card-title">
              <Shield size={16} color="var(--accent)" /> Session &amp; Role-Based Access Control
            </div>
            <div style={{ display: "grid", gap: 8, marginTop: 10, fontSize: "0.84rem" }}>
              <div>Signed-In Account: <strong>{user.full_name}</strong> ({user.email})</div>
              <div>Active Role: <span className="badge badge-blue">{user.role}</span></div>
              <div className="muted">
                Role permissions are enforced on the FastAPI backend: Viewers are read-only; Investigators can upload, analyze, correlate, decide, and manage cases; Administrators manage users, classifier training, scoring settings, datasets, and DB backups.
              </div>
            </div>
          </div>

          {user.role === "administrator" && (
            <div className="grid-2">
              <div className="card">
                <div className="card-title">Registered Accounts ({users.length})</div>
                <div className="table-wrap" style={{ marginTop: 10 }}>
                  <table>
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Email</th>
                        <th>Role</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {users.map((u) => (
                        <tr key={u.id}>
                          <td>{u.full_name}</td>
                          <td className="mono">{u.email}</td>
                          <td><span className="badge badge-blue">{u.role}</span></td>
                          <td><span className={`badge ${u.is_active ? "badge-green" : "badge-red"}`}>{u.is_active ? "active" : "disabled"}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="card">
                <div className="card-title">
                  <UserPlus size={16} color="var(--accent)" /> Create User Account
                </div>
                <form onSubmit={(e) => void handleCreateUser(e)} style={{ display: "grid", gap: 10, marginTop: 12 }}>
                  <input className="input" placeholder="Full Name" value={newName} onChange={(e) => setNewName(e.target.value)} required />
                  <input className="input" type="email" placeholder="Email Address" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} required />
                  <select className="select" value={newRole} onChange={(e) => setNewRole(e.target.value as "investigator" | "viewer" | "administrator")}>
                    <option value="investigator">Investigator</option>
                    <option value="viewer">Viewer (Read-Only)</option>
                    <option value="administrator">Administrator</option>
                  </select>
                  <input className="input" type="password" placeholder="Temporary Password (min 6 chars)" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={6} required />
                  <button className="btn btn-primary btn-sm" type="submit">
                    <UserPlus size={14} /> Provision User
                  </button>
                </form>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "data" && (
        <div className="grid-2">
          <div className="card">
            <div className="card-title">
              <Database size={16} color="var(--accent)" /> Database Backups
            </div>
            <div className="muted" style={{ marginTop: 4 }}>
              Create timestamped SQLite snapshots in <span className="mono">backend/backups/</span> (Administrator role required).
            </div>
            <button
              className="btn btn-primary btn-sm"
              style={{ marginTop: 12 }}
              onClick={async () => {
                setError("");
                setSavedMsg("");
                try {
                  const res = await api.createBackup();
                  setSavedMsg(`Backup created: ${String(res.filename)}`);
                  const b = await api.listBackups();
                  setBackups(b.items);
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Backup failed");
                }
              }}
            >
              <HardDrive size={14} /> Create SQLite Backup Now
            </button>
            <div className="table-wrap" style={{ marginTop: 12 }}>
              <table>
                <thead>
                  <tr>
                    <th>Filename</th>
                    <th>Size</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {backups.map((b) => (
                    <tr key={String(b.filename)}>
                      <td className="mono">{String(b.filename)}</td>
                      <td className="mono">{String(b.size_bytes)} B</td>
                      <td className="mono">{new Date(String(b.modified_at)).toLocaleString()}</td>
                    </tr>
                  ))}
                  {backups.length === 0 && (
                    <tr>
                      <td colSpan={3} className="muted">No backups found yet.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div className="card-title">
              <Download size={16} color="var(--success)" /> Quick Data &amp; Forensics Exports
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 12 }}>
              {[
                ["/exports/reports/csv", "crosssignal_reports.csv", "Export All Reports (CSV)"],
                ["/exports/entities/csv", "crosssignal_entities.csv", "Export Normalized Entities (CSV)"],
                ["/exports/relationships/csv", "crosssignal_relationships.csv", "Export Relationships (CSV)"],
                ["/exports/cases/csv", "crosssignal_cases.csv", "Export Cases (CSV)"],
              ].map(([path, fname, label]) => (
                <button
                  key={path}
                  className="btn btn-sm"
                  onClick={() => void downloadAuthenticatedFile(path, fname)}
                >
                  <Download size={14} /> {label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "about" && (
        <div className="card">
          <div className="card-title">CrossSignal AI v{health?.version || "2.1.0"}</div>
          <div className="muted" style={{ marginTop: 8, lineHeight: 1.6 }}>
            CrossSignal AI — An Explainable Cross-Channel Scam Intelligence and Digital Forensics System.
            Stack: FastAPI, SQLAlchemy, SQLite, NetworkX, Scikit-learn, ReportLab, React 19, TypeScript, Recharts, Cytoscape.js.
          </div>
        </div>
      )}
    </div>
  );
}
