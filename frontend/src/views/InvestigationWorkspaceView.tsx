import { useEffect, useState } from "react";
import { Briefcase } from "lucide-react";
import { api } from "../api";
import type { InvestigationCase, RelationshipRecord, TimelineItem } from "../types";

interface Props {
  selectedCaseId: number | null;
  onSelectCase: (id: number) => void;
  onOpenReport: (reportId: number) => void;
}

export function InvestigationWorkspaceView({ selectedCaseId, onSelectCase, onOpenReport }: Props) {
  const [cases, setCases] = useState<InvestigationCase[]>([]);
  const [rels, setRels] = useState<RelationshipRecord[]>([]);
  const [timeline, setTimeline] = useState<TimelineItem[]>([]);

  useEffect(() => {
    void Promise.all([api.listCases(), api.listCorrelations({}), api.timeline({})]).then(([c, r, t]) => {
      setCases(c.items);
      setRels(r.items);
      setTimeline(t.items);
      if (!selectedCaseId && c.items.length > 0) onSelectCase(c.items[0].id);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activeCase = cases.find((c) => c.id === selectedCaseId) || null;
  const caseRels = activeCase
    ? rels.filter(
        (r) => activeCase.report_ids.includes(r.report_a_id) || activeCase.report_ids.includes(r.report_b_id)
      )
    : [];
  const caseEvents = activeCase
    ? timeline.filter((ev) => ev.report_id && activeCase.report_ids.includes(ev.report_id))
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Investigation Workspace</h1>
          <div className="page-sub">
            Unified investigator workbench combining case reports, relationships, timeline, and analyst notes
          </div>
        </div>
        <select
          className="select"
          value={selectedCaseId || ""}
          onChange={(e) => onSelectCase(Number(e.target.value))}
        >
          {cases.length === 0 && <option value="">No cases available</option>}
          {cases.map((c) => (
            <option key={c.id} value={c.id}>
              {c.case_uid}: {c.title}
            </option>
          ))}
        </select>
      </div>

      {!activeCase ? (
        <div className="card">
          <div className="muted">Create an investigation case in Investigation Cases to launch the workspace.</div>
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 360px", gap: 16, alignItems: "start" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <div className="card-title">
                  <Briefcase size={16} color="#3b82f6" /> {activeCase.case_uid}: {activeCase.title}
                </div>
                <span className="badge badge-blue">{activeCase.status}</span>
              </div>
              <div className="muted" style={{ marginTop: 4 }}>{activeCase.description}</div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 10 }}>
                {activeCase.report_ids.map((rid) => (
                  <button key={rid} className="btn btn-sm" onClick={() => onOpenReport(rid)}>
                    Inspect Report #{rid}
                  </button>
                ))}
              </div>
            </div>

            <div className="card">
              <div className="card-title">Related &amp; Candidate Relationships ({caseRels.length})</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                {caseRels.map((r) => (
                  <div key={r.id} style={{ padding: 10, background: "var(--bg-subtle)", borderRadius: 8 }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong className="mono">{r.report_a_uid} ↔ {r.report_b_uid}</strong>
                      <span className="badge badge-cyan">{r.status} · {r.overall_score.toFixed(3)}</span>
                    </div>
                    <div className="muted" style={{ marginTop: 4 }}>{r.explanation_text}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="card">
              <div className="card-title">Case Timeline ({caseEvents.length})</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8, maxHeight: 300, overflowY: "auto" }}>
                {caseEvents.map((ev) => (
                  <div key={ev.id} style={{ borderLeft: "2px solid var(--accent)", paddingLeft: 8, fontSize: "0.78rem" }}>
                    <div><strong>{ev.title}</strong></div>
                    <div className="muted">{new Date(ev.event_timestamp).toLocaleString()} ({ev.date_source})</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <div className="card-title">Analyst Notes ({activeCase.notes.length})</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
                {activeCase.notes.map((n, i) => (
                  <div key={i} style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, fontSize: "0.79rem" }}>
                    <strong>{n.author}</strong>: {n.note}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
