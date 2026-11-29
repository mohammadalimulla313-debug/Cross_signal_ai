import { useEffect, useState } from "react";
import { HardDrive, RefreshCw } from "lucide-react";
import { api } from "../api";
import type { HealthStatus } from "../types";

export function SystemHealthView() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [jobs, setJobs] = useState<Record<string, unknown>[]>([]);
  const [backups, setBackups] = useState<Record<string, unknown>[]>([]);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const [h, j, b] = await Promise.all([api.health(), api.listJobs(), api.listBackups().catch(() => ({ items: [] }))]);
    setHealth(h);
    setJobs(j.items);
    setBackups(b.items);
  };

  useEffect(() => {
    void load();
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">System Health &amp; Backup Operations</h1>
          <div className="page-sub">
            Honest per-subsystem availability checks, background worker jobs, and SQLite backups
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button
            className="btn btn-primary btn-sm"
            onClick={async () => {
              const res = await api.createBackup();
              setMsg(`Created SQLite backup: ${String(res.filename)}`);
              void load();
            }}
          >
            <HardDrive size={14} /> Create DB Backup
          </button>
          <button className="btn btn-sm" onClick={() => void load()}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {msg && <div className="alert-banner alert-success">{msg}</div>}

      <div className="kpi-grid">
        {health?.subsystems &&
          Object.entries(health.subsystems).map(([name, info]) => (
            <div key={name} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ textTransform: "capitalize" }}>{name.replace("_", " ")}</strong>
                <span
                  className={`badge ${
                    info.status === "available"
                      ? "badge-green"
                      : info.status === "not_configured"
                        ? "badge-amber"
                        : "badge-red"
                  }`}
                >
                  {info.status}
                </span>
              </div>
              <div className="muted" style={{ marginTop: 6 }}>{info.detail}</div>
            </div>
          ))}
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Background Processing Jobs ({jobs.length})</div>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Job UID</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Actor</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((j) => (
                  <tr key={String(j.id)}>
                    <td className="mono">{String(j.job_uid)}</td>
                    <td>{String(j.job_type)}</td>
                    <td>
                      <span className={`badge ${j.status === "completed" ? "badge-green" : "badge-red"}`}>
                        {String(j.status)}
                      </span>
                    </td>
                    <td>{String(j.actor)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-title">Database Backups ({backups.length})</div>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Size (bytes)</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {backups.map((b) => (
                  <tr key={String(b.filename)}>
                    <td className="mono">{String(b.filename)}</td>
                    <td className="mono">{String(b.size_bytes)}</td>
                    <td className="mono">{new Date(String(b.modified_at)).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
