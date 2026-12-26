import { useEffect, useState, type CSSProperties } from "react";
import { ChevronDown, ChevronUp, Copy, Search, ShieldCheck } from "lucide-react";
import { api } from "../api";
import indicatorVisual from "../assets/IndicatorAnalysisVisual.png";
import { HelpTooltip } from "../components/HelpTooltip";
import "./EntityIntelligence.css";
import type { EntityOccurrence, EntitySummary, NavSection } from "../types";

interface Props {
  selectedEntityId: number | null;
  onSelectEntity: (id: number | null) => void;
  onOpenReport: (reportId: number) => void;
  onNavigate: (section: NavSection) => void;
}

const ENTITY_TYPES = ["all", "url", "domain", "phone", "email", "organisation", "date", "amount"];
const TYPE_COLORS: Record<string, string> = {
  url: "#62d9f5",
  domain: "#ffac86",
  phone: "#6be6ca",
  email: "#70aaff",
  organisation: "#c6a8ff",
  date: "#d2b8eb",
  amount: "#e6d18a",
};

function formatEntityType(type: string) {
  return type.replaceAll("_", " ");
}

export function EntityIntelligenceView({ selectedEntityId, onSelectEntity, onOpenReport, onNavigate }: Props) {
  const [entityType, setEntityType] = useState("all");
  const [search, setSearch] = useState("");
  const [entities, setEntities] = useState<EntitySummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [detail, setDetail] = useState<{ entity: EntitySummary; occurrences: EntityOccurrence[] } | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [detailRetry, setDetailRetry] = useState(0);
  const [showProvenance, setShowProvenance] = useState(false);
  const [copyFeedback, setCopyFeedback] = useState("");

  const load = async () => {
    setLoading(true);
    setListError("");
    try {
      const response = await api.listEntities({ entity_type: entityType, search: search.trim() || undefined });
      setEntities(response.items);
      if (!response.items.some((entity) => entity.id === selectedEntityId)) {
        onSelectEntity(response.items[0]?.id ?? null);
        setDetail(null);
      }
    } catch (error) {
      setListError(error instanceof Error ? error.message : "Failed to load indicators.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // Search is submitted explicitly; changing the type filter reloads immediately.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityType]);

  useEffect(() => {
    if (selectedEntityId === null) {
      setDetail(null);
      setDetailError("");
      setDetailLoading(false);
      return;
    }
    let current = true;
    setDetailLoading(true);
    setDetailError("");
    setShowProvenance(false);
    void api.getEntityDetail(selectedEntityId)
      .then((response) => { if (current) setDetail(response); })
      .catch((error: unknown) => {
        if (current) setDetailError(error instanceof Error ? error.message : "Failed to load indicator details.");
      })
      .finally(() => { if (current) setDetailLoading(false); });
    return () => { current = false; };
  }, [selectedEntityId, detailRetry]);

  const handleCopy = async () => {
    if (!detail) return;
    try {
      await navigator.clipboard.writeText(detail.entity.normalized_value);
      setCopyFeedback("Copied");
    } catch {
      setCopyFeedback("Clipboard unavailable");
    }
    window.setTimeout(() => setCopyFeedback(""), 1800);
  };

  const maxFrequency = Math.max(1, ...entities.map((entity) => entity.frequency));
  const associatedReports = detail
    ? Array.from(new Map(detail.occurrences.map((occurrence) => [occurrence.report_id, occurrence])).values())
    : [];

  return (
    <div className="indicator-analysis">
      <div className="ia-breadcrumb">
        <span>Workspace <i>/</i> <strong>Indicator Analysis</strong></span>
        <div className="ia-tabs" role="group" aria-label="Indicator Analysis views">
          <button type="button" className="active" aria-current="page" onClick={() => onNavigate("entities")}>Entities</button>
          <button type="button" onClick={() => onNavigate("intelligence")}>Threat Intel</button>
          <button type="button" onClick={() => onNavigate("evidence")}>Evidence</button>
        </div>
      </div>

      <section className="ia-intro">
        <div className="ia-copy">
          <div className="ia-kicker">03 / SIGNAL INTELLIGENCE</div>
          <h1>Entity <span>Explorer.</span><HelpTooltip text="Displays normalized indicators. Common public brands or URL shorteners are flagged so frequency is not mistaken for maliciousness." /></h1>
          <p>Inspect normalized indicators, trace their source reports and understand the evidence behind every extracted value.</p>
        </div>
        <figure className="ia-visual">
          <img src={indicatorVisual} alt="" />
          <figcaption>DECORATIVE SECURITY VISUAL</figcaption>
        </figure>
      </section>

      <form className="ia-filters" onSubmit={(event) => { event.preventDefault(); void load(); }}>
        <div className="ia-filter-list" aria-label="Filter entities by type">
          {ENTITY_TYPES.map((type) => (
            <button
              key={type}
              type="button"
              className={`ia-chip${entityType === type ? " active" : ""}`}
              aria-pressed={entityType === type}
              onClick={() => setEntityType(type)}
            >
              {type === "all" ? "All types" : formatEntityType(type)}
            </button>
          ))}
        </div>
        <div className="ia-search">
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search normalized indicators…"
            aria-label="Search indicators"
          />
          <button type="submit" aria-label="Search indicators"><Search size={17} /></button>
        </div>
      </form>

      {listError && <div className="ia-alert" role="alert"><span>{listError}</span><button type="button" onClick={() => void load()}>Retry</button></div>}

      <div className="ia-workspace">
        <section className="ia-panel ia-entity-panel">
          <div className="ia-panel-head">
            <div><h2>Normalized entities</h2><p>Select a row to investigate its evidence.</p></div>
            <span className="ia-count">{loading ? "Loading…" : `${entities.length} entities`}</span>
          </div>
          <div className="ia-table-wrap">
            <table className="ia-table">
              <thead><tr><th>Type</th><th>Normalized value</th><th>Freq.</th><th>Channels</th></tr></thead>
              <tbody>
                {loading && entities.length === 0 && <tr><td colSpan={4} className="ia-state">Loading indicators…</td></tr>}
                {!loading && !listError && entities.length === 0 && <tr><td colSpan={4} className="ia-state">No indicators match the current filters.</td></tr>}
                {entities.map((entity) => {
                  const color = TYPE_COLORS[entity.entity_type] ?? "#62d9f5";
                  const selected = entity.id === selectedEntityId;
                  return (
                    <tr
                      key={entity.id}
                      tabIndex={0}
                      aria-selected={selected}
                      className={selected ? "selected" : ""}
                      onClick={() => onSelectEntity(entity.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onSelectEntity(entity.id);
                        }
                      }}
                    >
                      <td><span className="ia-type" style={{ "--ia-type": color } as CSSProperties}>{formatEntityType(entity.entity_type)}</span></td>
                      <td><div className="ia-value">{entity.normalized_value}</div>{entity.is_common_indicator && <span className="ia-common">COMMON</span>}</td>
                      <td><span className="ia-frequency">{entity.frequency.toLocaleString()}</span><div className="ia-mini"><i style={{ width: `${Math.min(100, entity.frequency / maxFrequency * 100)}%` }} /></div></td>
                      <td><div className="ia-channels">{entity.channels.map((channelName) => <span key={channelName}>{channelName}</span>)}</div></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="ia-table-foot">Frequency is an occurrence count, not a risk score.</div>
        </section>

        <section className="ia-panel ia-detail-panel" aria-live="polite">
          {detailLoading ? (
            <div className="ia-state ia-detail-state"><span className="ia-spinner" /> Loading indicator details…</div>
          ) : detailError ? (
            <div className="ia-state ia-detail-state ia-detail-error"><p>{detailError}</p><button type="button" onClick={() => setDetailRetry((attempt) => attempt + 1)}>Retry</button></div>
          ) : !detail ? (
            <div className="ia-state ia-detail-state">{loading ? "Loading indicators…" : "Select an indicator to view its evidence."}</div>
          ) : (
            <div className="ia-detail">
              <div className="ia-detail-top">
                <span className="ia-type" style={{ "--ia-type": TYPE_COLORS[detail.entity.entity_type] ?? "#62d9f5" } as CSSProperties}>{formatEntityType(detail.entity.entity_type)}</span>
                <button type="button" className="ia-copy-button" onClick={() => void handleCopy()}><Copy size={13} /> {copyFeedback || "Copy value"}</button>
              </div>
              <h2>{detail.entity.normalized_value}</h2>
              {detail.entity.is_common_indicator && <span className="ia-common">COMMON INDICATOR</span>}
              <p className="ia-explanation">Normalized entity · inspect observed channels, associated reports and extraction provenance.</p>

              <div className="ia-tiles">
                <div className="ia-tile"><span>OCCURRENCES</span><strong>{detail.entity.frequency.toLocaleString()}</strong></div>
                <div className="ia-tile"><span>RELATED REPORTS</span><strong>{detail.entity.report_count.toLocaleString()}</strong></div>
              </div>

              <section className="ia-section">
                <h3>Observed channels</h3>
                {detail.entity.channels.length ? <div className="ia-channels">{detail.entity.channels.map((channelName) => <span key={channelName}>{channelName}</span>)}</div> : <p className="ia-muted">No channel information available.</p>}
              </section>

              <section className="ia-section">
                <h3>Associated reports <span>{associatedReports.length}</span></h3>
                {associatedReports.length ? (
                  <div className="ia-report-list">{associatedReports.map((occurrence) => (
                    <button key={occurrence.report_id} type="button" className="ia-report" onClick={() => onOpenReport(occurrence.report_id)}>
                      <span>{occurrence.report_uid}<small>{occurrence.channel}</small></span><span className="ia-report-arrow">↗</span>
                    </button>
                  ))}</div>
                ) : <p className="ia-muted">No associated reports available.</p>}
              </section>

              <div className="ia-provenance">
                <button type="button" className="ia-provenance-toggle" aria-expanded={showProvenance} onClick={() => setShowProvenance((visible) => !visible)}>
                  <span><ShieldCheck size={15} /> Source locations &amp; extraction provenance</span>
                  {showProvenance ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                </button>
                {showProvenance && (
                  <div className="ia-provenance-body">
                    <p className="ia-observed-dates">First seen {new Date(detail.entity.first_observed).toLocaleString()} <span>·</span> Last seen {new Date(detail.entity.last_observed).toLocaleString()}</p>
                    {detail.occurrences.map((occurrence, index) => (
                      <button type="button" className="ia-source" key={`${occurrence.report_id}-${index}`} onClick={() => onOpenReport(occurrence.report_id)}>
                        <span className="ia-source-head"><strong>{occurrence.report_uid}</strong><span>{occurrence.extraction_method} [{occurrence.start_offset}:{occurrence.end_offset}]</span></span>
                        <span className="ia-source-original">Original: {occurrence.original_value}</span>
                        <span className="ia-source-excerpt">{occurrence.supporting_excerpt || "No source excerpt available."}</span>
                      </button>
                    ))}
                    {!detail.occurrences.length && <p className="ia-muted">No occurrence-level provenance is available.</p>}
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      </div>

      <footer className="ia-foot">CROSSSIGNAL AI <span>·</span> INDICATOR ANALYSIS <span>·</span> SOURCE-TRACEABLE INTELLIGENCE</footer>
    </div>
  );
}
