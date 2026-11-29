import { useState } from "react";
import {
  ArrowLeftRight,
  CheckCircle2,
  ExternalLink,
  FileText,
  HelpCircle,
  Mail,
  MessageSquare,
  Phone,
  XCircle,
} from "lucide-react";
import { api } from "../../api";
import { HelpTooltip } from "../HelpTooltip";
import type { RelationshipRecord } from "../../types";

interface NodeSelection {
  kind: "node";
  data: Record<string, unknown>;
  connectedReports: { id: string; label: string; reportId?: number }[];
  connectedEntities: { id: string; label: string; visualType: string; entityId?: number }[];
  connectedEdges: { id: string; edgeType: string; label: string; metadata: Record<string, unknown> }[];
}

interface EdgeSelection {
  kind: "edge";
  data: Record<string, unknown>;
}

interface Props {
  selection: NodeSelection | EdgeSelection | null;
  relationship: RelationshipRecord | null;
  loadingRelationship: boolean;
  onOpenReport: (reportId: number) => void;
  onOpenEntity: (entityId: number) => void;
  onHighlightIndicator: (indicatorText: string) => void;
  onExpandNode: (nodeId: string) => void;
  onDecisionSaved: (updated: RelationshipRecord) => void;
}

function ChannelIcon({ channel }: { channel: string }) {
  if (channel === "email") return <Mail size={14} color="#3B82F6" />;
  if (channel === "call_transcript" || channel === "call") return <Phone size={14} color="#F59E0B" />;
  if (channel === "sms") return <MessageSquare size={14} color="#3B82F6" />;
  return <FileText size={14} color="#3B82F6" />;
}

