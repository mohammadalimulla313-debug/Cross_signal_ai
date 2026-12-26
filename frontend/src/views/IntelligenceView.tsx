import { useEffect, useState } from "react";
import { Globe, Search } from "lucide-react";
import { api } from "../api";
import type { ThreatIntelItem } from "../types";

export function IntelligenceView() {
  const [indicator, setIndicator] = useState("https://usps-parcel-hub.xyz/confirm");
  const [indType, setIndType] = useState<"url" | "domain">("url");
  const [configured, setConfigured] = useState(false);
  const [items, setItems] = useState<ThreatIntelItem[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [lookingUp, setLookingUp] = useState(false);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.listThreatIntel();
      setConfigured(res.urlhaus_configured);
      setItems(res.items);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Could not load threat intelligence history.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleLookup = async () => {
    setLookingUp(true);
    setError("");
    try {
      await api.lookupThreatIntel(indicator, indType);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Lookup failed");
    } finally {
      setLookingUp(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Threat Intelligence (URLhaus Integration)</h1>
          <div className="page-sub">
            SSRF-protected external indicator lookup — unconfigured or unavailable results are never treated as safe
          </div>
        </div>
        <span className={`badge ${configured ? "badge-green" : "badge-amber"}`}>
          URLhaus API: {configured ? "Configured" : "Not Configured"}
        </span>
      </div>

      {error && <div className="alert-banner alert-error">{error}</div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title">
          <Globe size={16} color="#06b6d4" /> Lookup Indicator
        </div>
        <div className="controls-row" style={{ marginTop: 10, marginBottom: 0 }}>
          <select
            className="select"
            value={indType}
            onChange={(e) => setIndType(e.target.value as "url" | "domain")}
          >
            <option value="url">URL</option>
            <option value="domain">Domain / Host</option>
          </select>
          <input
            className="input"
            style={{ flex: 1 }}
            value={indicator}
            onChange={(e) => setIndicator(e.target.value)}
            placeholder="https://example-phish.xyz/login"
          />
          <button
            className="btn btn-primary btn-sm"
            disabled={lookingUp || !indicator.trim()}
            onClick={() => void handleLookup()}
          >
            <Search size={14} /> {lookingUp ? "Querying…" : "Query URLhaus"}
          </button>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div className="card-title">Enrichment History ({items.length})</div>
          {error && <button className="btn btn-sm" onClick={() => void load()} disabled={loading}>Retry history</button>}
        </div>
        {loading ? <div className="muted" role="status" aria-live="polite" style={{ padding: 16 }}>Loading enrichment history…</div> : !error && items.length === 0 ? <div className="muted" style={{ padding: 16 }}>No enrichment history is available.</div> : !error && (
        <div className="table-wrap" style={{ marginTop: 10 }}>
          <table>
            <thead>
              <tr>
                <th>Indicator</th>
                <th>Type</th>
                <th>Status</th>
                <th>Threat</th>
                <th>Summary</th>
                <th>Retrieved</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="mono">{item.indicator_value}</td>
                  <td>{item.indicator_type}</td>
                  <td>
                    <span
                      className={`badge ${
                        item.lookup_status === "confirmed_match"
                          ? "badge-red"
                          : item.lookup_status === "no_match"
                            ? "badge-green"
                            : "badge-amber"
                      }`}
                    >
                      {item.lookup_status}
                    </span>
                  </td>
                  <td>{item.threat_level || "—"}</td>
                  <td className="muted">{item.raw_summary}</td>
                  <td className="mono">{new Date(item.retrieved_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        )}
      </div>
    </div>
  );
}
