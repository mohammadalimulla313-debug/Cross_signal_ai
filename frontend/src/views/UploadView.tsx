import { useState } from "react";
import { Briefcase, CheckCircle2, FileUp, GitBranch, Play, ShieldAlert } from "lucide-react";
import { api } from "../api";
import type { NavSection, RelationshipRecord, ReportDetail } from "../types";

interface Props {
  onReportUploaded: (reportId: number) => void;
  onDataChanged: () => void;
  onOpenEntity: (entityId: number) => void;
  onNavigate: (sec: NavSection) => void;
}

const STEPS = [
  "1. Upload Report",
  "2. Validate & Preview",
  "3. Run Analysis",
  "4. View Results",
  "5. Inspect Entities",
  "6. Review Relationships",
  "7. Create Case",
];

const ALLOWED_EXTS = [".eml", ".txt", ".csv"];
const MAX_BYTES = 5 * 1024 * 1024;

export function UploadView({ onDataChanged, onOpenEntity, onNavigate }: Props) {
  const [step, setStep] = useState(0);
  const [channel, setChannel] = useState<"email" | "sms" | "call_transcript">("sms");
  const [datasetClass, setDatasetClass] = useState<"synthetic" | "public">("synthetic");
  const [files, setFiles] = useState<File[]>([]);
  const [directText, setDirectText] = useState("");
  const [previewText, setPreviewText] = useState("");
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [analyzedReport, setAnalyzedReport] = useState<ReportDetail | null>(null);
  const [relatedRels, setRelatedRels] = useState<RelationshipRecord[]>([]);
  const [caseTitle, setCaseTitle] = useState("");
  const [caseCreatedMsg, setCaseCreatedMsg] = useState("");

  const handleSelectFiles = async (incoming: FileList | null) => {
    if (!incoming || incoming.length === 0) return;
    setError("");
    const valid: File[] = [];
    for (const f of Array.from(incoming)) {
      if (!ALLOWED_EXTS.some((ext) => f.name.toLowerCase().endsWith(ext))) {
        setError(`Unsupported file '${f.name}'. Allowed: .eml, .txt, .csv`);
        return;
      }
      if (f.size === 0 || f.size > MAX_BYTES) {
        setError(`File '${f.name}' must be between 1B and 5MB.`);
        return;
      }
      valid.push(f);
    }
    setFiles(valid);
    setDirectText("");
    setPreviewText(await valid[0].slice(0, 2500).text());
    setStep(1);
  };

  const handleStageText = () => {
    if (directText.trim().length < 3) {
      setError("Please paste at least 3 characters of message text.");
      return;
    }
    setError("");
    setFiles([]);
    setPreviewText(directText.trim());
    setStep(1);
  };

  const handleRunAnalysis = async () => {
    setBusy(true);
    setError("");
    setStep(2);
    try {
      let createdId: number;
      if (files.length > 0) {
        const res = await api.uploadFilesWithProgress(files, channel, datasetClass, setProgress);
        createdId = res.reports[0].id;
      } else {
        setProgress(50);
        const rep = await api.submitTextReport({
          content: previewText,
          channel,
          filename: "guided_submission.txt",
          dataset_classification: datasetClass,
        });
        setProgress(100);
        createdId = rep.id;
      }

      const detail = await api.getReport(createdId);
      setAnalyzedReport(detail);

      // Run correlation to discover candidate relationships for step 6
      await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      const corrRes = await api.listCorrelations({});
      setRelatedRels(
        corrRes.items.filter((r) => r.report_a_id === detail.id || r.report_b_id === detail.id)
      );

      onDataChanged();
      setStep(3);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
      setStep(1);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateCase = async () => {
    if (!analyzedReport || caseTitle.trim().length < 3) return;
    const created = await api.createCase({
      title: caseTitle.trim(),
      description: `Guided investigation initiated from ${analyzedReport.report_uid} (${analyzedReport.channel}).`,
      lead_analyst: "Lead Investigator",
      report_ids: [analyzedReport.id],
      cluster_ids: [],
    });
    setCaseCreatedMsg(`Created investigation case ${created.case_uid}.`);
    onDataChanged();
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Guided Report Analysis Workflow</h1>
          <div className="page-sub">
            Upload, validate, extract entities, inspect candidate links, and open a case in one guided flow
          </div>
        </div>
      </div>

      {/* Visual Stepper */}
      <div className="card" style={{ marginBottom: 16, padding: "12px 14px" }}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {STEPS.map((label, idx) => {
            const unlocked = idx <= 1 || (analyzedReport !== null && idx >= 3);
            return (
              <button
                key={label}
                disabled={!unlocked && idx !== step}
                onClick={() => setStep(idx)}
                className={`btn btn-sm ${step === idx ? "btn-primary" : ""}`}
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>

      {error && <div className="alert-banner alert-error">{error}</div>}

      {/* STEP 1: Upload or Paste */}
      {step === 0 && (
        <div className="grid-2">
          <div className="card">
            <div className="card-title">Step 1A: Upload File (.eml, .txt, .csv)</div>
            <div className="controls-row" style={{ marginTop: 10 }}>
              <select className="select" value={channel} onChange={(e) => setChannel(e.target.value as "email" | "sms" | "call_transcript")}>
                <option value="sms">Channel: SMS</option>
                <option value="email">Channel: Email</option>
                <option value="call_transcript">Channel: Call Transcript</option>
              </select>
              <select className="select" value={datasetClass} onChange={(e) => setDatasetClass(e.target.value as "synthetic" | "public")}>
                <option value="synthetic">Evidence / Synthetic</option>
                <option value="public">Public Corpus</option>
              </select>
            </div>
            <label className="dropzone" style={{ display: "block" }}>
              <input type="file" multiple accept=".eml,.txt,.csv" style={{ display: "none" }} onChange={(e) => void handleSelectFiles(e.target.files)} />
              <FileUp size={26} color="#3B82F6" />
              <div style={{ fontWeight: 600, marginTop: 8 }}>Drop report file or click to select</div>
              <div className="muted">Supports Email (.eml), SMS (.txt/.csv), Call Transcripts (.txt/.csv)</div>
            </label>
          </div>

          <div className="card">
            <div className="card-title">Step 1B: Or Paste Text Directly</div>
            <textarea
              className="textarea"
              rows={7}
              style={{ width: "100%", marginTop: 10 }}
              placeholder="Paste email body, SMS text, or call transcript..."
              value={directText}
              onChange={(e) => setDirectText(e.target.value)}
            />
            <button className="btn btn-primary" style={{ marginTop: 10 }} onClick={handleStageText}>
              Continue to Validate &amp; Preview
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: Validate & Preview */}
      {step === 1 && (
        <div className="card">
          <div className="card-title">Step 2: Validate &amp; Preview Evidence</div>
          <div className="muted" style={{ marginBottom: 10 }}>
            Channel: <strong>{channel}</strong> · Classification: <strong>{datasetClass}</strong> ·{" "}
            {files.length > 0 ? `${files.length} file(s): ${files.map((f) => f.name).join(", ")}` : "Direct text"}
          </div>
          <pre
            className="mono"
            style={{
              background: "var(--bg-subtle)",
              padding: 12,
              borderRadius: 8,
              border: "1px solid var(--border)",
              maxHeight: 220,
              overflow: "auto",
              whiteSpace: "pre-wrap",
            }}
          >
            {previewText}
          </pre>
          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <button className="btn" onClick={() => setStep(0)}>
              Back
            </button>
            <button className="btn btn-primary" onClick={() => void handleRunAnalysis()}>
              <Play size={14} /> Step 3: Run NLP, ML &amp; Correlation Analysis
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: Running Analysis */}
      {step === 2 && (
        <div className="card">
          <div className="card-title">Step 3: Processing Report...</div>
          <div className="muted" style={{ marginBottom: 8 }}>
            Preserving SHA-256 hash, extracting entities, classifying text, and checking cross-channel links ({progress}%)
          </div>
          <div className="bar-track">
            <div className="bar-fill" style={{ width: `${Math.max(25, progress)}%`, background: "#3B82F6" }} />
          </div>
          {busy && <div className="muted" style={{ marginTop: 8 }}>Working...</div>}
        </div>
      )}

      {/* STEP 4: View Results */}
      {step === 3 && analyzedReport && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <div className="card-title">
              <ShieldAlert size={16} color="#3B82F6" /> Step 4: Analysis Results — {analyzedReport.report_uid}
            </div>
            <span className={`badge ${analyzedReport.classification_label === "suspicious" ? "badge-red" : "badge-green"}`}>
              ML Verdict: {analyzedReport.classification_label || "unscored"} (
              {analyzedReport.classification_probability?.toFixed(3) ?? "N/A"})
            </span>
          </div>
          <div className="muted" style={{ marginTop: 6 }}>
            {analyzedReport.classification_explanation?.explanation || "Classification complete."}
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
            <button className="btn" onClick={() => setStep(0)}>New Upload</button>
            <button className="btn btn-primary" onClick={() => setStep(4)}>
              Next: Inspect Extracted Entities ({analyzedReport.entities.length})
            </button>
          </div>
        </div>
      )}

      {/* STEP 5: Inspect Entities */}
      {step === 4 && analyzedReport && (
        <div className="card">
          <div className="card-title">Step 5: Extracted Entities ({analyzedReport.entities.length})</div>
          <div className="table-wrap" style={{ marginTop: 10 }}>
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
                {analyzedReport.entities.map((ent) => (
                  <tr key={ent.id}>
                    <td><span className={`hl-${ent.entity_type}`}>{ent.entity_type}</span></td>
                    <td className="mono">{ent.original_value}</td>
                    <td className="mono">{ent.normalized_value}</td>
                    <td>{ent.extraction_method}</td>
                    <td>
                      <button className="btn btn-sm" onClick={() => onOpenEntity(ent.entity_id)}>
                        Open Entity
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <button className="btn" onClick={() => setStep(3)}>Back</button>
            <button className="btn btn-primary" onClick={() => setStep(5)}>
              Next: Review Potential Relationships ({relatedRels.length})
            </button>
          </div>
        </div>
      )}

      {/* STEP 6: Review Potential Relationships */}
      {step === 5 && analyzedReport && (
        <div className="card">
          <div className="card-title">
            <GitBranch size={16} color="#F59E0B" /> Step 6: Potential Relationships ({relatedRels.length})
          </div>
          {relatedRels.length === 0 ? (
            <div className="muted" style={{ marginTop: 8 }}>
              No candidate relationships met the threshold for this report yet.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
              {relatedRels.map((r) => (
                <div key={r.id} style={{ padding: 10, background: "var(--bg-subtle)", borderRadius: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong className="mono">{r.report_a_uid} ↔ {r.report_b_uid}</strong>
                    <span className="badge badge-amber">Score {r.overall_score.toFixed(3)} · {r.status}</span>
                  </div>
                  <div className="muted" style={{ marginTop: 4 }}>{r.explanation_text}</div>
                </div>
              ))}
            </div>
          )}
          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <button className="btn" onClick={() => setStep(4)}>Back</button>
            <button className="btn btn-primary" onClick={() => setStep(6)}>
              Next: Create Investigation Case
            </button>
          </div>
        </div>
      )}

      {/* STEP 7: Create Investigation Case */}
      {step === 6 && analyzedReport && (
        <div className="card">
          <div className="card-title">
            <Briefcase size={16} color="#22C55E" /> Step 7: Create Investigation Case (Optional)
          </div>
          {caseCreatedMsg && (
            <div className="alert-banner alert-success" style={{ marginTop: 10 }}>
              <CheckCircle2 size={15} style={{ verticalAlign: "middle" }} /> {caseCreatedMsg}
            </div>
          )}
          <div className="controls-row" style={{ marginTop: 10 }}>
            <input
              className="input"
              style={{ flex: 1 }}
              placeholder={`Investigation: ${analyzedReport.report_uid}`}
              value={caseTitle}
              onChange={(e) => setCaseTitle(e.target.value)}
            />
            <button className="btn btn-primary" onClick={() => void handleCreateCase()}>
              Create Case
            </button>
            <button className="btn" onClick={() => onNavigate("cases")}>
              Go to Cases
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
