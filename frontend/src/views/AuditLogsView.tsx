import { useEffect, useState } from "react";
import { Shield } from "lucide-react";
import { api } from "../api";

export function AuditLogsView() {
  const [logs, setLogs] = useState<Record<string, unknown>[]>([]);
  const [query, setQuery] = useState("");

  useEffect(() => {
    void api.auditLogs().then((res) => setLogs(res.items));
  }, []);

  const filtered = logs.filter((l) =>
    `${l.action} ${l.actor} ${l.target_type} ${JSON.stringify(l.details)}`.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Forensic &amp; Security Audit Trail</h1>
          <div className="page-sub">Immutable record of logins, uploads, integrity checks, analyst decisions, and exports</div>
        </div>
      </div>

      <div className="card">
        <div className="controls-row">
          <Shield size={16} color="#3b82f6" />
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="Filter audit events by actor, action, or target..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Target</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((a) => (
                <tr key={String(a.id)}>
                  <td className="mono">{new Date(String(a.created_at)).toLocaleString()}</td>
                  <td>{String(a.actor)}</td>
                  <td className="mono">{String(a.action)}</td>
                  <td className="mono">
                    {String(a.target_type)}:{String(a.target_id)}
                  </td>
                  <td className="mono muted">{JSON.stringify(a.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
