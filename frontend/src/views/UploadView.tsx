import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Briefcase,
  Check,
  CheckCircle2,
  ClipboardPaste,
  FileText,
  FileUp,
  GitBranch,
  Play,
  ShieldAlert,
} from "lucide-react";
import { api } from "../api";
import scannerVisual from "../assets/ThreatScannerVisual.mp4";
import "./ThreatScanner.css";
import type { NavSection, RelationshipRecord, ReportDetail } from "../types";

interface Props {
  onReportUploaded: (reportId: number) => void;
  onDataChanged: () => void;
  onOpenEntity: (entityId: number) => void;
  onNavigate: (sec: NavSection) => void;
}

const STEPS = [
  "Upload report",
  "Validate & preview",
  "Run analysis",
  "View results",
  "Inspect entities",
  "Review relationships",
  "Create case",
];

const ALLOWED_EXTS = [".eml", ".txt", ".csv"];
const MAX_BYTES = 5 * 1024 * 1024;

export function UploadView({ onReportUploaded, onDataChanged, onOpenEntity, onNavigate }: Props) {
  const [step, setStep] = useState(0);
  const [channel, setChannel] = useState<"email" | "sms" | "call_transcript">("sms");
  const [datasetClass, setDatasetClass] = useState<"synthetic" | "public">("synthetic");
  const [files, setFiles] = useState<File[]>([]);
  const [directText, setDirectText] = useState("");
  const [previewText, setPreviewText] = useState("");
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [analyzedReport, setAnalyzedReport] = useState<ReportDetail | null>(null);
  const [relatedRels, setRelatedRels] = useState<RelationshipRecord[]>([]);
  const [caseTitle, setCaseTitle] = useState("");
  const [caseCreatedMsg, setCaseCreatedMsg] = useState("");

  const handleSelectFiles = async (incoming: FileList | null) => {
    if (!incoming || incoming.length === 0) return;
    setError("");
    const valid: File[] = [];
    for (const file of Array.from(incoming)) {
      if (!ALLOWED_EXTS.some((ext) => file.name.toLowerCase().endsWith(ext))) {
        setError(`Unsupported file '${file.name}'. Allowed: .eml, .txt, .csv`);
        return;
      }
      if (file.size === 0 || file.size > MAX_BYTES) {
        setError(`File '${file.name}' must be between 1B and 5MB.`);
        return;
      }
      valid.push(file);
    }
    setFiles(valid);
    setDirectText("");
    setPreviewText(await valid[0].slice(0, 2500).text());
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

  const handleValidate = () => {
    if (files.length > 0) {
      setError("");
      setStep(1);
      return;
    }
    handleStageText();
  };

  const handleRunAnalysis = async () => {
    setBusy(true);
    setError("");
    setProgress(0);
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
      await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      const corrRes = await api.listCorrelations({});
      setRelatedRels(
        corrRes.items.filter((relationship) =>
          relationship.report_a_id === detail.id || relationship.report_b_id === detail.id
        )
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
    <div className="threat-scanner">
      <div className="ts-subbar">
        <div className="ts-breadcrumb">Workspace <span>/</span> <strong>Threat Scanner</strong></div>
        <div className="ts-tabs" role="group" aria-label="Threat Scanner views">
          <button type="button" className="active" aria-current="page" onClick={() => { setStep(0); onNavigate("upload"); }}>Scanner</button>
          <button type="button" onClick={() => onNavigate("analysis")}>All Reports</button>
        </div>
      </div>

      <section className="ts-hero">
        <div className="ts-hero-copy">
          <p className="ts-eyebrow">02 / EVIDENCE INVESTIGATION</p>
          <h1>Threat <span>Scanner.</span></h1>
          <p>Upload or paste a suspicious report. Follow the evidence, from validation to an explainable investigation.</p>
        </div>
        <figure className="ts-film">
          <div className="ts-film-stage">
            <video
              src={scannerVisual}
              muted
              loop
              playsInline
              autoPlay
              preload="metadata"
              aria-label="AI-modified illustration of a robot analyzing digital signals"
            />
          </div>
          <figcaption>AI-MODIFIED ILLUSTRATION · NOT LIVE ANALYSIS</figcaption>
        </figure>
      </section>

      <nav className="ts-pipeline" aria-label="Seven-stage analysis workflow">
        {STEPS.map((label, index) => {
          const hasValidInput = files.length > 0 || directText.trim().length >= 3;
          const unlocked = index === 0 || (index === 1 && hasValidInput) || (analyzedReport !== null && index >= 3);
          const current = index === step;
          const done = index < step;
          return (
            <button
              key={label}
              type="button"
              disabled={!unlocked && !current}
              onClick={() => setStep(index)}
              className={`ts-step${current ? " current" : ""}${done ? " done" : ""}`}
              aria-current={current ? "step" : undefined}
            >
              <span className="ts-step-num">{done ? <Check size={15} /> : String(index + 1).padStart(2, "0")}</span>
              <span className="ts-step-label">{label}</span>
            </button>
          );
        })}
      </nav>

      {error && <div className="ts-notice ts-error" role="alert">{error}</div>}

      {step === 0 && (
        <div className="ts-work">
          <section className="ts-panel ts-settings">
            <div className="ts-heading">
              <span className="ts-icon"><ShieldAlert size={20} /></span>
              <div><h2>Configure evidence</h2><p>Choose the report channel and classification.</p></div>
            </div>
            <div className="ts-fields">
              <label className="ts-field">
                <span>Report channel</span>
                <select value={channel} onChange={(event) => setChannel(event.target.value as typeof channel)}>
                  <option value="sms">SMS</option>
                  <option value="email">Email</option>
                  <option value="call_transcript">Call transcript</option>
                </select>
              </label>
              <label className="ts-field">
                <span>Data classification</span>
                <select value={datasetClass} onChange={(event) => setDatasetClass(event.target.value as typeof datasetClass)}>
                  <option value="synthetic">Evidence / Synthetic</option>
                  <option value="public">Public corpus</option>
                </select>
              </label>
            </div>
          </section>

          <section className="ts-panel">
            <div className="ts-heading">
              <span className="ts-icon"><FileUp size={20} /></span>
              <div><h2>Upload report</h2><p>Import an existing report file.</p></div>
            </div>
            <label
              className={`ts-drop${dragging ? " dragging" : ""}${files.length ? " has-file" : ""}`}
              htmlFor="threat-scanner-files"
              onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                void handleSelectFiles(event.dataTransfer.files);
              }}
            >
              <FileText className="ts-drop-icon" size={34} />
              <strong>{files.length ? `${files.length} report file${files.length === 1 ? "" : "s"} selected` : "Drag and drop or browse files"}</strong>
              <small>{files.length ? files.map((file) => file.name).join(", ") : "Choose an email, SMS or call transcript file"}</small>
              <span className="ts-formats"><i>.eml</i><i>.txt</i><i>.csv</i></span>
              <input
                id="threat-scanner-files"
                type="file"
                multiple
                accept=".eml,.txt,.csv"
                onChange={(event) => void handleSelectFiles(event.target.files)}
              />
            </label>
          </section>

          <section className="ts-panel">
            <div className="ts-heading">
              <span className="ts-icon"><ClipboardPaste size={20} /></span>
              <div><h2>Paste report text</h2><p>Analyze a message directly, without a file.</p></div>
            </div>
            <textarea
              className="ts-textarea"
              value={directText}
              onChange={(event) => {
                setDirectText(event.target.value);
                if (event.target.value.trim()) setFiles([]);
              }}
              placeholder="Paste the suspicious SMS, email body or call transcript here…"
              aria-label="Report text"
            />
            <div className="ts-charcount">{directText.length.toLocaleString()} characters</div>
          </section>

          <div className="ts-footerbar">
            <p>Review your report before analysis. Uploaded files are validated before processing.</p>
            <button type="button" className="ts-action" onClick={handleValidate} disabled={!files.length && directText.trim().length < 3}>
              Validate &amp; preview <ArrowRight size={16} />
            </button>
          </div>
        </div>
      )}

      {step === 1 && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-heading">
            <span className="ts-icon"><Check size={20} /></span>
            <div><h2>Validate &amp; preview</h2><p>Review the selected source and report contents before analysis.</p></div>
          </div>
          <p className="ts-meta">
            {channel.replaceAll("_", " ")} <span>·</span> {datasetClass === "synthetic" ? "Evidence / Synthetic" : "Public corpus"} <span>·</span>{" "}
            {files.length ? `${files.length} file(s): ${files.map((file) => file.name).join(", ")}` : "Direct text"}
          </p>
          <pre className="ts-preview">{previewText}</pre>
          <div className="ts-stage-actions">
            <button type="button" className="ts-secondary" onClick={() => setStep(0)}><ArrowLeft size={15} /> Edit report</button>
            <button type="button" className="ts-action" onClick={() => void handleRunAnalysis()}>
              <Play size={14} /> Run NLP, ML &amp; correlation <ArrowRight size={15} />
            </button>
          </div>
        </section>
      )}

      {step === 2 && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-heading">
            <span className="ts-icon"><Play size={20} /></span>
            <div><h2>Running analysis</h2><p>Preserving evidence, extracting entities and checking cross-channel links.</p></div>
          </div>
          <div className="ts-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}>
            <span style={{ width: `${Math.max(4, progress)}%` }} />
          </div>
          <p className="ts-progress-copy">{busy ? `Processing report… ${progress}%` : `Analysis progress: ${progress}%`}</p>
        </section>
      )}

      {step === 3 && analyzedReport && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-result-heading">
            <div className="ts-heading">
              <span className="ts-icon"><ShieldAlert size={20} /></span>
              <div><h2>Analysis results</h2><p className="ts-report-id">{analyzedReport.report_uid}</p></div>
            </div>
            <span className={`ts-verdict${analyzedReport.classification_label === "suspicious" ? " suspicious" : ""}`}>
              ML verdict: {analyzedReport.classification_label || "unscored"} ({analyzedReport.classification_probability?.toFixed(3) ?? "N/A"})
            </span>
          </div>
          <p className="ts-explanation">{analyzedReport.classification_explanation?.explanation || "Classification complete."}</p>
          <div className="ts-stage-actions">
            <button type="button" className="ts-secondary" onClick={() => { setStep(0); setFiles([]); setDirectText(""); setPreviewText(""); setCaseTitle(""); setCaseCreatedMsg(""); }}>
              New upload
            </button>
            <button type="button" className="ts-secondary" onClick={() => onReportUploaded(analyzedReport.id)}>Open in All Reports</button>
            <button type="button" className="ts-action" onClick={() => setStep(4)}>
              Inspect entities ({analyzedReport.entities.length}) <ArrowRight size={15} />
            </button>
          </div>
        </section>
      )}

      {step === 4 && analyzedReport && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-heading">
            <span className="ts-icon"><FileText size={20} /></span>
            <div><h2>Inspect entities <span className="ts-count">{analyzedReport.entities.length}</span></h2><p>Open an indicator to inspect its observed reports and evidence.</p></div>
          </div>
          {analyzedReport.entities.length ? (
            <div className="ts-table-wrap"><table className="ts-table">
              <thead><tr><th>Type</th><th>Original</th><th>Normalized</th><th>Method</th><th>Action</th></tr></thead>
              <tbody>{analyzedReport.entities.map((entity) => (
                <tr key={entity.id}>
                  <td>{entity.entity_type.replaceAll("_", " ")}</td>
                  <td className="ts-mono">{entity.original_value}</td>
                  <td className="ts-mono">{entity.normalized_value}</td>
                  <td>{entity.extraction_method}</td>
                  <td><button type="button" className="ts-secondary ts-small" onClick={() => onOpenEntity(entity.entity_id)}>Open entity</button></td>
                </tr>
              ))}</tbody>
            </table></div>
          ) : <div className="ts-empty">No entities were extracted from this report.</div>}
          <div className="ts-stage-actions">
            <button type="button" className="ts-secondary" onClick={() => setStep(3)}><ArrowLeft size={15} /> Back</button>
            <button type="button" className="ts-action" onClick={() => setStep(5)}>
              Review relationships ({relatedRels.length}) <ArrowRight size={15} />
            </button>
          </div>
        </section>
      )}

      {step === 5 && analyzedReport && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-heading">
            <span className="ts-icon"><GitBranch size={20} /></span>
            <div><h2>Review relationships <span className="ts-count">{relatedRels.length}</span></h2><p>Candidate links connected to {analyzedReport.report_uid}.</p></div>
          </div>
          {relatedRels.length === 0 ? <div className="ts-empty">No candidate relationships met the threshold for this report yet.</div> : (
            <div className="ts-relationship-list">{relatedRels.map((relationship) => (
              <article className="ts-relationship" key={relationship.id}>
                <div><strong>{relationship.report_a_uid} ↔ {relationship.report_b_uid}</strong>
                  <span className="ts-score">Score {relationship.overall_score.toFixed(3)} · {relationship.status}</span></div>
                <p>{relationship.explanation_text}</p>
              </article>
            ))}</div>
          )}
          <div className="ts-stage-actions">
            <button type="button" className="ts-secondary" onClick={() => setStep(4)}><ArrowLeft size={15} /> Back</button>
            <button type="button" className="ts-action" onClick={() => setStep(6)}>Create investigation case <ArrowRight size={15} /></button>
          </div>
        </section>
      )}

      {step === 6 && analyzedReport && (
        <section className="ts-panel ts-stage-panel">
          <div className="ts-heading">
            <span className="ts-icon"><Briefcase size={20} /></span>
            <div><h2>Create investigation case</h2><p>Start a case from {analyzedReport.report_uid}.</p></div>
          </div>
          {caseCreatedMsg && <div className="ts-notice ts-success"><CheckCircle2 size={16} /> {caseCreatedMsg}</div>}
          <div className="ts-case-form">
            <input
              value={caseTitle}
              onChange={(event) => setCaseTitle(event.target.value)}
              placeholder={`Investigation: ${analyzedReport.report_uid}`}
              aria-label="Investigation case title"
            />
            <button type="button" className="ts-action" onClick={() => void handleCreateCase()} disabled={caseTitle.trim().length < 3}>
              Create case <ArrowRight size={15} />
            </button>
            <button type="button" className="ts-secondary" onClick={() => onNavigate("cases")}>Go to cases</button>
          </div>
        </section>
      )}

      <footer className="ts-bottom">CROSSSIGNAL AI <span>·</span> THREAT SCANNER <span>·</span> EVIDENCE WORKFLOW
      </footer>
    </div>
  );
}
