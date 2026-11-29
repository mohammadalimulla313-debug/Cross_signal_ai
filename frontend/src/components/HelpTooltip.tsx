import { BookOpen, HelpCircle, X } from "lucide-react";
import { useState } from "react";

export const GLOSSARY_TERMS: { term: string; summary: string }[] = [
  {
    term: "Relationship Score (0–1)",
    summary:
      "A deterministic heuristic prioritisation aid combining shared entities, rarity, semantic similarity, timing, and threat intelligence. It is NOT a statistically calibrated probability or proof of common attribution.",
  },
  {
    term: "Semantic Similarity",
    summary:
      "Cosine similarity between message texts comparing wording and scam scripts independently of shared URLs or phone numbers.",
  },
  {
    term: "Entity Rarity",
    summary:
      "Inverse-frequency weighting so rare phishing domains contribute strongly while common public brands (e.g., USPS, Bank of America) or URL shorteners (bit.ly) are heavily discounted.",
  },
  {
    term: "Classification Confidence",
    summary:
      "Probability output of the independent TF-IDF + Logistic Regression model on a single message. Suspicious classification alone never proves two reports are linked.",
  },
  {
    term: "Candidate Relationship",
    summary:
      "A machine-suggested link between two reports awaiting human analyst review. Candidate links are never automatically confirmed.",
  },
  {
    term: "Confirmed Relationship",
    summary:
      "A link explicitly verified and confirmed by a human investigator with a documented reason recorded in the audit trail.",
  },
];

export function HelpTooltip({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <span
      style={{ position: "relative", display: "inline-flex", alignItems: "center", marginLeft: 4 }}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={text}
        style={{
          background: "none",
          border: "none",
          padding: 0,
          cursor: "pointer",
          display: "inline-flex",
          color: "var(--text-muted)",
        }}
      >
        <HelpCircle size={13} />
      </button>
      {open && (
        <span
          style={{
            position: "absolute",
            bottom: "130%",
            left: "50%",
            transform: "translateX(-50%)",
            width: 240,
            padding: "8px 10px",
            borderRadius: 8,
            background: "var(--bg-panel)",
            border: "1px solid var(--border)",
            color: "var(--text)",
            fontSize: "0.75rem",
            fontWeight: 400,
            lineHeight: 1.4,
            zIndex: 70,
            boxShadow: "0 8px 24px rgba(0,0,0,0.35)",
          }}
        >
          {text}
        </span>
      )}
    </span>
  );
}

export function GlossaryModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="command-modal" style={{ padding: 20 }} onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700 }}>
            <BookOpen size={17} color="#3b82f6" /> Investigator Glossary
          </div>
          <button className="btn btn-sm" onClick={onClose}>
            <X size={14} /> Close
          </button>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, maxHeight: 420, overflowY: "auto" }}>
          {GLOSSARY_TERMS.map((item) => (
            <div key={item.term} className="card" style={{ padding: 12, background: "var(--bg-subtle)" }}>
              <div style={{ fontWeight: 600, fontSize: "0.86rem", color: "var(--accent)" }}>{item.term}</div>
              <div className="muted" style={{ marginTop: 4, lineHeight: 1.5 }}>{item.summary}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
