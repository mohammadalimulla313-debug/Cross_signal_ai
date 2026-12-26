import { useEffect, useState } from "react";
import { CheckCircle2, Copy, Search, ShieldCheck } from "lucide-react";
import { api } from "../api";
import type { EvidenceIntegrityItem } from "../types";

interface Props {
  onOpenReport: (reportId: number) => void;
}

export function EvidenceExplorerView({ onOpenReport }: Props) {
  const [items, setItems] = useState<EvidenceIntegrityItem[]>([]);
  const [selected, setSelected] = useState<EvidenceIntegrityItem | null>(null);
  const [search, setSearch] = useState("");
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.listEvidence({ search: search.trim() || undefined });
      setItems(res.items);
      setSelected((current) => current ? res.items.find((x) => x.id === current.id) || res.items[0] || null : res.items[0] || null);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Could not load evidence items.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleVerify = async (evId: number) => {
    setVerifying(true);
    setError("");
    try {
      const updated = await api.verifyEvidence(evId);
      setSelected(updated);
      setMsg(`SHA-256 verification status for ${updated.evidence_uid}: ${updated.verification_status}`);
      await load();
    } catch (verifyError) {
      setError(verifyError instanceof Error ? verifyError.message : "Evidence verification failed.");
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Evidence Explorer &amp; Integrity Verification</h1>
          <div className="page-sub">
            SHA-256 cryptographic hashing, source provenance, and chain-of-custody event history
          </div>
        </div>
      </div>

      {msg && <div className="alert-banner alert-success">{msg}</div>}
      {error && <div className="alert-banner alert-error" role="alert">{error} <button className="btn btn-sm" onClick={() => void load()} disabled={loading || verifying}>Retry</button></div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <form
          className="controls-row"
          style={{ marginBottom: 0 }}
          onSubmit={(e) => {
            e.preventDefault();
            void load();
          }}
        >
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="Search EVD-..., filename, or SHA-256 hash..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button className="btn btn-primary btn-sm" type="submit">
            <Search size={13} /> Search Evidence
          </button>
        </form>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Preserved Evidence Items ({items.length})</div>
          {loading ? <div className="muted" role="status" aria-live="polite" style={{ padding: 16 }}>Loading evidence items…</div> : !error && items.length === 0 ? <div className="muted" style={{ padding: 16 }}>No evidence items match this search.</div> : !error && (
          <div className="table-wrap" style={{ marginTop: 10, maxHeight: 540, overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Evidence UID</th>
                  <th>Report</th>
                  <th>Filename</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {items.map((ev) => (
                  <tr
                    key={ev.id}
                    className="row-click"
                    tabIndex={0}
                    aria-selected={selected?.id === ev.id}
                    aria-label={`Inspect evidence ${ev.evidence_uid}, report ${ev.report_uid}, ${ev.original_filename}`}
                    onClick={() => setSelected(ev)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setSelected(ev);
                      }
                    }}
                    style={{
                      background: selected?.id === ev.id ? "rgba(59,130,246,0.12)" : undefined,
                    }}
                  >
                    <td className="mono">{ev.evidence_uid}</td>
                    <td className="mono">{ev.report_uid}</td>
                    <td>{ev.original_filename}</td>
                    <td>
                      <span
                        className={`badge ${
                          ev.verification_status === "verified" ? "badge-green" : "badge-red"
                        }`}
                      >
                        {ev.verification_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          )}
        </div>

        <div className="card">
          {!selected ? (
            <div className="muted">{loading ? "Loading evidence details…" : error ? "Evidence details are unavailable until the request succeeds." : "Select an evidence item to verify integrity and inspect custody history."}</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong className="mono">{selected.evidence_uid}</strong>
                <div style={{ display: "flex", gap: 6 }}>
                  <button className="btn btn-sm" onClick={() => onOpenReport(selected.report_id)}>
                    Open Report
                  </button>
                  <button className="btn btn-primary btn-sm" onClick={() => void handleVerify(selected.id)} disabled={verifying}>
                    <ShieldCheck size={14} /> {verifying ? "Verifying…" : "Verify SHA-256"}
                  </button>
                </div>
              </div>

              <div style={{ padding: 10, background: "var(--bg-subtle)", borderRadius: 8, fontSize: "0.8rem" }}>
                <div className="muted">SHA-256 Digest</div>
                <div style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 3 }}>
                  <span className="mono" style={{ wordBreak: "break-all" }}>{selected.sha256_hash}</span>
                  <button
                    className="btn btn-sm"
                    onClick={() => void navigator.clipboard.writeText(selected.sha256_hash)}
                    title="Copy hash"
                  >
                    <Copy size={12} />
                  </button>
                </div>
                <div className="muted" style={{ marginTop: 6 }}>
                  Size: {selected.file_size_bytes} bytes · Uploader: {selected.uploader_identity}
                </div>
              </div>

              <div>
                <div className="card-title" style={{ fontSize: "0.86rem" }}>Chain-of-Custody Log</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 6 }}>
                  {selected.custody_events.length === 0 ? <div className="muted">No custody events are available.</div> : selected.custody_events.map((ce, idx) => (
                    <div
                      key={idx}
                      style={{
                        padding: 8,
                        borderLeft: "2px solid var(--success)",
                        background: "var(--bg-subtle)",
                        fontSize: "0.78rem",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <strong className="mono">
                          <CheckCircle2 size={12} style={{ verticalAlign: "middle" }} /> {ce.action}
                        </strong>
                        <span className="muted">{new Date(ce.timestamp).toLocaleString()}</span>
                      </div>
                      <div className="muted">Actor: {ce.actor} — {ce.details}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="muted" style={{ fontSize: "0.75rem" }}>{selected.disclaimer}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
