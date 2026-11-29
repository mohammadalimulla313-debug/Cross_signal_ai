import { useEffect, useMemo, useState } from "react";
import { RefreshCw, Search } from "lucide-react";
import { api } from "../api";
import { HelpTooltip } from "../components/HelpTooltip";
import type { ExtractedEntity, RelationshipRecord, ReportDetail, ReportSummary } from "../types";

interface Props {
  selectedReportId: number | null;
  initialChannelFilter?: string;
  onSelectReport: (id: number) => void;
  onOpenEntity: (entityId: number) => void;
}

type ReportTab = "overview" | "content" | "entities" | "classification" | "relationships" | "history";

export function ReportAnalysisView({
  selectedReportId,
  initialChannelFilter = "all",
  onSelectReport,
  onOpenEntity,
}: Props) {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [detail, setDetail] = useState<ReportDetail | null>(null);
  const [rels, setRels] = useState<RelationshipRecord[]>([]);
  const [tab, setTab] = useState<ReportTab>("overview");
  const [channel, setChannel] = useState(initialChannelFilter);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setChannel(initialChannelFilter);
  }, [initialChannelFilter]);

  const loadList = async () => {
    const res = await api.listReports({ channel, search: search.trim() || undefined, limit: 40 });
    setReports(res.items);
    if (!selectedReportId && res.items.length > 0) {
      onSelectReport(res.items[0].id);
    }
  };

  useEffect(() => {
    void loadList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channel]);

  useEffect(() => {
    if (!selectedReportId) return;
    setLoading(true);
    Promise.all([api.getReport(selectedReportId), api.listCorrelations({})])
      .then(([rep, corr]) => {
        setDetail(rep);
        setRels(corr.items.filter((r) => r.report_a_id === rep.id || r.report_b_id === rep.id));
      })
      .finally(() => setLoading(false));
  }, [selectedReportId]);

  const highlightedSegments = useMemo(() => {
    if (!detail) return [];
    const text = detail.original_content;
    const sorted = [...detail.entities].sort(
      (a, b) => a.start_offset - b.start_offset || (a.entity_type === "domain" ? 1 : -1)
    );
    const spans: ExtractedEntity[] = [];
    let cursor = 0;
    for (const ent of sorted) {
      if (ent.start_offset >= cursor && ent.end_offset > ent.start_offset && ent.end_offset <= text.length) {
        spans.push(ent);
        cursor = ent.end_offset;
      }
    }
    const parts: { text: string; entity?: ExtractedEntity }[] = [];
    let pos = 0;
    for (const sp of spans) {
      if (sp.start_offset > pos) parts.push({ text: text.slice(pos, sp.start_offset) });
      parts.push({ text: text.slice(sp.start_offset, sp.end_offset), entity: sp });
      pos = sp.end_offset;
    }
    if (pos < text.length) parts.push({ text: text.slice(pos) });
    return parts;
  }, [detail]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Reports &amp; Analysis Results</h1>
          <div className="page-sub">
            Simplified report inspection with progressive disclosure tabs and inline entity provenance
          </div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "310px 1fr", gap: 16, alignItems: "start" }}>
        <div className="card">
          <div className="controls-row">
            <select className="select" style={{ flex: 1 }} value={channel} onChange={(e) => setChannel(e.target.value)}>
              <option value="all">All Channels</option>
              <option value="email">Email</option>
              <option value="sms">SMS</option>
              <option value="call_transcript">Call Transcript</option>
            </select>
          </div>
          <form
            className="controls-row"
            onSubmit={(e) => {
              e.preventDefault();
              void loadList();
            }}
          >
            <input className="input" style={{ flex: 1 }} placeholder="Search UID or text..." value={search} onChange={(e) => setSearch(e.target.value)} />
            <button className="btn btn-sm btn-primary" type="submit">
              <Search size={13} />
            </button>
          </form>

          <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 540, overflowY: "auto" }}>
            {reports.map((r) => (
              <div
                key={r.id}
                onClick={() => onSelectReport(r.id)}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  border: `1px solid ${r.id === selectedReportId ? "var(--accent)" : "var(--border)"}`,
                  background: r.id === selectedReportId ? "rgba(59,130,246,0.1)" : "var(--bg-subtle)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong className="mono">{r.report_uid}</strong>
                  <span className="badge badge-cyan">{r.channel}</span>
                </div>
                <div className="muted" style={{ marginTop: 3 }}>{r.excerpt.slice(0, 72)}...</div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          {!detail ? (
            <div className="muted">{loading ? "Loading report..." : "Select a report from the left list."}</div>
          ) : (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.08rem" }}>
                    {detail.report_uid} · {detail.filename}
                  </h2>
                  <div className="muted" style={{ marginTop: 3 }}>
                    Channel: <strong>{detail.channel}</strong> · Status: <strong>{detail.processing_status}</strong> · Dataset:{" "}
                    <strong>{detail.dataset_classification}</strong>
                  </div>
                </div>
                <button
                  className="btn btn-sm"
                  onClick={() => void api.reanalyzeReport(detail.id).then(setDetail)}
                >
                  <RefreshCw size={13} /> Re-run Analysis
                </button>
              </div>

              {/* 6-Tab Navigation */}
              <div className="controls-row" style={{ borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
                {(
                  [
                    ["overview", "Overview"],
                    ["content", "Original Content"],
                    ["entities", `Entities (${detail.entities.length})`],
                    ["classification", "Classification"],
                    ["relationships", `Relationships (${rels.length})`],
                    ["history", "History"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    className={`btn btn-sm ${tab === id ? "btn-primary" : ""}`}
                    onClick={() => setTab(id)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {tab === "overview" && (
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <span className={`badge ${detail.classification_label === "suspicious" ? "badge-red" : "badge-green"}`}>
                      Verdict: {detail.classification_label || "Unscored"}
                    </span>
                    <span className="badge badge-blue">Entities: {detail.entities.length}</span>
                    <span className="badge badge-amber">Candidate Links: {rels.length}</span>
                  </div>
                  <div className="card" style={{ background: "var(--bg-subtle)", padding: 12 }}>
                    <div className="muted" style={{ marginBottom: 4 }}>Summary Excerpt</div>
                    <div>{detail.original_content.slice(0, 320)}</div>
                  </div>
                  <details>
                    <summary style={{ cursor: "pointer", fontSize: "0.84rem", color: "var(--accent)" }}>
                      Show Advanced Source Metadata
                    </summary>
                    <pre className="mono" style={{ marginTop: 8, background: "var(--bg-subtle)", padding: 10, borderRadius: 8 }}>
                      {JSON.stringify(detail.metadata, null, 2)}
                    </pre>
                  </details>
                </div>
              )}

              {tab === "content" && (
                <div
                  style={{
                    background: "var(--bg-subtle)",
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    padding: 14,
                    lineHeight: 1.7,
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {highlightedSegments.map((seg, i) =>
                    seg.entity ? (
                      <span
                        key={`${seg.entity.id}-${i}`}
                        className={`hl-${seg.entity.entity_type}`}
                        title={`${seg.entity.entity_type} → ${seg.entity.normalized_value}`}
                        onClick={() => onOpenEntity(seg.entity!.entity_id)}
                      >
                        {seg.text}
                      </span>
                    ) : (
                      <span key={i}>{seg.text}</span>
                    )
                  )}
                </div>
              )}

              {tab === "entities" && (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Type</th>
                        <th>Original</th>
                        <th>Normalized</th>
                        <th>Method</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.entities.map((ent) => (
                        <tr key={ent.id}>
                          <td><span className={`hl-${ent.entity_type}`}>{ent.entity_type}</span></td>
                          <td className="mono">{ent.original_value}</td>
                          <td className="mono">{ent.normalized_value}</td>
                          <td>{ent.extraction_method}</td>
                          <td>
                            <button className="btn btn-sm" onClick={() => onOpenEntity(ent.entity_id)}>
                              Explore
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {tab === "classification" && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div>
                    <strong>Predicted Category:</strong> {detail.classification_label || "Unscored"}
                    <HelpTooltip text="Independent TF-IDF + Logistic Regression verdict on this single message; never implies cross-report linkage." />
                  </div>
                  <div>
                    <strong>Confidence:</strong>{" "}
                    <span className="mono">{detail.classification_probability?.toFixed(4) ?? "N/A"}</span>
                  </div>
                  <div className="muted">{detail.classification_explanation?.explanation || "No explanation available."}</div>
                </div>
              )}

              {tab === "relationships" && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {rels.length === 0 ? (
                    <div className="muted">No candidate or confirmed relationships linked to this report yet.</div>
                  ) : (
                    rels.map((r) => (
                      <div key={r.id} style={{ padding: 10, background: "var(--bg-subtle)", borderRadius: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <strong className="mono">{r.report_a_uid} ↔ {r.report_b_uid}</strong>
                          <span className="badge badge-blue">{r.status} ({r.overall_score.toFixed(3)})</span>
                        </div>
                        <div className="muted" style={{ marginTop: 4 }}>{r.explanation_text}</div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {tab === "history" && (
                <div className="muted">
                  Uploaded: {new Date(detail.upload_timestamp).toLocaleString()} · Report Timestamp:{" "}
                  {detail.report_timestamp ? new Date(detail.report_timestamp).toLocaleString() : "Not supplied"} ·
                  Model Version: {detail.classifier_model_version || "None"}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
