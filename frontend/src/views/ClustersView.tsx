import { useEffect, useState } from "react";
import { Check, GitMerge, Layers, Plus } from "lucide-react";
import { api } from "../api";
import type { IncidentCluster } from "../types";

interface Props {
  onOpenReport: (reportId: number) => void;
  onDataChanged: () => void;
}

export function ClustersView({ onOpenReport, onDataChanged }: Props) {
  const [clusters, setClusters] = useState<IncidentCluster[]>([]);
  const [selected, setSelected] = useState<IncidentCluster | null>(null);
  const [newName, setNewName] = useState("");
  const [newReportIds, setNewReportIds] = useState("");
  const [mergeTargetId, setMergeTargetId] = useState("");
  const [addRepId, setAddRepId] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    const res = await api.listClusters();
    setClusters(res.items);
    if (selected) {
      setSelected(res.items.find((c) => c.id === selected.id) || res.items[0] || null);
    } else if (res.items.length > 0) {
      setSelected(res.items[0]);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleGenerate = async () => {
    const res = await api.generateClusters(0.42);
    setMsg(`Generated ${res.generated_count} machine-suggested candidate cluster(s).`);
    await load();
    onDataChanged();
  };

  const handleCreate = async () => {
    if (!newName.trim()) return;
    const ids = newReportIds
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => !Number.isNaN(n) && n > 0);
    await api.createCluster({ name: newName.trim(), report_ids: ids, summary: "Analyst-curated cluster" });
    setNewName("");
    setNewReportIds("");
    setMsg("Created analyst-confirmed cluster.");
    await load();
    onDataChanged();
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Incident Cluster Management</h1>
          <div className="page-sub">
            Distinguishes machine-suggested candidate groups from analyst-confirmed incidents
          </div>
        </div>
        <button className="btn btn-primary" onClick={() => void handleGenerate()}>
          <Layers size={14} /> Regenerate Candidate Clusters
        </button>
      </div>

      {msg && <div className="alert-banner alert-success">{msg}</div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title">Create Analyst Cluster</div>
        <div className="controls-row" style={{ marginTop: 8, marginBottom: 0 }}>
          <input
            className="input"
            placeholder="Cluster title"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <input
            className="input"
            placeholder="Report IDs (comma-separated, e.g. 1,2,3)"
            value={newReportIds}
            onChange={(e) => setNewReportIds(e.target.value)}
          />
          <button className="btn btn-primary btn-sm" onClick={() => void handleCreate()}>
            <Plus size={14} /> Create
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Clusters ({clusters.length})</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
            {clusters.map((c) => (
              <div
                key={c.id}
                onClick={() => setSelected(c)}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  border: `1px solid ${selected?.id === c.id ? "var(--accent)" : "var(--border)"}`,
                  background: selected?.id === c.id ? "rgba(59,130,246,0.1)" : "var(--bg-subtle)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{c.name}</strong>
                  <span
                    className={`badge ${
                      c.cluster_type === "analyst_confirmed" ? "badge-green" : "badge-amber"
                    }`}
                  >
                    {c.cluster_type}
                  </span>
                </div>
                <div className="muted" style={{ marginTop: 4 }}>
                  {c.cluster_uid} · {c.report_ids.length} reports · {c.channel_diversity} channel(s) · Status:{" "}
                  {c.analyst_status}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          {!selected ? (
            <div className="muted">Select a cluster to manage reports and analyst review status.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.05rem" }}>{selected.name}</h2>
                  <div className="muted">{selected.summary}</div>
                </div>
                <span className="badge badge-blue">{selected.analyst_status}</span>
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  className="btn btn-success btn-sm"
                  onClick={() =>
                    void api
                      .updateCluster(selected.id, {
                        analyst_status: "confirmed",
                        cluster_type: "analyst_confirmed",
                      })
                      .then(() => {
                        setMsg(`Marked ${selected.cluster_uid} as analyst_confirmed.`);
                        void load();
                        onDataChanged();
                      })
                  }
                >
                  <Check size={14} /> Confirm Incident Cluster
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={() =>
                    void api
                      .updateCluster(selected.id, { analyst_status: "rejected" })
                      .then(() => {
                        setMsg(`Rejected ${selected.cluster_uid}.`);
                        void load();
                      })
                  }
                >
                  Reject Cluster
                </button>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>Shared Entities</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {selected.shared_entities.length === 0 ? (
                    <span className="muted">None</span>
                  ) : (
                    selected.shared_entities.map((se, i) => (
                      <span key={i} className="badge badge-cyan">
                        {se.entity_type}: {se.normalized_value} ({se.report_count})
                      </span>
                    ))
                  )}
                </div>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>
                  Connected Reports ({selected.report_ids.length})
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {selected.report_ids.map((rid) => (
                    <div key={rid} className="badge badge-neutral" style={{ gap: 6 }}>
                      <span style={{ cursor: "pointer" }} onClick={() => onOpenReport(rid)}>
                        Report #{rid}
                      </span>
                      <button
                        style={{ background: "none", border: "none", cursor: "pointer", padding: 0 }}
                        title="Separate report from cluster"
                        onClick={() =>
                          void api
                            .updateCluster(selected.id, { remove_report_ids: [rid] })
                            .then(() => void load())
                        }
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="controls-row">
                <input
                  className="input"
                  placeholder="Add Report ID..."
                  value={addRepId}
                  onChange={(e) => setAddRepId(e.target.value)}
                />
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    const id = Number(addRepId);
                    if (id > 0) {
                      void api.updateCluster(selected.id, { add_report_ids: [id] }).then(() => {
                        setAddRepId("");
                        void load();
                      });
                    }
                  }}
                >
                  Add Report
                </button>
              </div>

              <div className="controls-row">
                <select
                  className="select"
                  value={mergeTargetId}
                  onChange={(e) => setMergeTargetId(e.target.value)}
                >
                  <option value="">Merge another cluster into this one...</option>
                  {clusters
                    .filter((c) => c.id !== selected.id)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.cluster_uid}: {c.name}
                      </option>
                    ))}
                </select>
                <button
                  className="btn btn-sm"
                  disabled={!mergeTargetId}
                  onClick={() =>
                    void api
                      .updateCluster(selected.id, { merge_cluster_id: Number(mergeTargetId) })
                      .then(() => {
                        setMergeTargetId("");
                        setMsg("Merged clusters after analyst review.");
                        void load();
                      })
                  }
                >
                  <GitMerge size={14} /> Merge
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
