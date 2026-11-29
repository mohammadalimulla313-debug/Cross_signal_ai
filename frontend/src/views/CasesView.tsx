import { useEffect, useState } from "react";
import { Briefcase, Download, Plus } from "lucide-react";
import { api, downloadAuthenticatedFile } from "../api";
import type { InvestigationCase } from "../types";

interface Props {
  selectedCaseId: number | null;
  onSelectCase: (id: number) => void;
  onOpenReport: (reportId: number) => void;
  onDataChanged: () => void;
}

const CASE_STATUSES = [
  "Open",
  "Under Investigation",
  "Pending Review",
  "Confirmed Links",
  "Closed",
];

export function CasesView({ selectedCaseId, onSelectCase, onOpenReport, onDataChanged }: Props) {
  const [cases, setCases] = useState<InvestigationCase[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [reportIdsInput, setReportIdsInput] = useState("");
  const [noteInput, setNoteInput] = useState("");
  const [addRepInput, setAddRepInput] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    const res = await api.listCases();
    setCases(res.items);
    if (!selectedCaseId && res.items.length > 0) {
      onSelectCase(res.items[0].id);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const activeCase = cases.find((c) => c.id === selectedCaseId) || null;

  const handleCreate = async () => {
    if (title.trim().length < 3) return;
    setError("");
    try {
      const rids = reportIdsInput
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => !Number.isNaN(n) && n > 0);
      const created = await api.createCase({
        title: title.trim(),
        description,
        lead_analyst: "Lead Investigator",
        report_ids: rids,
        cluster_ids: [],
      });
      setTitle("");
      setDescription("");
      setReportIdsInput("");
      onSelectCase(created.id);
      await load();
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create case");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Investigation Case Management</h1>
          <div className="page-sub">
            Organize reports, link clusters, record analyst notes, and export case-scoped PDFs
          </div>
        </div>
      </div>

      {error && <div className="alert-banner alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title">
          <Briefcase size={16} color="#3b82f6" /> Open New Investigation Case
        </div>
        <div className="controls-row" style={{ marginTop: 8, marginBottom: 0 }}>
          <input className="input" placeholder="Case title..." value={title} onChange={(e) => setTitle(e.target.value)} />
          <input className="input" placeholder="Summary / scope..." value={description} onChange={(e) => setDescription(e.target.value)} />
          <input className="input" placeholder="Report IDs (e.g. 61,62,63)" value={reportIdsInput} onChange={(e) => setReportIdsInput(e.target.value)} />
          <button className="btn btn-primary btn-sm" onClick={() => void handleCreate()}>
            <Plus size={14} /> Create Case
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Investigation Cases ({cases.length})</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
            {cases.map((c) => (
              <div
                key={c.id}
                onClick={() => onSelectCase(c.id)}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  border: `1px solid ${c.id === selectedCaseId ? "var(--accent)" : "var(--border)"}`,
                  background: c.id === selectedCaseId ? "rgba(59,130,246,0.1)" : "var(--bg-subtle)",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong className="mono">{c.case_uid}</strong>
                  <span className="badge badge-blue">{c.status}</span>
                </div>
                <div style={{ fontWeight: 600, marginTop: 4 }}>{c.title}</div>
                <div className="muted">
                  {c.report_ids.length} reports · {c.notes.length} notes
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          {!activeCase ? (
            <div className="muted">Select or create an investigation case.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
                    {activeCase.case_uid}: {activeCase.title}
                  </h2>
                  <div className="muted">{activeCase.description || "No description"}</div>
                </div>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() =>
                    void downloadAuthenticatedFile(
                      `/exports/case/${activeCase.id}/pdf`,
                      `${activeCase.case_uid}_report.pdf`
                    ).catch((e) => setError(e instanceof Error ? e.message : "PDF export failed"))
                  }
                >
                  <Download size={14} /> Export PDF
                </button>
              </div>

              <div className="controls-row">
                <span className="muted">Status:</span>
                <select
                  className="select"
                  value={activeCase.status}
                  onChange={(e) =>
                    void api.updateCaseStatus(activeCase.id, e.target.value).then(() => {
                      void load();
                      onDataChanged();
                    })
                  }
                >
                  {CASE_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>
                  Attached Reports ({activeCase.report_ids.length})
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 8 }}>
                  {activeCase.report_ids.map((rid) => (
                    <button key={rid} className="btn btn-sm" onClick={() => onOpenReport(rid)}>
                      Report #{rid}
                    </button>
                  ))}
                </div>
                <div className="controls-row" style={{ marginBottom: 0 }}>
                  <input
                    className="input"
                    placeholder="Add Report IDs (e.g. 64,65)"
                    value={addRepInput}
                    onChange={(e) => setAddRepInput(e.target.value)}
                  />
                  <button
                    className="btn btn-sm"
                    onClick={() => {
                      const ids = addRepInput
                        .split(",")
                        .map((s) => Number(s.trim()))
                        .filter((n) => !Number.isNaN(n) && n > 0);
                      if (ids.length > 0) {
                        void api.addCaseReports(activeCase.id, ids).then(() => {
                          setAddRepInput("");
                          void load();
                        });
                      }
                    }}
                  >
                    Attach Reports
                  </button>
                </div>
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>Analyst Case Notes</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 8 }}>
                  {activeCase.notes.map((n, i) => (
                    <div key={i} style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, fontSize: "0.81rem" }}>
                      <strong>{n.author}</strong>{" "}
                      <span className="muted">({new Date(n.created_at).toLocaleString()})</span>
                      <div style={{ marginTop: 2 }}>{n.note}</div>
                    </div>
                  ))}
                </div>
                <div className="controls-row" style={{ marginBottom: 0 }}>
                  <input
                    className="input"
                    style={{ flex: 1 }}
                    placeholder="Add investigation note..."
                    value={noteInput}
                    onChange={(e) => setNoteInput(e.target.value)}
                  />
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => {
                      if (noteInput.trim().length >= 2) {
                        void api
                          .addCaseNote(activeCase.id, "Lead Investigator", noteInput.trim())
                          .then(() => {
                            setNoteInput("");
                            void load();
                          });
                      }
                    }}
                  >
                    Save Note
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
