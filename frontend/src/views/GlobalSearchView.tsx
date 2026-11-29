import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { api } from "../api";
import type { GlobalSearchResults } from "../types";

interface Props {
  initialQuery?: string;
  onOpenReport: (reportId: number) => void;
  onOpenEntity: (entityId: number) => void;
  onOpenCase: (caseId: number) => void;
}

export function GlobalSearchView({ initialQuery = "", onOpenReport, onOpenEntity, onOpenCase }: Props) {
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<GlobalSearchResults | null>(null);
  const [recent, setRecent] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem("crosssignal_recent_searches") || "[]");
    } catch {
      return [];
    }
  });
  const [loading, setLoading] = useState(false);

  const runSearch = async (q: string) => {
    const clean = q.trim();
    if (!clean) return;
    setLoading(true);
    try {
      const res = await api.globalSearch(clean);
      setResults(res);
      const nextRecent = [clean, ...recent.filter((r) => r !== clean)].slice(0, 6);
      setRecent(nextRecent);
      localStorage.setItem("crosssignal_recent_searches", JSON.stringify(nextRecent));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialQuery.trim()) {
      setQuery(initialQuery);
      void runSearch(initialQuery);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuery]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Global Intelligence Search</h1>
          <div className="page-sub">
            Search across Reports, Normalized Entities, Investigation Cases, Clusters, and Evidence Hashes
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <form
          className="controls-row"
          style={{ marginBottom: 8 }}
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch(query);
          }}
        >
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="Search domain, URL, phone, email, RPT-..., CASE-..., SHA-256..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn btn-primary" type="submit" disabled={loading}>
            <Search size={14} /> {loading ? "Searching..." : "Search"}
          </button>
        </form>
        {recent.length > 0 && (
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <span className="muted">Recent:</span>
            {recent.map((r) => (
              <button
                key={r}
                className="btn btn-sm"
                onClick={() => {
                  setQuery(r);
                  void runSearch(r);
                }}
              >
                {r}
              </button>
            ))}
          </div>
        )}
      </div>

      {results && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="muted">
            Found <strong>{results.total}</strong> matching record(s) for "{results.query}"
          </div>

          {results.total === 0 ? (
            <div className="card">
              <div className="muted">No matching reports, entities, cases, clusters, or evidence found.</div>
            </div>
          ) : (
            <div className="grid-2">
              <div className="card">
                <div className="card-title">Reports ({results.reports.length})</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                  {results.reports.map((r) => (
                    <div
                      key={r.id}
                      onClick={() => onOpenReport(r.id)}
                      style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, cursor: "pointer" }}
                    >
                      <strong className="mono">{r.report_uid}</strong> ·{" "}
                      <span className="badge badge-cyan">{r.channel}</span>
                      <div className="muted" style={{ marginTop: 3 }}>{r.excerpt}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card">
                <div className="card-title">Entities ({results.entities.length})</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                  {results.entities.map((e) => (
                    <div
                      key={e.id}
                      onClick={() => onOpenEntity(e.id)}
                      style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, cursor: "pointer" }}
                    >
                      <span className={`hl-${e.entity_type}`}>{e.entity_type}</span>{" "}
                      <strong className="mono">{e.normalized_value}</strong>
                      <span className="muted" style={{ marginLeft: 8 }}>({e.frequency}x)</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="card">
                <div className="card-title">Cases ({results.cases.length}) &amp; Clusters ({results.clusters.length})</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                  {results.cases.map((c) => (
                    <div
                      key={c.id}
                      onClick={() => onOpenCase(c.id)}
                      style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, cursor: "pointer" }}
                    >
                      <strong className="mono">{c.case_uid}</strong> · {c.title} ({c.status})
                    </div>
                  ))}
                  {results.clusters.map((cl) => (
                    <div key={cl.id} style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8 }}>
                      <strong className="mono">{cl.cluster_uid}</strong> · {cl.name}
                    </div>
                  ))}
                </div>
              </div>

              <div className="card">
                <div className="card-title">Evidence Integrity Records ({results.evidence.length})</div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                  {results.evidence.map((ev) => (
                    <div
                      key={ev.id}
                      onClick={() => onOpenReport(ev.report_id)}
                      style={{ padding: 8, background: "var(--bg-subtle)", borderRadius: 8, cursor: "pointer" }}
                    >
                      <strong className="mono">{ev.evidence_uid}</strong> · {ev.original_filename}
                      <div className="mono muted" style={{ fontSize: "0.72rem" }}>{ev.sha256_hash}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