export function RelationshipInspector({
  selection,
  relationship,
  loadingRelationship,
  onOpenReport,
  onOpenEntity,
  onHighlightIndicator,
  onExpandNode,
  onDecisionSaved,
}: Props) {
  const [confirmDialog, setConfirmDialog] = useState<{
    decision: "confirmed" | "rejected" | "needs_review";
  } | null>(null);
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleConfirmDecision = async () => {
    if (!relationship || !confirmDialog || reason.trim().length < 3) {
      setError("Please enter a documented reason (at least 3 characters).");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const updated = await api.decideRelationship(relationship.id, {
        decision: confirmDialog.decision,
        analyst_name: "Lead Investigator",
        reason: reason.trim(),
        notes: notes.trim(),
      });
      setConfirmDialog(null);
      setReason("");
      setNotes("");
      onDecisionSaved(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save analyst decision");
    } finally {
      setSubmitting(false);
    }
  };

  if (!selection) {
    return (
      <div className="card">
        <div className="card-title">Relationship Inspector</div>
        <div className="muted" style={{ marginTop: 8, lineHeight: 1.55 }}>
          Select any <strong>relationship edge</strong> to inspect the Relationship Strength Score,
          feature contributions, shared indicators, and analyst decision controls.
          <br />
          <br />
          Click any <strong>node</strong> to inspect entity provenance, or <strong>double-click</strong> a
          node to expand its connected neighborhood.
        </div>
      </div>
    );
  }

  // Relationship Inspector when a relationship edge is selected
  if (selection.kind === "edge" && relationship) {
    const score100 = Math.round(relationship.overall_score * 100);
    const radius = 42;
    const circumference = 2 * Math.PI * radius;
    const dashOffset = circumference * (1 - Math.max(0, Math.min(1, relationship.overall_score)));
    const ringColor =
      relationship.status === "confirmed"
        ? "#22C55E"
        : relationship.status === "rejected"
          ? "#EF4444"
          : "#3B82F6";

    const sharedIndicators = relationship.evidence_items.filter(
      (ev) => ev.evidence_type === "shared_entity"
    );

    const contributions: { label: string; value: number | null; color: string }[] = [
      { label: "Exact Entity Match", value: relationship.exact_entity_score, color: "#3B82F6" },
      { label: "Entity Rarity", value: relationship.rarity_score, color: "#06B6D4" },
      { label: "Semantic Similarity", value: relationship.semantic_score, color: "#A855F7" },
      { label: "Temporal Proximity", value: relationship.temporal_score, color: "#F59E0B" },
      {
        label: "Threat Intelligence",
        value: relationship.threat_intel_score > 0 ? relationship.threat_intel_score : null,
        color: "#22C55E",
      },
      {
        label: "Counter-Evidence",
        value:
          relationship.counter_evidence.length > 0
            ? Math.min(1, relationship.counter_evidence.length * 0.35)
            : null,
        color: "#EF4444",
      },
    ];

    return (
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {/* Section 1: Relationship Header */}
        <div style={{ borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div className="card-title" style={{ marginBottom: 0 }}>
              Relationship Inspector
            </div>
            <span className="mono muted">REL-{relationship.id}</span>
          </div>
          <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
            <span
              className={`badge ${
                relationship.status === "confirmed"
                  ? "badge-green"
                  : relationship.status === "rejected"
                    ? "badge-red"
                    : relationship.status === "needs_review"
                      ? "badge-amber"
                      : "badge-blue"
              }`}
            >
              {relationship.status === "candidate"
                ? "Candidate (Machine Suggested)"
                : relationship.status}
            </span>
            <span
              className={`badge ${
                relationship.priority_tier === "high"
                  ? "badge-red"
                  : relationship.priority_tier === "medium"
                    ? "badge-amber"
                    : "badge-neutral"
              }`}
            >
              Priority: {relationship.priority_tier}
            </span>
          </div>
        </div>

        {/* Section 2: Connected Reports */}
        <div>
          <div className="muted" style={{ marginBottom: 6 }}>Connected Reports</div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr auto 1fr", gap: 6, alignItems: "center" }}>
            <div
              onClick={() => onOpenReport(relationship.report_a_id)}
              style={{
                padding: 9,
                background: "var(--bg-subtle)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <ChannelIcon channel={relationship.report_a_channel} />
                <strong className="mono" style={{ fontSize: "0.76rem" }}>
                  {relationship.report_a_uid}
                </strong>
              </div>
              <div className="muted" style={{ fontSize: "0.71rem", marginTop: 3 }}>
                {relationship.report_a_channel}
              </div>
            </div>

            <ArrowLeftRight size={15} color="var(--text-muted)" />

            <div
              onClick={() => onOpenReport(relationship.report_b_id)}
              style={{
                padding: 9,
                background: "var(--bg-subtle)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <ChannelIcon channel={relationship.report_b_channel} />
                <strong className="mono" style={{ fontSize: "0.76rem" }}>
                  {relationship.report_b_uid}
                </strong>
              </div>
              <div className="muted" style={{ fontSize: "0.71rem", marginTop: 3 }}>
                {relationship.report_b_channel}
              </div>
            </div>
          </div>
        </div>

        {/* Section 3: Circular Relationship Strength Score */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: 12,
            background: "var(--bg-subtle)",
            borderRadius: 10,
            border: "1px solid var(--border)",
          }}
        >
          <svg width="102" height="102" viewBox="0 0 102 102" style={{ flexShrink: 0 }}>
            <circle cx="51" cy="51" r={radius} fill="none" stroke="var(--border)" strokeWidth="8" />
            <circle
              cx="51"
              cy="51"
              r={radius}
              fill="none"
              stroke={ringColor}
              strokeWidth="8"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              transform="rotate(-90 51 51)"
            />
            <text
              x="51"
              y="49"
              textAnchor="middle"
              fill="var(--text)"
              fontSize="19"
              fontWeight="700"
            >
              {score100}
            </text>
            <text x="51" y="65" textAnchor="middle" fill="var(--text-muted)" fontSize="10">
              / 100
            </text>
          </svg>
          <div>
            <div style={{ fontWeight: 700, fontSize: "0.88rem" }}>
              Relationship Strength Score
              <HelpTooltip text="Deterministic heuristic prioritisation aid (0–100), not a calibrated probability or proof of common attribution." />
            </div>
            <div className="muted" style={{ fontSize: "0.75rem", marginTop: 4, lineHeight: 1.4 }}>
              Heuristic prioritisation score derived from corroborating indicators and semantic/temporal features.
            </div>
          </div>
        </div>

        {/* Section 4: Evidence Contribution Metrics */}
        <div>
          <div className="muted" style={{ marginBottom: 6 }}>Evidence Contribution Metrics</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
            {contributions.map((c) => (
              <div key={c.label}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.76rem", marginBottom: 2 }}>
                  <span>{c.label}</span>
                  <span className="mono">
                    {c.value === null ? "Not Available" : `${Math.round(c.value * 100)}%`}
                  </span>
                </div>
                <div className="bar-track" style={{ height: 6 }}>
                  <div
                    className="bar-fill"
                    style={{
                      width: `${c.value === null ? 0 : Math.round(c.value * 100)}%`,
                      background: c.color,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Section 5: Shared Indicators */}
        <div>
          <div className="muted" style={{ marginBottom: 6 }}>
            Shared Indicators ({sharedIndicators.length}) — click to highlight in graph
          </div>
          {sharedIndicators.length === 0 ? (
            <div className="muted" style={{ fontSize: "0.78rem" }}>
              No shared concrete indicators; linked via semantic/temporal cues.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {sharedIndicators.map((ev) => {
                const rawVal = ev.indicator_value.includes(":")
                  ? ev.indicator_value.split(":").slice(1).join(":")
                  : ev.indicator_value;
                return (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => onHighlightIndicator(rawVal)}
                    style={{
                      textAlign: "left",
                      padding: "7px 9px",
                      borderRadius: 8,
                      background: "var(--bg-subtle)",
                      border: "1px solid var(--border)",
                      cursor: "pointer",
                      fontSize: "0.78rem",
                    }}
                  >
                    <div className="mono" style={{ fontWeight: 600 }}>{ev.indicator_value}</div>
                    {Boolean(ev.details?.excerpt_a) && (
                      <div className="muted" style={{ fontSize: "0.72rem", marginTop: 2 }}>
                        {String(ev.details.excerpt_a)}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Counter-evidence / Missing info */}
        {(relationship.counter_evidence.length > 0 || relationship.missing_evidence.length > 0) && (
          <div style={{ padding: 9, background: "var(--bg-subtle)", borderRadius: 8, fontSize: "0.75rem" }}>
            {relationship.counter_evidence.length > 0 && (
              <div style={{ color: "#F59E0B", marginBottom: 4 }}>
                <strong>Counter-Evidence:</strong> {relationship.counter_evidence.join(" · ")}
              </div>
            )}
            {relationship.missing_evidence.length > 0 && (
              <div style={{ color: "#60A5FA" }}>
                <strong>Missing Info:</strong> {relationship.missing_evidence.join(" · ")}
              </div>
            )}
          </div>
        )}

        {/* Section 6: Analyst Decision Actions */}
        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
          <div className="muted" style={{ marginBottom: 8 }}>Analyst Decision Controls</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              className="btn btn-success btn-sm"
              onClick={() => {
                setError("");
                setConfirmDialog({ decision: "confirmed" });
              }}
            >
              <CheckCircle2 size={14} /> Confirm Link
            </button>
            <button
              className="btn btn-danger btn-sm"
              onClick={() => {
                setError("");
                setConfirmDialog({ decision: "rejected" });
              }}
            >
              <XCircle size={14} /> Reject Link
            </button>
            <button
              className="btn btn-sm"
              onClick={() => {
                setError("");
                setConfirmDialog({ decision: "needs_review" });
              }}
            >
              <HelpCircle size={14} /> Mark for Review
            </button>
          </div>

          {relationship.decisions.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <div className="muted" style={{ fontSize: "0.73rem", marginBottom: 4 }}>
                Decision Audit History
              </div>
              {relationship.decisions.slice(0, 3).map((d) => (
                <div
                  key={d.id}
                  style={{ fontSize: "0.74rem", padding: "4px 0", borderTop: "1px solid var(--border)" }}
                >
                  <strong>{d.decision}</strong> (prev: {d.previous_decision}) · {d.analyst_name} — {d.reason}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Confirmation Modal */}
        {confirmDialog && (
          <div className="modal-backdrop" onClick={() => setConfirmDialog(null)}>
            <div className="command-modal" style={{ padding: 20 }} onClick={(e) => e.stopPropagation()}>
              <h3 style={{ margin: "0 0 6px" }}>
                Confirm Analyst Decision: {confirmDialog.decision.toUpperCase()}
              </h3>
              <div className="muted" style={{ marginBottom: 12 }}>
                Recording this decision for {relationship.report_a_uid} ↔ {relationship.report_b_uid} will
                append an entry to the immutable audit log.
              </div>
              {error && <div className="alert-banner alert-error">{error}</div>}
              <input
                className="input"
                style={{ width: "100%", marginBottom: 8 }}
                placeholder="Required reason for decision..."
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <textarea
                className="textarea"
                rows={3}
                style={{ width: "100%", marginBottom: 12 }}
                placeholder="Optional investigator notes..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
              <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                <button className="btn btn-sm" onClick={() => setConfirmDialog(null)}>
                  Cancel
                </button>
                <button
                  className="btn btn-primary btn-sm"
                  disabled={submitting}
                  onClick={() => void handleConfirmDecision()}
                >
                  {submitting ? "Saving..." : "Submit Decision"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  // Fallback for non-relationship edge (contains_entity)
  if (selection.kind === "edge") {
    return (
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="card-title">
          {loadingRelationship ? "Loading Relationship..." : "Entity Evidence Connection"}
        </div>
        <span className="badge badge-neutral">{String(selection.data.edge_type || "")}</span>
        <div className="mono" style={{ fontWeight: 600 }}>{String(selection.data.label || "")}</div>
        {Boolean((selection.data.metadata as Record<string, unknown>)?.excerpt) && (
          <div style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, fontSize: "0.8rem" }}>
            {String((selection.data.metadata as Record<string, unknown>).excerpt)}
          </div>
        )}
      </div>
    );
  }

  // Node Inspector when a Report or Entity node is selected
  const meta = (selection.data.metadata as Record<string, unknown>) || {};
  const isReport = selection.data.node_type === "report";

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 11, fontSize: "0.81rem" }}>
      <div className="card-title" style={{ marginBottom: 0 }}>
        {isReport ? "Report Evidence Inspector" : "Entity Node Inspector"}
      </div>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        <span className="badge badge-blue">
          {String(selection.data.visual_type || selection.data.node_type || "").toUpperCase()}
        </span>
        <span className="badge badge-neutral">Connections: {String(selection.data.degree || 0)}</span>
        {Boolean(meta.dataset_classification) && (
          <span className="badge badge-amber">{String(meta.dataset_classification)}</span>
        )}
      </div>

      <div>
        <div className="muted">Full Original / Normalized Value</div>
        <div className="mono" style={{ fontWeight: 700, wordBreak: "break-all", marginTop: 2 }}>
          {String(meta.original_value || selection.data.fullLabel || selection.data.id)}
        </div>
        {Boolean(meta.normalized_value) && meta.normalized_value !== meta.original_value && (
          <div className="muted" style={{ marginTop: 2 }}>
            Normalized: <span className="mono">{String(meta.normalized_value)}</span>
          </div>
        )}
      </div>

      {Boolean(meta.extraction_method) && (
        <div>
          <span className="muted">Extraction Method:</span>{" "}
          <span className="mono">{String(meta.extraction_method)}</span>
        </div>
      )}

      {Boolean(meta.excerpt) && (
        <div style={{ padding: 9, background: "var(--bg-subtle)", borderRadius: 8 }}>
          <div className="muted" style={{ marginBottom: 3 }}>Supporting Excerpt</div>
          <div>{String(meta.excerpt)}</div>
        </div>
      )}

      {selection.connectedReports.length > 0 && (
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>
            Associated Reports ({selection.connectedReports.length})
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
            {selection.connectedReports.map((cr) => (
              <button
                key={cr.id}
                className="btn btn-sm"
                onClick={() => cr.reportId && onOpenReport(cr.reportId)}
              >
                {cr.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {selection.connectedEntities.length > 0 && (
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>
            Extracted Entities ({selection.connectedEntities.length})
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
            {selection.connectedEntities.slice(0, 10).map((ce) => (
              <span key={ce.id} className={`hl-${ce.visualType === "email_address" ? "email" : ce.visualType}`}>
                {ce.label}
              </span>
            ))}
          </div>
        </div>
      )}

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        <button
          className="btn btn-sm"
          onClick={() => onExpandNode(String(selection.data.id))}
        >
          Expand Neighborhood
        </button>
        {isReport && Boolean(meta.report_id) && (
          <button className="btn btn-primary btn-sm" onClick={() => onOpenReport(Number(meta.report_id))}>
            <ExternalLink size={13} /> Open Report
          </button>
        )}
        {!isReport && Boolean(meta.entity_id) && (
          <button className="btn btn-primary btn-sm" onClick={() => onOpenEntity(Number(meta.entity_id))}>
            <ExternalLink size={13} /> Open Entity
          </button>
        )}
      </div>
    </div>
  );
}
