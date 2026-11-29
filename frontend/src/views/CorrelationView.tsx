import { useEffect, useState } from "react";
import { Check, ChevronDown, ChevronUp, HelpCircle, Play, X } from "lucide-react";
import { api } from "../api";
import { HelpTooltip } from "../components/HelpTooltip";
import type { RelationshipRecord } from "../types";

interface Props {
  onOpenReport: (id: number) => void;
  onDataChanged: () => void;
}

export function CorrelationView({ onOpenReport, onDataChanged }: Props) {
  const [items, setItems] = useState<RelationshipRecord[]>([]);
  const [selected, setSelected] = useState<RelationshipRecord | null>(null);
  const [expandedEvidence, setExpandedEvidence] = useState(false);
  const [statusFilter, setStatusFilter] = useState("all");
  const [tierFilter, setTierFilter] = useState("all");
  const [running, setRunning] = useState(false);

  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [analystName, setAnalystName] = useState("Lead Investigator");
  const [feedback, setFeedback] = useState("");

  const load = async () => {
    const res = await api.listCorrelations({ status: statusFilter, priority_tier: tierFilter });
    setItems(res.items);
    if (selected) {
      setSelected(res.items.find((x) => x.id === selected.id) || res.items[0] || null);
    } else if (res.items.length > 0) {
      setSelected(res.items[0]);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, tierFilter]);

  const handleRun = async () => {
    setRunning(true);
    setFeedback("");
    try {
      const res = await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      setFeedback(`Evaluated ${res.pairs_evaluated} pairs; saved ${res.relationships_saved} candidate relationships.`);
      await load();
      onDataChanged();
    } finally {
      setRunning(false);
    }
  };

  const handleDecision = async (decision: "confirmed" | "rejected" | "needs_review") => {
    if (!selected || reason.trim().length < 3) {
      setFeedback("Please enter a short reason (min 3 characters) before recording your decision.");
      return;
    }
    const updated = await api.decideRelationship(selected.id, {
      decision,
      analyst_name: analystName,
      reason,
      notes,
    });
    setSelected(updated);
    setReason("");
    setNotes("");
    setFeedback(`Recorded '${decision}' decision for pair #${updated.id}.`);
    await load();
    onDataChanged();
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            Cross-Channel Relationships
            <HelpTooltip text="Machine-suggested links are prioritisation aids; investigators remain responsible for confirming or rejecting every link." />
          </h1>
          <div className="page-sub">
            Simple summary by default — click View Evidence to inspect detailed rarity, semantic &amp; counter-evidence
          </div>
        </div>
        <button className="btn btn-primary" onClick={() => void handleRun()} disabled={running}>
          <Play size={14} /> {running ? "Correlating..." : "Run Correlation"}
        </button>
      </div>

      {feedback && <div className="alert-banner alert-success">{feedback}</div>}

      <div className="card" style={{ marginBottom: 14 }}>
        <div className="controls-row" style={{ marginBottom: 0 }}>
          <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All Review Statuses</option>
            <option value="candidate">Candidate (Machine Suggested)</option>
            <option value="confirmed">Analyst Confirmed</option>
            <option value="needs_review">Needs Review</option>
            <option value="rejected">Rejected</option>
          </select>

          <select className="select" value={tierFilter} onChange={(e) => setTierFilter(e.target.value)}>
            <option value="all">All Priority Levels</option>
            <option value="high">High Priority</option>
            <option value="medium">Medium Priority</option>
            <option value="low">Low Priority</option>
          </select>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "390px 1fr", gap: 16, alignItems: "start" }}>
        <div className="card" style={{ maxHeight: 650, overflowY: "auto" }}>
          <div className="card-title">Pairs ({items.length})</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
            {items.map((rel) => (
              <div
                key={rel.id}
                onClick={() => {
                  setSelected(rel);
                  setExpandedEvidence(false);
                }}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  border: `1px solid ${selected?.id === rel.id ? "var(--accent)" : "var(--border)"}`,
                  background: selected?.id === rel.id ? "rgba(59,130,246,0.1)" : "var(--bg-subtle)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong className="mono">{rel.report_a_uid} ↔ {rel.report_b_uid}</strong>
                  <span className={`badge ${rel.priority_tier === "high" ? "badge-red" : "badge-amber"}`}>
                    {rel.overall_score.toFixed(2)} ({rel.priority_tier})
                  </span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4, fontSize: "0.78rem" }}>
                  <span className="muted">{rel.channel_pair}</span>
                  <span className={`badge ${rel.status === "confirmed" ? "badge-green" : "badge-blue"}`}>
                    {rel.status === "candidate" ? "Machine Suggested" : rel.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          {!selected ? (
            <div className="muted">Select a pair to review.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Default Simple View */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 8 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.06rem" }}>
                    {selected.report_a_uid} ↔ {selected.report_b_uid}
                  </h2>
                  <div className="muted">
                    {selected.channel_pair} · Heuristic Score:{" "}
                    <strong>{selected.overall_score.toFixed(3)}</strong>
                    <HelpTooltip text="Heuristic prioritisation score (0–1). Higher score = more corroborating indicators, not proof of common attacker." />
                  </div>
                </div>
                <span className={`badge ${selected.status === "confirmed" ? "badge-green" : "badge-amber"}`}>
                  {selected.status === "candidate" ? "Machine Suggested (Unreviewed)" : `Analyst: ${selected.status}`}
                </span>
              </div>

              <div className="grid-2" style={{ marginBottom: 0 }}>
                <div className="card" style={{ background: "var(--bg-subtle)", padding: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong className="mono">{selected.report_a_uid} ({selected.report_a_channel})</strong>
                    <button className="btn btn-sm" onClick={() => onOpenReport(selected.report_a_id)}>Open</button>
                  </div>
                  <div className="muted" style={{ marginTop: 4 }}>{selected.report_a_excerpt}</div>
                </div>
                <div className="card" style={{ background: "var(--bg-subtle)", padding: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong className="mono">{selected.report_b_uid} ({selected.report_b_channel})</strong>
                    <button className="btn btn-sm" onClick={() => onOpenReport(selected.report_b_id)}>Open</button>
                  </div>
                  <div className="muted" style={{ marginTop: 4 }}>{selected.report_b_excerpt}</div>
                </div>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 4 }}>Shared Indicators</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {selected.evidence_items
                    .filter((ev) => ev.evidence_type === "shared_entity")
                    .map((ev) => (
                      <span key={ev.id} className="badge badge-cyan">{ev.indicator_value}</span>
                    ))}
                </div>
              </div>

              {/* Progressive Disclosure Toggle */}
              <button className="btn" onClick={() => setExpandedEvidence((v) => !v)}>
                {expandedEvidence ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                {expandedEvidence ? "Hide Detailed Evidence" : "View Evidence & Scoring Breakdown"}
              </button>

              {expandedEvidence && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10, padding: 12, background: "var(--bg-subtle)", borderRadius: 10 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 8 }}>
                    {[
                      { lbl: "Exact Match", val: selected.exact_entity_score },
                      { lbl: "Rarity", val: selected.rarity_score },
                      { lbl: "Semantic", val: selected.semantic_score },
                      { lbl: "Temporal", val: selected.temporal_score },
                      { lbl: "Threat Intel", val: selected.threat_intel_score },
                    ].map((f) => (
                      <div key={f.lbl} className="card" style={{ padding: 8 }}>
                        <div className="muted" style={{ fontSize: "0.72rem" }}>{f.lbl}</div>
                        <div className="mono" style={{ fontWeight: 700 }}>{f.val.toFixed(3)}</div>
                      </div>
                    ))}
                  </div>
                  <div className="muted">{selected.explanation_text}</div>
                  {selected.counter_evidence.length > 0 && (
                    <div style={{ fontSize: "0.8rem", color: "#fbbf24" }}>
                      <strong>Counter-evidence:</strong> {selected.counter_evidence.join(" · ")}
                    </div>
                  )}
                  {selected.missing_evidence.length > 0 && (
                    <div style={{ fontSize: "0.8rem", color: "#60a5fa" }}>
                      <strong>Missing evidence:</strong> {selected.missing_evidence.join(" · ")}
                    </div>
                  )}
                </div>
              )}

              {/* Analyst Review Actions */}
              <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                <div className="card-title" style={{ fontSize: "0.88rem" }}>Analyst Decision</div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 8, marginTop: 8 }}>
                  <input className="input" value={analystName} onChange={(e) => setAnalystName(e.target.value)} placeholder="Analyst" />
                  <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason for decision (required)..." />
                </div>
                <textarea className="textarea" rows={2} style={{ width: "100%", marginTop: 8 }} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Optional notes..." />
                <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                  <button className="btn btn-success btn-sm" onClick={() => void handleDecision("confirmed")}>
                    <Check size={14} /> Confirm
                  </button>
                  <button className="btn btn-sm" onClick={() => void handleDecision("needs_review")}>
                    <HelpCircle size={14} /> Needs Review
                  </button>
                  <button className="btn btn-danger btn-sm" onClick={() => void handleDecision("rejected")}>
                    <X size={14} /> Reject
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
