import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Copy, Search } from "lucide-react";
import { api } from "../api";
import { HelpTooltip } from "../components/HelpTooltip";
import type { EntityOccurrence, EntitySummary } from "../types";

interface Props {
  selectedEntityId: number | null;
  onSelectEntity: (id: number) => void;
  onOpenReport: (reportId: number) => void;
}

const ENTITY_TYPES = ["all", "url", "domain", "phone", "email", "organisation", "date", "amount"];

export function EntityIntelligenceView({ selectedEntityId, onSelectEntity, onOpenReport }: Props) {
  const [entityType, setEntityType] = useState("all");
  const [search, setSearch] = useState("");
  const [entities, setEntities] = useState<EntitySummary[]>([]);
  const [detail, setDetail] = useState<{ entity: EntitySummary; occurrences: EntityOccurrence[] } | null>(
    null
  );
  const [showProvenance, setShowProvenance] = useState(false);

  const load = async () => {
    const res = await api.listEntities({ entity_type: entityType, search: search.trim() || undefined });
    setEntities(res.items);
    if (!selectedEntityId && res.items.length > 0) {
      onSelectEntity(res.items[0].id);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityType]);

  useEffect(() => {
    if (!selectedEntityId) return;
    void api.getEntityDetail(selectedEntityId).then(setDetail);
  }, [selectedEntityId]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            Entity Explorer
            <HelpTooltip text="Displays normalized indicators. Common public brands or URL shorteners are flagged so frequency is not mistaken for maliciousness." />
          </h1>
          <div className="page-sub">
            Normalized value, frequency, and related reports by default — expand for offsets &amp; extraction provenance
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 14 }}>
        <div className="controls-row" style={{ marginBottom: 0 }}>
          {ENTITY_TYPES.map((t) => (
            <button
              key={t}
              className={`btn btn-sm ${entityType === t ? "btn-primary" : ""}`}
              onClick={() => setEntityType(t)}
            >
              {t === "all" ? "All Types" : t}
            </button>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void load();
            }}
            style={{ display: "flex", gap: 6, marginLeft: "auto" }}
          >
            <input className="input" placeholder="Search indicator..." value={search} onChange={(e) => setSearch(e.target.value)} />
            <button className="btn btn-sm btn-primary" type="submit">
              <Search size={13} />
            </button>
          </form>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Normalized Entities ({entities.length})</div>
          <div className="table-wrap" style={{ marginTop: 10, maxHeight: 540, overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Normalized Value</th>
                  <th>Freq</th>
                  <th>Channels</th>
                </tr>
              </thead>
              <tbody>
                {entities.map((e) => (
                  <tr
                    key={e.id}
                    className="row-click"
                    style={{ background: e.id === selectedEntityId ? "rgba(59,130,246,0.12)" : undefined }}
                    onClick={() => onSelectEntity(e.id)}
                  >
                    <td><span className={`hl-${e.entity_type}`}>{e.entity_type}</span></td>
                    <td className="mono">
                      {e.normalized_value}
                      {e.is_common_indicator && (
                        <span className="badge badge-amber" style={{ marginLeft: 6 }}>common</span>
                      )}
                    </td>
                    <td className="mono">{e.frequency}</td>
                    <td>{e.channels.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          {!detail ? (
            <div className="muted">Select an entity to inspect details.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <span className={`hl-${detail.entity.entity_type}`}>{detail.entity.entity_type}</span>{" "}
                  <strong className="mono">{detail.entity.normalized_value}</strong>
                </div>
                <button
                  className="btn btn-sm"
                  onClick={() => void navigator.clipboard.writeText(detail.entity.normalized_value)}
                >
                  <Copy size={12} /> Copy
                </button>
              </div>

              <div className="muted">
                Observed {detail.entity.frequency} time(s) across {detail.entity.report_count} report(s) (
                {detail.entity.channels.join(", ") || "N/A"})
              </div>

              <div>
                <div className="muted" style={{ marginBottom: 6 }}>Associated Reports</div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                  {Array.from(new Map(detail.occurrences.map((o) => [o.report_id, o])).values()).map((occ) => (
                    <button key={occ.report_id} className="btn btn-sm" onClick={() => onOpenReport(occ.report_id)}>
                      {occ.report_uid} ({occ.channel})
                    </button>
                  ))}
                </div>
              </div>

              <button className="btn btn-sm" onClick={() => setShowProvenance((v) => !v)}>
                {showProvenance ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                {showProvenance ? "Hide Source Locations & Provenance" : "Show Source Locations & Provenance"}
              </button>

              {showProvenance && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div className="muted">
                    First seen: {new Date(detail.entity.first_observed).toLocaleString()} · Last seen:{" "}
                    {new Date(detail.entity.last_observed).toLocaleString()}
                  </div>
                  {detail.occurrences.map((occ, idx) => (
                    <div
                      key={`${occ.report_id}-${idx}`}
                      onClick={() => onOpenReport(occ.report_id)}
                      style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, cursor: "pointer", fontSize: "0.79rem" }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between" }}>
                        <strong className="mono">{occ.report_uid}</strong>
                        <span className="badge badge-neutral">
                          {occ.extraction_method} [{occ.start_offset}:{occ.end_offset}]
                        </span>
                      </div>
                      <div className="muted" style={{ marginTop: 3 }}>Original: {occ.original_value}</div>
                      <div style={{ marginTop: 2 }}>{occ.supporting_excerpt}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
