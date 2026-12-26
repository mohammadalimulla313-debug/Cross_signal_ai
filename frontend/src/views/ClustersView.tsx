import { useEffect, useState, type FormEvent } from "react";
import { Check, GitMerge, Plus, RefreshCw, X } from "lucide-react";
import { api } from "../api";
import "./ClustersView.css";
import type { IncidentCluster, NavSection } from "../types";

interface Props {
  onOpenReport: (reportId: number) => void;
  onDataChanged: () => void;
  onNavigate: (section: NavSection) => void;
}

function clusterStatus(cluster: IncidentCluster) {
  if (cluster.analyst_status === "rejected") return "Rejected";
  if (cluster.analyst_status === "confirmed" || cluster.cluster_type === "analyst_confirmed") return "Confirmed";
  if (cluster.cluster_type === "machine_suggested") return "Suggested · unreviewed";
  return cluster.analyst_status.replaceAll("_", " ");
}

export function ClustersView({ onOpenReport, onDataChanged, onNavigate }: Props) {
  const [clusters, setClusters] = useState<IncidentCluster[]>([]);
  const [selected, setSelected] = useState<IncidentCluster | null>(null);
  const [newName, setNewName] = useState("");
  const [newReportIds, setNewReportIds] = useState("");
  const [mergeTargetId, setMergeTargetId] = useState("");
  const [addRepId, setAddRepId] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.listClusters();
      setClusters(response.items);
      setSelected((current) => response.items.find((cluster) => cluster.id === current?.id) || response.items[0] || null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Failed to load incident clusters.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const perform = async (label: string, action: () => Promise<void>) => {
    setBusyAction(label);
    setError("");
    setMsg("");
    try {
      await action();
    } catch (actionError) {
      setError(actionError instanceof Error ? actionError.message : "The cluster action could not be completed.");
    } finally {
      setBusyAction("");
    }
  };

  const handleGenerate = () => perform("regenerate", async () => {
    const response = await api.generateClusters(0.42);
    setMsg(`Generated ${response.generated_count} machine-suggested candidate cluster(s).`);
    await load();
    onDataChanged();
  });

  const handleCreate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!newName.trim()) return;
    void perform("create", async () => {
      const ids = newReportIds
        .split(",")
        .map((value) => Number(value.trim()))
        .filter((value) => Number.isInteger(value) && value > 0);
      const created = await api.createCluster({
        name: newName.trim(),
        report_ids: [...new Set(ids)],
        summary: "Analyst-curated cluster",
      });
      setNewName("");
      setNewReportIds("");
      setCreateOpen(false);
      setSelected(created);
      setMsg("Created analyst-curated cluster.");
      await load();
      onDataChanged();
    });
  };

  const updateSelected = (label: string, payload: Record<string, unknown>, message: string, refreshHealth = false) => {
    if (!selected) return;
    void perform(label, async () => {
      await api.updateCluster(selected.id, payload);
      setMsg(message);
      await load();
      if (refreshHealth) onDataChanged();
    });
  };

  const removeReport = (reportId: number) => {
    updateSelected("remove-report", { remove_report_ids: [reportId] }, `Removed report #${reportId} from the cluster.`, true);
  };

  const addReport = () => {
    const reportId = Number(addRepId.trim());
    if (!selected || !Number.isInteger(reportId) || reportId <= 0) {
      setError("Enter a valid positive report ID.");
      return;
    }
    void perform("add-report", async () => {
      await api.updateCluster(selected.id, { add_report_ids: [reportId] });
      setAddRepId("");
      setMsg(`Added report #${reportId} to the cluster.`);
      await load();
      onDataChanged();
    });
  };

  const mergeCluster = () => {
    if (!selected || !mergeTargetId) return;
    void perform("merge", async () => {
      await api.updateCluster(selected.id, { merge_cluster_id: Number(mergeTargetId) });
      setMergeTargetId("");
      setMsg("Merged clusters after analyst review.");
      await load();
      onDataChanged();
    });
  };

  return (
    <div className="scam-campaigns">
      <div className="sc-breadcrumb">
        <span>Workspace <i>/</i> <strong>Scam Campaigns</strong></span>
        <div className="sc-tabs" role="group" aria-label="Scam Campaigns views">
          <button type="button" className="active" aria-current="page" onClick={() => onNavigate("clusters")}>Clusters</button>
          <button type="button" onClick={() => onNavigate("cases")}>Cases</button>
          <button type="button" onClick={() => onNavigate("workspace")}>Workspace</button>
        </div>
      </div>

      <section className="sc-hero">
        <div>
          <div className="sc-kicker">05 / CAMPAIGN INVESTIGATION</div>
          <h1>Scam <span>Campaigns.</span></h1>
          <p>Review related reports and confirm scam incidents.</p>
        </div>
        <div className="sc-hero-actions">
          <button type="button" className="sc-create-toggle" aria-expanded={createOpen} aria-controls="sc-create-panel" onClick={() => setCreateOpen((open) => !open)}>
            {createOpen ? <X size={15} /> : <Plus size={15} />} {createOpen ? "Close form" : "Create cluster"}
          </button>
          <button type="button" className="sc-regenerate" onClick={() => void handleGenerate()} disabled={busyAction !== ""}>
            <RefreshCw size={14} className={busyAction === "regenerate" ? "is-spinning" : ""} />
            {busyAction === "regenerate" ? "Regenerating…" : "Regenerate clusters"}
          </button>
        </div>
      </section>

      {createOpen && (
        <section className="sc-create-panel" id="sc-create-panel">
          <div className="sc-create-copy"><h2>Create analyst cluster</h2><p>Group report IDs manually for investigation.</p></div>
          <form className="sc-create-form" onSubmit={handleCreate}>
            <label><span>Cluster title</span><input required value={newName} onChange={(event) => setNewName(event.target.value)} placeholder="e.g. Delivery scam reports" /></label>
            <label><span>Report IDs (comma-separated)</span><input value={newReportIds} onChange={(event) => setNewReportIds(event.target.value)} placeholder="e.g. 12, 18, 24" /></label>
            <button type="submit" className="sc-create-submit" disabled={busyAction !== "" || !newName.trim()}>
              <Plus size={14} /> {busyAction === "create" ? "Creating…" : "Create"}
            </button>
          </form>
        </section>
      )}

      {error && <div className="sc-message error" role="alert"><span>{error}</span><button type="button" onClick={() => void load()}>Retry</button></div>}
      {msg && <div className="sc-message" role="status">{msg}</div>}

      <div className="sc-grid">
        <section className="sc-panel sc-list-panel">
          <div className="sc-panel-head">
            <div><h2>Incident clusters</h2><p>Select a cluster to inspect its evidence.</p></div>
            <span className="sc-count">{loading ? "Loading…" : `${clusters.length} clusters`}</span>
          </div>
          <div className="sc-cluster-list">
            {loading && clusters.length === 0 && <div className="sc-empty">Loading incident clusters…</div>}
            {!loading && !error && clusters.length === 0 && <div className="sc-empty">No incident clusters are available.</div>}
            {clusters.map((cluster) => (
              <button
                type="button"
                key={cluster.id}
                className={`sc-cluster-item${selected?.id === cluster.id ? " selected" : ""}`}
                aria-pressed={selected?.id === cluster.id}
                onClick={() => setSelected(cluster)}
              >
                <span className="sc-cluster-title">{cluster.name}</span>
                <span className="sc-cluster-meta"><span className="sc-cluster-id">{cluster.cluster_uid}</span><b>{cluster.report_ids.length} reports</b><b>{cluster.channel_diversity} channels</b></span>
                <span className={`sc-cluster-state ${cluster.analyst_status} ${cluster.cluster_type}`}>
                  {clusterStatus(cluster)}
                </span>
              </button>
            ))}
          </div>
          <div className="sc-table-foot">Machine-suggested groups remain candidates until an analyst reviews them.</div>
        </section>

        <section className="sc-panel sc-detail-panel" aria-live="polite">
          {!selected ? (
            <div className="sc-empty sc-detail-empty">{loading ? "Loading cluster details…" : "Select a cluster to inspect it."}</div>
          ) : (
            <div className="sc-detail">
              <div className="sc-detail-top"><span className="sc-detail-label">CLUSTER DETAILS · {selected.cluster_uid}</span><span className={`sc-cluster-state ${selected.analyst_status} ${selected.cluster_type}`}>{clusterStatus(selected)}</span></div>
              <h2>{selected.name}</h2>
              <p className="sc-summary">{selected.summary || "No cluster summary is available."}</p>
              <div className="sc-stats">
                <div><span>CONNECTED REPORTS</span><strong>{selected.report_ids.length}</strong></div>
                <div><span>CHANNEL DIVERSITY</span><strong>{selected.channel_diversity}</strong></div>
              </div>

              <div className="sc-review-actions">
                <button type="button" className="sc-confirm" disabled={busyAction !== ""} onClick={() => updateSelected("confirm", { analyst_status: "confirmed", cluster_type: "analyst_confirmed" }, `Marked ${selected.cluster_uid} as analyst confirmed.`, true)}>
                  <Check size={14} /> Confirm incident cluster
                </button>
                <button type="button" className="sc-reject" disabled={busyAction !== ""} onClick={() => updateSelected("reject", { analyst_status: "rejected" }, `Rejected ${selected.cluster_uid}.`, true)}>
                  <X size={14} /> Reject cluster
                </button>
              </div>

              <section className="sc-evidence-section">
                <h3>Shared entities <span>{selected.shared_entities.length}</span></h3>
                {selected.shared_entities.length ? (
                  <div className="sc-entity-list">{selected.shared_entities.map((entity, index) => (
                    <span className="sc-entity-chip" key={`${entity.entity_type}-${entity.normalized_value}-${index}`}>
                      {entity.entity_type}: {entity.normalized_value} <b>({entity.report_count})</b>
                    </span>
                  ))}</div>
                ) : <p className="sc-muted">No shared entities are associated with this cluster.</p>}
              </section>

              <section className="sc-evidence-section">
                <h3>Connected reports <span>{selected.report_ids.length}</span></h3>
                {selected.report_ids.length ? (
                  <div className="sc-reports-grid">{selected.report_ids.map((reportId) => (
                    <div className="sc-report-link" key={reportId}>
                      <button type="button" className="sc-open-report" onClick={() => onOpenReport(reportId)}>Report #{reportId} <span>↗</span></button>
                      <button type="button" className="sc-remove-report" aria-label={`Remove report ${reportId} from cluster`} title="Separate report from cluster" disabled={busyAction !== ""} onClick={() => removeReport(reportId)}><X size={14} /></button>
                    </div>
                  ))}</div>
                ) : <p className="sc-muted">This cluster has no connected reports.</p>}
              </section>

              <details className="sc-membership-tools">
                <summary>Manage cluster membership</summary>
                <div className="sc-membership-body">
                  <form className="sc-add-report" onSubmit={(event) => { event.preventDefault(); addReport(); }}>
                    <label><span>Add report ID</span><input inputMode="numeric" value={addRepId} onChange={(event) => setAddRepId(event.target.value)} placeholder="Report ID" /></label>
                    <button type="submit" disabled={busyAction !== "" || !addRepId.trim()}>Add report</button>
                  </form>
                  <div className="sc-merge-row">
                    <label><span>Merge another cluster into this one</span><select value={mergeTargetId} onChange={(event) => setMergeTargetId(event.target.value)}>
                      <option value="">Select cluster…</option>
                      {clusters.filter((cluster) => cluster.id !== selected.id).map((cluster) => <option key={cluster.id} value={cluster.id}>{cluster.cluster_uid}: {cluster.name}</option>)}
                    </select></label>
                    <button type="button" disabled={busyAction !== "" || !mergeTargetId} onClick={mergeCluster}><GitMerge size={14} /> Merge</button>
                  </div>
                </div>
              </details>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
