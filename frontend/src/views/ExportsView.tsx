import { useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { api, downloadAuthenticatedFile } from "../api";
import type { InvestigationCase } from "../types";

const PDF_SECTIONS = [
  { id: "summary", label: "Executive & Investigation Summary" },
  { id: "reports", label: "Reports Analysed" },
  { id: "entities", label: "Extracted Entities" },
  { id: "classification", label: "Classification Results" },
  { id: "relationships", label: "Candidate Relationships & Counter-Evidence" },
  { id: "graph", label: "Evidence Graph Summary" },
  { id: "timeline", label: "Incident Timeline" },
  { id: "decisions", label: "Analyst Decisions" },
  { id: "limitations", label: "Limitations & Disclaimer" },
];

export function ExportsView() {
  const [cases, setCases] = useState<InvestigationCase[]>([]);
  const [selectedSections, setSelectedSections] = useState<string[]>(PDF_SECTIONS.map((s) => s.id));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void api.listCases().then((res) => setCases(res.items));
  }, []);

  const handleDownload = async (path: string, filename: string) => {
    setBusy(true);
    setError("");
    try {
      await downloadAuthenticatedFile(path, filename);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Reports &amp; Custom Export Builder</h1>
          <div className="page-sub">
            Authenticated case-scoped PDF reports and structured CSV exports
          </div>
        </div>
      </div>

      {error && <div className="alert-banner alert-error">{error}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-title">
            <FileSpreadsheet size={17} color="#22c55e" /> Structured CSV Exports
          </div>
          <div className="muted" style={{ marginBottom: 12 }}>
            Authenticated exports preserving normalized values and provenance
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {[
              ["/exports/reports/csv", "crosssignal_reports.csv", "Reports CSV"],
              ["/exports/entities/csv", "crosssignal_entities.csv", "Entities CSV"],
              ["/exports/relationships/csv", "crosssignal_relationships.csv", "Relationships CSV"],
              ["/exports/clusters/csv", "crosssignal_clusters.csv", "Incident Clusters CSV"],
              ["/exports/timeline/csv", "crosssignal_timeline.csv", "Timeline Events CSV"],
              ["/exports/cases/csv", "crosssignal_cases.csv", "Investigation Cases CSV"],
            ].map(([path, fname, label]) => (
              <button
                key={path}
                className="btn"
                disabled={busy}
                onClick={() => void handleDownload(path, fname)}
              >
                <Download size={14} /> Download {label}
              </button>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-title">
            <FileText size={17} color="#3b82f6" /> Custom Case PDF Builder
          </div>
          <div className="muted" style={{ marginBottom: 10 }}>
            Select sections to include in exported case investigation PDF
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, marginBottom: 14 }}>
            {PDF_SECTIONS.map((sec) => {
              const checked = selectedSections.includes(sec.id);
              return (
                <label key={sec.id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.79rem" }}>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() =>
                      setSelectedSections((prev) =>
                        prev.includes(sec.id) ? prev.filter((x) => x !== sec.id) : [...prev, sec.id]
                      )
                    }
                  />
                  {sec.label}
                </label>
              );
            })}
          </div>

          {cases.length === 0 ? (
            <div className="muted">No investigation cases created yet.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {cases.map((c) => (
                <div
                  key={c.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: 10,
                    background: "var(--bg-subtle)",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                  }}
                >
                  <div>
                    <strong className="mono">{c.case_uid}</strong> · {c.title}
                    <div className="muted">Status: {c.status} · {c.report_ids.length} reports</div>
                  </div>
                  <button
                    className="btn btn-primary btn-sm"
                    disabled={busy || selectedSections.length === 0}
                    onClick={() =>
                      void handleDownload(
                        `/exports/case/${c.id}/pdf?sections=${encodeURIComponent(selectedSections.join(","))}`,
                        `${c.case_uid}_report.pdf`
                      )
                    }
                  >
                    <Download size={14} /> Export PDF
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
