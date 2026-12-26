import { useEffect, useState } from "react";
import { Clock, Search } from "lucide-react";
import { api } from "../api";
import type { TimelineItem } from "../types";

interface Props {
  onOpenReport: (reportId: number) => void;
}

export function TimelineView({ onOpenReport }: Props) {
  const [items, setItems] = useState<TimelineItem[]>([]);
  const [entityFilter, setEntityFilter] = useState("");
  const [reportFilter, setReportFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.timeline({
        entity: entityFilter.trim() || undefined,
        report_id: reportFilter ? Number(reportFilter) : undefined,
      });
      setItems(res.items);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Could not load the incident timeline.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Chronological Incident Timeline</h1>
          <div className="page-sub">
            Explicitly separates report upload time, metadata timestamps, extracted message dates, and analyst decisions
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <form
          className="controls-row"
          style={{ marginBottom: 0 }}
          onSubmit={(e) => {
            e.preventDefault();
            void load();
          }}
        >
          <input
            className="input"
            placeholder="Filter by indicator/entity..."
            value={entityFilter}
            onChange={(e) => setEntityFilter(e.target.value)}
          />
          <input
            className="input"
            type="number"
            min="1"
            placeholder="Report ID..."
            value={reportFilter}
            onChange={(e) => setReportFilter(e.target.value)}
          />
          <button className="btn btn-primary btn-sm" type="submit">
            <Search size={13} /> Filter Timeline
          </button>
        </form>
      </div>

      {error && <div className="alert-banner alert-error" role="alert">{error} <button className="btn btn-sm" onClick={() => void load()} disabled={loading}>Retry</button></div>}
      <div className="card">
        {loading ? <div className="muted" role="status" aria-live="polite" style={{ padding: 16 }}>Loading incident timeline…</div> : error ? null : items.length === 0 ? <div className="muted" style={{ padding: 16 }}>No timeline events match these filters.</div> : <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {items.map((ev) => (
            <div
              key={ev.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                gap: 12,
                padding: 10,
                borderLeft: `3px solid ${
                  ev.date_source === "extracted_message_date"
                    ? "#22c55e"
                    : ev.date_source === "analyst_decision"
                      ? "#a855f7"
                      : ev.date_source === "report_metadata"
                        ? "#06b6d4"
                        : "#3b82f6"
                }`,
                background: "var(--bg-subtle)",
                borderRadius: 6,
              }}
            >
              <div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <Clock size={13} />
                  <strong>{ev.title}</strong>
                  <span className="badge badge-neutral">Source: {ev.date_source}</span>
                </div>
                <div className="muted" style={{ marginTop: 3 }}>{ev.details}</div>
              </div>
              <div style={{ textAlign: "right", flexShrink: 0 }}>
                <div className="mono">{new Date(ev.event_timestamp).toLocaleString()}</div>
                {ev.report_id && (
                  <button
                    className="btn btn-sm"
                    style={{ marginTop: 4 }}
                    onClick={() => onOpenReport(ev.report_id!)}
                  >
                    Report #{ev.report_id}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>}
      </div>
    </div>
  );
}
