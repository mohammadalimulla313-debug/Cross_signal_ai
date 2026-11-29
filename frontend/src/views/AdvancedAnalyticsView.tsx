import { useEffect, useState } from "react";
import { BarChart3, Download, GitBranch, Network, Play, ShieldAlert } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  Treemap,
  XAxis,
  YAxis,
} from "recharts";
import { api, downloadAuthenticatedFile } from "../api";
import { HelpTooltip } from "../components/HelpTooltip";
import type { NavSection } from "../types";

interface Props {
  onNavigate: (sec: NavSection) => void;
  onDrillDownReports: (channel?: string) => void;
  onOpenEntity: (entityId: number) => void;
}

type TabId = "reports" | "correlation" | "entities" | "models";

const COLORS = ["#3B82F6", "#06B6D4", "#22C55E", "#F59E0B", "#EF4444", "#A855F7", "#EC4899"];

const CHART_TOOLTIP_PROPS = {
  contentStyle: {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    color: "var(--text-primary)",
  },
  labelStyle: { color: "var(--text-secondary)", fontWeight: 600 },
  itemStyle: { color: "var(--text-primary)" },
};

export function AdvancedAnalyticsView({ onNavigate, onDrillDownReports, onOpenEntity }: Props) {
  const [tab, setTab] = useState<TabId>("reports");
  const [loading, setLoading] = useState(false);

  // Filters
  const [channel, setChannel] = useState("all");
  const [datasetType, setDatasetType] = useState("all");
  const [relStatus, setRelStatus] = useState("all");
  const [entityType, setEntityType] = useState("all");

  // Data per tab (lazy loaded when tab is active)
  const [repData, setRepData] = useState<Record<string, unknown> | null>(null);
  const [corrData, setCorrData] = useState<Record<string, unknown> | null>(null);
  const [entData, setEntData] = useState<Record<string, unknown> | null>(null);
  const [modData, setModData] = useState<Record<string, unknown> | null>(null);

  const loadTab = async (activeTab: TabId) => {
    setLoading(true);
    try {
      if (activeTab === "reports") {
        setRepData(await api.analyticsReports({ channel, dataset_classification: datasetType }));
      } else if (activeTab === "correlation") {
        setCorrData(await api.analyticsCorrelation({ status: relStatus, entity_type: entityType }));
      } else if (activeTab === "entities") {
        setEntData(await api.analyticsEntities({ entity_type: entityType, dataset_classification: datasetType }));
      } else if (activeTab === "models") {
        setModData(await api.analyticsModels());
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadTab(tab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, channel, datasetType, relStatus, entityType]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Advanced Analytics Center</h1>
          <div className="page-sub">
            Database-aggregated visual exploration across reports, cross-channel correlations, entities, and ML evaluations
          </div>
        </div>
        <button
          className="btn btn-sm"
          onClick={() =>
            void downloadAuthenticatedFile(
              tab === "correlation"
                ? "/exports/relationships/csv"
                : tab === "entities"
                  ? "/exports/entities/csv"
                  : "/exports/reports/csv",
              `crosssignal_${tab}.csv`
            )
          }
        >
          <Download size={14} /> Export Tab Data CSV
        </button>
      </div>

      {/* 4 Tabs */}
      <div className="controls-row" style={{ borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
        <button className={`btn btn-sm ${tab === "reports" ? "btn-primary" : ""}`} onClick={() => setTab("reports")}>
          <BarChart3 size={14} /> Report Analytics
        </button>
        <button className={`btn btn-sm ${tab === "correlation" ? "btn-primary" : ""}`} onClick={() => setTab("correlation")}>
          <GitBranch size={14} /> Correlation Analytics
        </button>
        <button className={`btn btn-sm ${tab === "entities" ? "btn-primary" : ""}`} onClick={() => setTab("entities")}>
          <Network size={14} /> Entity Analytics
        </button>
        <button className={`btn btn-sm ${tab === "models" ? "btn-primary" : ""}`} onClick={() => setTab("models")}>
          <ShieldAlert size={14} /> Model Performance
        </button>
      </div>

      {/* Contextual Filters */}
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="controls-row" style={{ marginBottom: 0 }}>
          {(tab === "reports" || tab === "entities") && (
            <select className="select" value={datasetType} onChange={(e) => setDatasetType(e.target.value)}>
              <option value="all">Public + Synthetic</option>
              <option value="public">Public Dataset Only</option>
              <option value="synthetic">Synthetic Benchmark Only</option>
            </select>
          )}
          {tab === "reports" && (
            <select className="select" value={channel} onChange={(e) => setChannel(e.target.value)}>
              <option value="all">All Channels</option>
              <option value="email">Email</option>
              <option value="sms">SMS</option>
              <option value="call_transcript">Call Transcript</option>
            </select>
          )}
          {tab === "correlation" && (
            <select className="select" value={relStatus} onChange={(e) => setRelStatus(e.target.value)}>
              <option value="all">All Statuses</option>
              <option value="candidate">Candidate</option>
              <option value="confirmed">Confirmed</option>
              <option value="needs_review">Needs Review</option>
              <option value="rejected">Rejected</option>
            </select>
          )}
          {(tab === "correlation" || tab === "entities") && (
            <select className="select" value={entityType} onChange={(e) => setEntityType(e.target.value)}>
              <option value="all">All Entity Types</option>
              <option value="domain">Domain</option>
              <option value="url">URL</option>
              <option value="phone">Phone</option>
              <option value="email">Email</option>
              <option value="organisation">Organisation</option>
            </select>
          )}
          {loading && <span className="muted">Refreshing real SQL aggregations...</span>}
        </div>
      </div>

      {/* TAB A: REPORT ANALYTICS */}
      {tab === "reports" && repData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="muted">Showing {String(repData.record_count)} actual report records</div>
          <div className="grid-2">
            <div className="card">
              <div className="card-title">Reports Over Time (Line)</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <LineChart data={(repData.reports_over_time as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="period" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Line type="monotone" dataKey="total" stroke="#3B82F6" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Channel Distribution (Click slice to filter)</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <PieChart>
                    <Pie
                      data={(repData.channel_distribution as Record<string, unknown>[]) || []}
                      dataKey="count"
                      nameKey="channel"
                      innerRadius={48}
                      outerRadius={80}
                      onClick={(_d, idx) => {
                        const row = ((repData.channel_distribution as { channel?: string }[]) || [])[idx];
                        if (row?.channel) onDrillDownReports(row.channel);
                      }}
                      style={{ cursor: "pointer" }}
                    >
                      {((repData.channel_distribution as Record<string, unknown>[]) || []).map((_, idx) => (
                        <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Suspicious vs Non-Suspicious by Channel (Stacked)</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={(repData.suspicious_by_channel as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="channel" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Legend />
                    <Bar dataKey="suspicious" stackId="a" fill="#EF4444" />
                    <Bar dataKey="non_suspicious" stackId="a" fill="#22C55E" />
                    <Bar dataKey="unscored" stackId="a" fill="#64748B" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Source Distribution Over Time (Stacked Area)</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <AreaChart data={(repData.reports_over_time as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="period" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Legend />
                    <Area type="monotone" dataKey="public" stackId="1" stroke="#3B82F6" fill="rgba(59,130,246,0.35)" />
                    <Area type="monotone" dataKey="synthetic" stackId="1" stroke="#06B6D4" fill="rgba(6,182,212,0.35)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-title">Analysis Pipeline Funnel</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                {((repData.pipeline_funnel as { stage: string; count: number }[]) || []).map((st, idx, arr) => {
                  const maxVal = Math.max(1, arr[0]?.count || 1);
                  return (
                    <div key={st.stage}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem" }}>
                        <span>{st.stage}</span>
                        <strong className="mono">{st.count}</strong>
                      </div>
                      <div className="bar-track">
                        <div
                          className="bar-fill"
                          style={{ width: `${(st.count / maxVal) * 100}%`, background: COLORS[idx % COLORS.length] }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="card">
              <div className="card-title">Report Activity by Day &amp; Hour (Heatmap)</div>
              <div className="muted" style={{ marginBottom: 8 }}>7 days × 24 hours UTC activity density</div>
              <div style={{ display: "grid", gridTemplateColumns: "40px repeat(24, 1fr)", gap: 2, fontSize: "0.68rem" }}>
                {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((dayName, dIdx) => (
                  <div key={dayName} style={{ display: "contents" }}>
                    <div className="muted">{dayName}</div>
                    {Array.from({ length: 24 }, (_, hr) => {
                      const cell = ((repData.day_hour_heatmap as { day_idx: number; hour: number; count: number }[]) || []).find(
                        (c) => c.day_idx === dIdx && c.hour === hr
                      );
                      const cnt = cell?.count || 0;
                      return (
                        <div
                          key={hr}
                          title={`${dayName} ${hr}:00 — ${cnt} report(s)`}
                          style={{
                            height: 16,
                            borderRadius: 2,
                            background: cnt === 0 ? "var(--bg-subtle)" : `rgba(59,130,246,${Math.min(1, 0.25 + cnt * 0.2)})`,
                          }}
                        />
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB B: CORRELATION ANALYTICS */}
      {tab === "correlation" && corrData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="muted">Showing {String(corrData.record_count)} actual relationship records</div>
          <div className="grid-2">
            <div className="card">
              <div className="card-title">Cross-Channel Relationship Heatmap (Click cell to review)</div>
              <div style={{ display: "grid", gridTemplateColumns: "110px repeat(3, 1fr)", gap: 6, marginTop: 12 }}>
                <div />
                {["email", "sms", "call_transcript"].map((c) => (
                  <div key={c} className="muted" style={{ textAlign: "center", fontWeight: 600 }}>{c}</div>
                ))}
                {["email", "sms", "call_transcript"].map((r) => (
                  <div key={r} style={{ display: "contents" }}>
                    <div className="muted" style={{ fontWeight: 600, display: "flex", alignItems: "center" }}>{r}</div>
                    {["email", "sms", "call_transcript"].map((c) => {
                      const cell = ((corrData.channel_heatmap as { row: string; col: string; count: number }[]) || []).find(
                        (x) => x.row === r && x.col === c
                      );
                      const cnt = cell?.count || 0;
                      return (
                        <button
                          key={`${r}-${c}`}
                          onClick={() => onNavigate("correlation")}
                          style={{
                            padding: 14,
                            borderRadius: 8,
                            border: "1px solid var(--border)",
                            background: cnt === 0 ? "var(--bg-subtle)" : `rgba(6,182,212,${Math.min(0.85, 0.15 + cnt * 0.04)})`,
                            fontWeight: 700,
                            cursor: "pointer",
                          }}
                        >
                          {cnt}
                        </button>
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <div className="card-title">
                Relationship Score Distribution Histogram
                <HelpTooltip text="Distribution of deterministic heuristic relationship scores (0–1), not calibrated probabilities." />
              </div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={(corrData.score_histogram as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="range" stroke="var(--text-muted)" fontSize={10} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Bar dataKey="count" fill="#06B6D4" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Candidate vs Confirmed Relationships</div>
              <div style={{ width: "100%", height: 210 }}>
                <ResponsiveContainer>
                  <BarChart data={(corrData.status_breakdown as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="status" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Bar dataKey="count" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Channel → Shared Entity → Cluster Flow (Actual Links)</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8, maxHeight: 210, overflowY: "auto" }}>
                {((corrData.sankey_flows as { channel: string; entity: string; cluster: string; weight: number }[]) || []).length === 0 ? (
                  <div className="muted">No cluster-linked cross-channel flows available yet.</div>
                ) : (
                  ((corrData.sankey_flows as { channel: string; entity: string; cluster: string; weight: number }[]) || []).map((fl, i) => (
                    <div
                      key={i}
                      onClick={() => onNavigate("clusters")}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        padding: "6px 8px",
                        background: "var(--bg-subtle)",
                        borderRadius: 6,
                        fontSize: "0.78rem",
                        cursor: "pointer",
                      }}
                    >
                      <span className="mono">
                        <span className="badge badge-blue">{fl.channel}</span> → {fl.entity} → <strong>{fl.cluster}</strong>
                      </span>
                      <span className="badge badge-cyan">{fl.weight}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB C: ENTITY ANALYTICS */}
      {tab === "entities" && entData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="muted">
            Showing {String(entData.record_count)} distinct normalized entities (repeated appearance ≠ maliciousness)
          </div>
          <div className="grid-2">
            <div className="card">
              <div className="card-title">Top Observed Domains</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={(entData.top_domains as Record<string, unknown>[]) || []} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis type="number" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis type="category" dataKey="value" stroke="var(--text-muted)" fontSize={10} width={130} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Bar
                      dataKey="frequency"
                      fill="#EF4444"
                      style={{ cursor: "pointer" }}
                      onClick={(_d, idx) => {
                        const row = ((entData.top_domains as { id?: number }[]) || [])[idx];
                        if (row?.id) onOpenEntity(row.id);
                      }}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Entity Type Distribution</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <PieChart>
                    <Pie
                      data={(entData.entity_type_distribution as Record<string, unknown>[]) || []}
                      dataKey="count"
                      nameKey="entity_type"
                      innerRadius={45}
                      outerRadius={78}
                    >
                      {((entData.entity_type_distribution as Record<string, unknown>[]) || []).map((_, idx) => (
                        <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Entity Concentration Treemap</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <Treemap
                    data={(entData.treemap_data as Record<string, unknown>[]) || []}
                    dataKey="size"
                    nameKey="name"
                    stroke="var(--bg)"
                    fill="#3B82F6"
                  >
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                  </Treemap>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <div className="card-title">Entity Co-Occurrence Ranking</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8, maxHeight: 220, overflowY: "auto" }}>
                {((entData.entity_cooccurrence as { entity_a: string; entity_b: string; cooccurrences: number }[]) || []).map((co, i) => (
                  <div key={i} style={{ display: "flex", justifyContent: "space-between", padding: "6px 8px", background: "var(--bg-subtle)", borderRadius: 6, fontSize: "0.78rem" }}>
                    <span className="mono">{co.entity_a} ∩ {co.entity_b}</span>
                    <span className="badge badge-blue">{co.cooccurrences} rpts</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB D: MODEL PERFORMANCE */}
      {tab === "models" && modData && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div className="muted">Only actual model evaluation metrics are displayed — no synthetic percentages</div>
            <button
              className="btn btn-primary btn-sm"
              onClick={() =>
                void api.runEvaluation().then(() => void loadTab("models"))
              }
            >
              <Play size={13} /> Run Benchmark Evaluation
            </button>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-title">Classifier Holdout Metrics &amp; Confusion Matrix</div>
              {!(modData.latest_classifier as Record<string, unknown>)?.available ? (
                <div className="muted" style={{ marginTop: 10 }}>
                  Classifier model unavailable. Train the classifier in Analyze → Scam Detection.
                </div>
              ) : (
                (() => {
                  const lc = modData.latest_classifier as Record<string, unknown>;
                  const cm = (lc.metrics as Record<string, Record<string, number>>)?.confusion_matrix;
                  return (
                    <div style={{ marginTop: 10 }}>
                      <div className="muted">Version: <span className="mono">{String(lc.version_tag)}</span></div>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, marginTop: 10 }}>
                        <div className="card" style={{ padding: 8, background: "var(--bg-subtle)" }}><div className="muted">Precision</div><strong>{Number(lc.precision).toFixed(4)}</strong></div>
                        <div className="card" style={{ padding: 8, background: "var(--bg-subtle)" }}><div className="muted">Recall</div><strong>{Number(lc.recall).toFixed(4)}</strong></div>
                        <div className="card" style={{ padding: 8, background: "var(--bg-subtle)" }}><div className="muted">F1-Score</div><strong>{Number(lc.f1_score).toFixed(4)}</strong></div>
                      </div>
                      {cm && (
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 10, textAlign: "center" }}>
                          <div className="card" style={{ padding: 8, background: "rgba(34,197,94,0.12)" }}>TN: <strong>{cm.tn}</strong></div>
                          <div className="card" style={{ padding: 8, background: "rgba(245,158,11,0.12)" }}>FP: <strong>{cm.fp}</strong></div>
                          <div className="card" style={{ padding: 8, background: "rgba(239,68,68,0.12)" }}>FN: <strong>{cm.fn}</strong></div>
                          <div className="card" style={{ padding: 8, background: "rgba(59,130,246,0.12)" }}>TP: <strong>{cm.tp}</strong></div>
                        </div>
                      )}
                    </div>
                  );
                })()
              )}
            </div>

            <div className="card">
              <div className="card-title">Classification Probability Distribution</div>
              <div style={{ width: "100%", height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={(modData.classification_prob_distribution as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="range" stroke="var(--text-muted)" fontSize={10} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} />
                    <Tooltip {...CHART_TOOLTIP_PROPS} />
                    <Bar dataKey="count" fill="#A855F7" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {(modData.benchmark_evaluation as Record<string, unknown>)?.available !== false && (
            <div className="grid-2">
              <div className="card">
                <div className="card-title">Relationship Ablation Study (A vs B vs C)</div>
                <div style={{ width: "100%", height: 230 }}>
                  <ResponsiveContainer>
                    <BarChart data={((modData.benchmark_evaluation as Record<string, unknown>)?.relationship_ablation as Record<string, unknown>[]) || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="method" stroke="var(--text-muted)" fontSize={9} />
                      <YAxis domain={[0, 1]} stroke="var(--text-muted)" fontSize={11} />
                      <Tooltip {...CHART_TOOLTIP_PROPS} />
                      <Legend />
                      <Bar dataKey="precision" fill="#3B82F6" />
                      <Bar dataKey="recall" fill="#06B6D4" />
                      <Bar dataKey="f1_score" fill="#22C55E" />
                      <Bar dataKey="pr_auc" fill="#F59E0B" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="card">
                <div className="card-title">Entity Extraction Performance by Type</div>
                <div style={{ width: "100%", height: 230 }}>
                  <ResponsiveContainer>
                    <BarChart data={((modData.benchmark_evaluation as Record<string, unknown>)?.entity_extraction_evaluation as Record<string, unknown>[]) || []}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                      <XAxis dataKey="entity_type" stroke="var(--text-muted)" fontSize={11} />
                      <YAxis domain={[0, 1]} stroke="var(--text-muted)" fontSize={11} />
                      <Tooltip {...CHART_TOOLTIP_PROPS} />
                      <Legend />
                      <Bar dataKey="precision" fill="#3B82F6" />
                      <Bar dataKey="recall" fill="#06B6D4" />
                      <Bar dataKey="f1_score" fill="#22C55E" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
