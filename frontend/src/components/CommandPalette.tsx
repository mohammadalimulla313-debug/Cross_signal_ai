import { useEffect, useState } from "react";
import { Command, Search, X } from "lucide-react";
import type { NavSection } from "../types";

export interface PaletteAction {
  id: string;
  label: string;
  category: string;
  section?: NavSection;
  onTrigger: () => void;
}

interface Props {
  open: boolean;
  onClose: () => void;
  actions: PaletteAction[];
}

export function CommandPalette({ open, onClose, actions }: Props) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);

  const filtered = actions.filter((a) =>
    `${a.category} ${a.label}`.toLowerCase().includes(query.trim().toLowerCase())
  );

  useEffect(() => {
    setSelectedIndex(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((i) => Math.min(filtered.length - 1, i + 1));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Enter" && filtered[selectedIndex]) {
        e.preventDefault();
        filtered[selectedIndex].onTrigger();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, filtered, selectedIndex, onClose]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="command-modal" onClick={(e) => e.stopPropagation()}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "12px 16px",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <Command size={16} color="#3b82f6" />
          <Search size={15} color="var(--text-muted)" />
          <input
            autoFocus
            className="input"
            style={{ flex: 1, border: "none", background: "transparent", padding: 0 }}
            placeholder="Type a command or module name..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn btn-sm" onClick={onClose} aria-label="Close palette">
            <X size={14} />
          </button>
        </div>

        <div style={{ maxHeight: 360, overflowY: "auto", padding: 8 }}>
          {filtered.length === 0 ? (
            <div className="muted" style={{ padding: 16, textAlign: "center" }}>
              No matching commands found.
            </div>
          ) : (
            filtered.map((act, idx) => (
              <button
                key={act.id}
                onClick={() => {
                  act.onTrigger();
                  onClose();
                }}
                style={{
                  width: "100%",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "9px 12px",
                  borderRadius: 8,
                  border: "none",
                  background: idx === selectedIndex ? "rgba(59,130,246,0.16)" : "transparent",
                  cursor: "pointer",
                  textAlign: "left",
                }}
              >
                <span style={{ fontSize: "0.86rem", fontWeight: 500 }}>{act.label}</span>
                <span className="badge badge-neutral">{act.category}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
