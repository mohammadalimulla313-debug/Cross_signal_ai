import { useEffect, useState } from "react";
import { Database, Download } from "lucide-react";
import { api } from "../api";

interface Props {
  onDataChanged: () => void;
}

export function DatasetsView({ onDataChanged }: Props) {
  const [summary, setSummary] = useState<{
    public_reports: number;
    synthetic_reports: number;
    duplicate_reports: number;
    total_reports: number;
  } | null>(null);
  const [auditLogs, setAuditLogs] = useState<Record<string, unknown>[]>([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const [s, a] = await Promise.all([api.datasetSummary(), api.auditLogs()]);
    setSummary(s);
    setAuditLogs(a.items);
  };

  useEffect(() => {
    void load();
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Dataset Management &amp; Audit Trail</h1>
          <div className="page-sub">
            Public SmishTank corpus and synthetic cross-channel benchmark records are strictly separated
          </div>
        </div>
      </div>

      {msg && <div className="alert-banner alert-success">{msg}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-title">
            <Database size={16} color="#3b82f6" /> Dataset Classification Breakdown
          </div>
          {summary && (
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 12 }}>
              <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                <div className="muted">Public SmishTank Records</div>
                <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                  {summary.public_reports}
                </div>
              </div>
              <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                <div className="muted">Synthetic Cross-Channel Records</div>
                <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                  {summary.synthetic_reports}
                </div>
              </div>
              <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                <div className="muted">Duplicate Records Flagged</div>
                <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                  {summary.duplicate_reports}
                </div>
              </div>
              <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                <div className="muted">Total Indexed Reports</div>
                <div className="mono" style={{ fontSize: "1.4rem", fontWeight: 700 }}>
                  {summary.total_reports}
                </div>
              </div>
            </div>
          )}

          <div style={{ display: "flex", gap: 10, marginTop: 14, flexWrap: "wrap" }}>
            <button
              className="btn btn-primary btn-sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const res = await api.loadPublicDataset(120);
                  setMsg(`Public dataset load: ${JSON.stringify(res)}`);
                  await load();
                  onDataChanged();
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Download size={14} /> Load Additional Public Records (120)
            </button>
            <button
              className="btn btn-sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const res = await api.loadSyntheticDataset();
                  setMsg(`Synthetic dataset load: ${JSON.stringify(res)}`);
                  await load();
                  onDataChanged();
                } finally {
                  setBusy(false);
                }
              }}
            >
              Ensure Synthetic Benchmark Loaded
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-title">System &amp; Analyst Audit Log</div>
          <div className="table-wrap" style={{ marginTop: 10, maxHeight: 340, overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Target</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((a) => (
                  <tr key={String(a.id)}>
                    <td className="mono">{String(a.action)}</td>
                    <td>{String(a.actor)}</td>
                    <td className="mono">
                      {String(a.target_type)}:{String(a.target_id)}
                    </td>
                    <td className="mono">{new Date(String(a.created_at)).toLocaleString()}</td>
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
