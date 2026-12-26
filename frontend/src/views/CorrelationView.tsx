import { useEffect, useState, type ReactNode } from "react";
import { Check, ChevronDown, ChevronUp, ExternalLink, HelpCircle, Play, X } from "lucide-react";
import { api } from "../api";
import { HelpTooltip } from "../components/HelpTooltip";
import "./CorrelationView.css";
import type { NavSection, RelationshipRecord } from "../types";

interface Props {
  onOpenReport: (id: number) => void;
  onDataChanged: () => void;
  onNavigate: (section: NavSection) => void;
}

function statusLabel(status: string) {
  if (status === "candidate") return "Machine suggested · unreviewed";
  if (status === "needs_review") return "Needs review";
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function HighlightedExcerpt({ text, indicators }: { text: string; indicators: string[] }) {
  const terms = [...new Set(indicators.filter((value) => value && text.includes(value)))];
  if (!terms.length) return <>{text || "No report excerpt available."}</>;
  const parts: ReactNode[] = [];
  let remaining = text;
  let index = 0;
  while (remaining) {
    const matches = terms
      .map((value) => ({ value, at: remaining.indexOf(value) }))
      .filter((match) => match.at >= 0)
      .sort((a, b) => a.at - b.at || b.value.length - a.value.length);
    if (!matches.length) {
      parts.push(remaining);
      break;
    }
    const next = matches[0];
    if (next.at > 0) parts.push(remaining.slice(0, next.at));
    parts.push(<mark key={`${next.at}-${index++}`}>{next.value}</mark>);
    remaining = remaining.slice(next.at + next.value.length);
  }
  return <>{parts}</>;
}

function ReportComparisonCard({
  uid,
  reportId,
  channel,
  excerpt,
  indicators,
  onOpenReport,
}: {
  uid: string;
  reportId: number;
  channel: string;
  excerpt: string;
  indicators: string[];
  onOpenReport: (id: number) => void;
}) {
  return (
    <article className="tc-report-card">
      <div className="tc-report-head">
        <span className="tc-channel">{channel}</span>
        <button type="button" className="tc-open-report" onClick={() => onOpenReport(reportId)}>
          Open report <ExternalLink size={12} />
        </button>
      </div>
      <h3>{uid}</h3>
      <p><HighlightedExcerpt text={excerpt} indicators={indicators} /></p>
    </article>
  );
}

export function CorrelationView({ onOpenReport, onDataChanged, onNavigate }: Props) {
  const [items, setItems] = useState<RelationshipRecord[]>([]);
  const [selected, setSelected] = useState<RelationshipRecord | null>(null);
  const [expandedEvidence, setExpandedEvidence] = useState(false);
  const [statusFilter, setStatusFilter] = useState("all");
  const [tierFilter, setTierFilter] = useState("all");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [analystName, setAnalystName] = useState("Lead Investigator");
  const [feedback, setFeedback] = useState("");
  const [feedbackTone, setFeedbackTone] = useState<"success" | "error">("success");

  const load = async () => {
    setLoading(true);
    setListError("");
    try {
      const response = await api.listCorrelations({ status: statusFilter, priority_tier: tierFilter });
      setItems(response.items);
      setSelected((current) => response.items.find((item) => item.id === current?.id) || response.items[0] || null);
    } catch (error) {
      setListError(error instanceof Error ? error.message : "Failed to load report correlations.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // Filters intentionally control list refreshes; selection changes do not refetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, tierFilter]);

  const handleRun = async () => {
    setRunning(true);
    setFeedback("");
    try {
      const response = await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      setFeedback(`Evaluated ${response.pairs_evaluated} pairs; saved ${response.relationships_saved} candidate relationships.`);
      setFeedbackTone("success");
      await load();
      onDataChanged();
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "Correlation run failed.");
      setFeedbackTone("error");
    } finally {
      setRunning(false);
    }
  };

  const handleDecision = async (decision: "confirmed" | "rejected" | "needs_review") => {
    if (!selected || reason.trim().length < 3) {
      setFeedback("Please enter a short reason (minimum 3 characters) before recording your decision.");
      setFeedbackTone("error");
      return;
    }
    setDecisionBusy(true);
    setFeedback("");
    try {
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
      setFeedbackTone("success");
      await load();
      onDataChanged();
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : "Could not save the analyst decision.");
      setFeedbackTone("error");
    } finally {
      setDecisionBusy(false);
    }
  };

  const sharedIndicators = selected?.evidence_items
    .filter((evidence) => evidence.evidence_type === "shared_entity")
    .map((evidence) => evidence.indicator_value) ?? [];
  const selectedIsCurrent = selected ? items.find((item) => item.id === selected.id) ?? selected : null;

  return (
    <div className="threat-correlation">
      <div className="tc-breadcrumb">
        <span>Workspace <i>/</i> <strong>Threat Correlation</strong></span>
        <div className="tc-tabs" role="group" aria-label="Threat Correlation views">
          <button type="button" className="active" aria-current="page" onClick={() => onNavigate("correlation")}>Correlations</button>
          <button type="button" onClick={() => onNavigate("graph")}>Evidence Graph</button>
          <button type="button" onClick={() => onNavigate("timeline")}>Timeline</button>
        </div>
      </div>

      <section className="tc-hero">
        <div>
          <div className="tc-kicker">04 / RELATIONSHIP INTELLIGENCE</div>
          <h1>Threat <span>Correlation.</span></h1>
          <p>Find out which reports are connected, and why.</p>
        </div>
        <div className="tc-hero-actions">
          <button type="button" className="tc-graph-link" onClick={() => onNavigate("graph")}>
            View Evidence Graph <ExternalLink size={14} />
          </button>
          <button type="button" className="tc-run" onClick={() => void handleRun()} disabled={running || loading}>
            <Play size={14} /> {running ? "Correlating…" : "Run Correlation"}
          </button>
        </div>
      </section>

      {feedback && <div className={`tc-feedback ${feedbackTone}`} role={feedbackTone === "error" ? "alert" : "status"}>{feedback}</div>}

      <section className="tc-filters" aria-label="Filter report pairs">
        <div className="tc-filter-group">
          <label className="tc-filter-field">
            <span>Review status</span>
            <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="all">All review statuses</option>
              <option value="candidate">Machine suggested</option>
              <option value="confirmed">Confirmed</option>
              <option value="needs_review">Needs review</option>
              <option value="rejected">Rejected</option>
            </select>
          </label>
          <label className="tc-filter-field">
            <span>Priority</span>
            <select value={tierFilter} onChange={(event) => setTierFilter(event.target.value)}>
              <option value="all">All priority levels</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
          </label>
        </div>
        <span className="tc-filter-hint">Filter report pairs</span>
      </section>

      {listError && <div className="tc-list-error" role="alert"><span>{listError}</span><button type="button" onClick={() => void load()}>Retry</button></div>}

      <div className="tc-workspace">
        <section className="tc-panel tc-pair-panel">
          <div className="tc-panel-head">
            <div><h2>Related reports</h2><p>Choose a pair to compare.</p></div>
            <span className="tc-count">{loading ? "Loading…" : `${items.length} pairs`}</span>
          </div>
          <div className="tc-pairs">
            {loading && items.length === 0 && <div className="tc-pair-state">Loading report pairs…</div>}
            {!loading && !listError && items.length === 0 && <div className="tc-pair-state">No report pairs match these filters.</div>}
            {items.map((relationship) => (
              <button
                type="button"
                key={relationship.id}
                className={`tc-pair${selected?.id === relationship.id ? " selected" : ""}`}
                aria-pressed={selected?.id === relationship.id}
                onClick={() => { setSelected(relationship); setExpandedEvidence(false); setFeedback(""); }}
              >
                <span className="tc-pair-title">
                  <span className="tc-simple-pair">{relationship.report_a_channel} + {relationship.report_b_channel}</span>
                  <span className="tc-score">{relationship.overall_score.toFixed(2)}</span>
                </span>
                <span className="tc-pair-bottom">
                  <span className="tc-ids">{relationship.report_a_uid} ↔ {relationship.report_b_uid}</span>
                  <span className={`tc-priority ${relationship.priority_tier}`}>{relationship.priority_tier} priority</span>
                </span>
                <span className={`tc-status ${relationship.status}`}>{statusLabel(relationship.status)}</span>
              </button>
            ))}
          </div>
          <div className="tc-table-foot">Correlation scores are heuristic prioritisation aids, not fraud probabilities.</div>
        </section>

        <section className="tc-panel tc-detail-panel" aria-live="polite">
          {!selectedIsCurrent ? (
            <div className="tc-empty">{loading ? "Loading correlation details…" : "Select a pair to review."}</div>
          ) : (
            <div className="tc-detail">
              <div className="tc-detail-top">
                <div>
                  <div className="tc-small-kicker">SELECTED RELATIONSHIP · #{selectedIsCurrent.id}</div>
                  <h2>{selectedIsCurrent.report_a_channel} + {selectedIsCurrent.report_b_channel}</h2>
                  <p className="tc-pair-label">{selectedIsCurrent.report_a_uid} ↔ {selectedIsCurrent.report_b_uid}</p>
                </div>
                <span className={`tc-status ${selectedIsCurrent.status}`}>{statusLabel(selectedIsCurrent.status)}</span>
              </div>

              <div className="tc-scorebar">
                <div>
                  <strong>Relationship score <HelpTooltip text="Heuristic prioritisation score (0–1). Higher score means more corroborating evidence; it is not proof of a shared attacker." /></strong>
                  <div className="tc-meter"><i style={{ width: `${Math.max(0, Math.min(100, selectedIsCurrent.overall_score * 100))}%` }} /></div>
                  <small>Heuristic score · not a fraud probability</small>
                </div>
                <span className="tc-score-value">{selectedIsCurrent.overall_score.toFixed(3)}</span>
                <span className={`tc-priority ${selectedIsCurrent.priority_tier}`}>{selectedIsCurrent.priority_tier} priority</span>
              </div>

              <section className="tc-evidence-summary">
                <h3>Why are these reports connected?</h3>
                <p>Shared indicators and scoring signals returned by the correlation service.</p>
                {sharedIndicators.length ? (
                  <div className="tc-signals">{sharedIndicators.map((indicator, index) => <span className="tc-signal" key={`${indicator}-${index}`}>{indicator}</span>)}</div>
                ) : <div className="tc-no-shared">No shared entity indicators were returned for this pair.</div>}
              </section>

              <h3 className="tc-compare-heading">Compare reports</h3>
              <div className="tc-compare">
                <ReportComparisonCard
                  uid={selectedIsCurrent.report_a_uid}
                  reportId={selectedIsCurrent.report_a_id}
                  channel={selectedIsCurrent.report_a_channel}
                  excerpt={selectedIsCurrent.report_a_excerpt}
                  indicators={sharedIndicators}
                  onOpenReport={onOpenReport}
                />
                <ReportComparisonCard
                  uid={selectedIsCurrent.report_b_uid}
                  reportId={selectedIsCurrent.report_b_id}
                  channel={selectedIsCurrent.report_b_channel}
                  excerpt={selectedIsCurrent.report_b_excerpt}
                  indicators={sharedIndicators}
                  onOpenReport={onOpenReport}
                />
              </div>

              <section className="tc-expanded-wrap">
                <button type="button" className="tc-expand" aria-expanded={expandedEvidence} onClick={() => setExpandedEvidence((open) => !open)}>
                  <span>{expandedEvidence ? <ChevronUp size={15} /> : <ChevronDown size={15} />} {expandedEvidence ? "Hide detailed evidence" : "View detailed evidence"}</span>
                  <span>Scoring breakdown</span>
                </button>
                {expandedEvidence && (
                  <div className="tc-expanded">
                    <div className="tc-factor-grid">
                      {[
                        { label: "Exact match", value: selectedIsCurrent.exact_entity_score },
                        { label: "Rarity", value: selectedIsCurrent.rarity_score },
                        { label: "Semantic", value: selectedIsCurrent.semantic_score },
                        { label: "Temporal", value: selectedIsCurrent.temporal_score },
                        { label: "Threat intel", value: selectedIsCurrent.threat_intel_score },
                      ].map((factor) => (
                        <div className="tc-factor" key={factor.label}><span>{factor.label}</span><strong>{factor.value.toFixed(3)}</strong></div>
                      ))}
                    </div>
                    <p className="tc-explanation">{selectedIsCurrent.explanation_text || "No scoring explanation was returned."}</p>
                    {selectedIsCurrent.evidence_items.length > 0 && (
                      <div className="tc-evidence-items">
                        <h4>Evidence contributions</h4>
                        {selectedIsCurrent.evidence_items.map((evidence) => (
                          <article className="tc-evidence-item" key={evidence.id}>
                            <div><strong>{evidence.evidence_type.replaceAll("_", " ")}</strong><span>{evidence.indicator_value || "Indicator unavailable"}</span></div>
                            <p>Weight {evidence.weight_contribution.toFixed(3)} · rarity {evidence.rarity_weight.toFixed(3)}</p>
                            {Object.keys(evidence.details).length > 0 && <pre>{JSON.stringify(evidence.details, null, 2)}</pre>}
                          </article>
                        ))}
                      </div>
                    )}
                    {selectedIsCurrent.counter_evidence.length > 0 && <p className="tc-caution"><strong>Counter-evidence:</strong> {selectedIsCurrent.counter_evidence.join(" · ")}</p>}
                    {selectedIsCurrent.missing_evidence.length > 0 && <p className="tc-missing"><strong>Missing evidence:</strong> {selectedIsCurrent.missing_evidence.join(" · ")}</p>}
                    {!selectedIsCurrent.counter_evidence.length && !selectedIsCurrent.missing_evidence.length && <p className="tc-detail-note">No counter-evidence or missing-evidence notes were returned.</p>}
                    <p className="tc-detail-note">A heuristic score is not a fraud probability. Machine-suggested links remain unconfirmed until reviewed.</p>
                  </div>
                )}
              </section>

              <section className="tc-review">
                <div className="tc-review-title"><h3>Analyst decision</h3><span>Reason required</span></div>
                <div className="tc-review-fields">
                  <label><span>Analyst</span><input value={analystName} onChange={(event) => setAnalystName(event.target.value)} placeholder="Analyst name" /></label>
                  <label><span>Decision reason</span><input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Reason for decision (minimum 3 characters)" /></label>
                </div>
                <label className="tc-notes"><span>Optional notes</span><textarea rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Additional review notes…" /></label>
                <div className="tc-review-actions">
                  <button type="button" className="confirm" disabled={decisionBusy} onClick={() => void handleDecision("confirmed")}><Check size={14} /> Confirm</button>
                  <button type="button" className="needs-review" disabled={decisionBusy} onClick={() => void handleDecision("needs_review")}><HelpCircle size={14} /> Needs review</button>
                  <button type="button" className="reject" disabled={decisionBusy} onClick={() => void handleDecision("rejected")}><X size={14} /> Reject</button>
                </div>
              </section>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
