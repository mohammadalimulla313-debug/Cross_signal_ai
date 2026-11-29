import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  Clock,
  FileText,
  GitBranch,
  Globe,
  RefreshCw,
  ShieldAlert,
  UploadCloud,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardOverview, NavSection } from "../../types";
import { DASHBOARD_TOOLTIP_PROPS } from "./DashboardCharts";
import { AnalyticsCard, DashboardEmptyState } from "./DashboardStates";

export function DashboardHeader({
  userName,
  channel,
  channels,
  dateFrom,
  dateTo,
  loading,
  lastUpdated,
  onChannelChange,
  onDateFromChange,
  onDateToChange,
  onRefresh,
  onUpload,
}: {
  userName?: string;
  channel: string;
  channels: string[];
  dateFrom: string;
  dateTo: string;
  loading: boolean;
  lastUpdated: string;
  onChannelChange: (c: string) => void;
  onDateFromChange: (d: string) => void;
  onDateToChange: (d: string) => void;
  onRefresh: () => void;
  onUpload: () => void;
}) {
  const todayStr = new Date().toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });

  return (
    <div className="dashboard-header-card card">
      <div>
        <div className="dashboard-kicker">
          <Calendar size={13} /> {todayStr}
          {lastUpdated && <span className="muted">· Refreshed {lastUpdated}</span>}
        </div>
        <h1 className="page-title" style={{ marginTop: 2 }}>
          {userName ? `Welcome back, ${userName}` : "CrossSignal AI Security Operations"}
        </h1>
        <div className="page-sub">
          Explainable cross-channel scam intelligence across Email, SMS &amp; Call Transcripts
        </div>
      </div>

      <div className="controls-row" style={{ marginBottom: 0 }}>
        <select
          className="select"
          aria-label="Filter dashboard by channel"
          value={channel}
          onChange={(e) => onChannelChange(e.target.value)}
        >
          <option value="all">All Channels</option>
          {channels.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <input
          type="date"
          className="input"
          aria-label="Filter start date"
          value={dateFrom}
          onChange={(e) => onDateFromChange(e.target.value)}
        />
        <input
          type="date"
          className="input"
          aria-label="Filter end date"
          value={dateTo}
          onChange={(e) => onDateToChange(e.target.value)}
        />
        <button type="button" className="btn btn-sm" onClick={onRefresh} disabled={loading}>
          <RefreshCw size={13} /> {loading ? "Refreshing..." : "Refresh"}
        </button>
        <button type="button" className="btn btn-primary btn-sm" onClick={onUpload}>
          <UploadCloud size={14} /> Upload Report
        </button>
      </div>
    </div>
  );
}

export function InvestigationPriorityPanel({
  priorities,
  priorityQueue,
  onNavigate,
}: {
  priorities: NonNullable<DashboardOverview["investigation_priorities"]>;
  priorityQueue: NonNullable<DashboardOverview["priority_queue"]>;
  onNavigate: (sec: NavSection) => void;
}) {
  return (
    <AnalyticsCard
      title="Investigation Priorities"
      subtitle="Actionable alerts and unreviewed cross-channel leads derived from SQL records"
      actionLabel="Review Queue"
      onAction={() => onNavigate("correlation")}
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {priorities.map((item) => {
          const badgeCls =
            item.severity === "critical"
              ? "badge-red"
              : item.severity === "warning"
                ? "badge-amber"
                : item.severity === "info"
                  ? "badge-cyan"
                  : "badge-green";
          return (
            <button
              key={item.key}
              type="button"
              className="priority-row-btn"
              onClick={() => onNavigate(item.target_section || "correlation")}
            >
              <div style={{ textAlign: "left" }}>
                <div style={{ fontWeight: 600, fontSize: "0.82rem" }}>{item.title}</div>
                <div className="muted" style={{ fontSize: "0.74rem" }}>{item.detail}</div>
              </div>
              <span className={`badge ${badgeCls}`}>{item.count}</span>
            </button>
          );
        })}

        {priorityQueue.length > 0 && (
          <div style={{ marginTop: 4, paddingTop: 8, borderTop: "1px solid var(--border)" }}>
            <div className="muted" style={{ marginBottom: 6, fontWeight: 600, fontSize: "0.73rem" }}>
              TOP CANDIDATE PAIRS AWAITING ANALYST REVIEW
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {priorityQueue.slice(0, 3).map((pq) => (
                <button
                  key={pq.id}
                  type="button"
                  className="priority-pair-btn"
                  onClick={() => onNavigate("correlation")}
                >
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {pq.report_a_uid} ↔ {pq.report_b_uid}{" "}
                    <span className="muted" style={{ fontWeight: 400 }}>({pq.channel_pair})</span>
                  </span>
                  <span className={`badge ${pq.priority_tier === "high" ? "badge-red" : "badge-amber"}`}>
                    Score {(pq.overall_score * 100).toFixed(0)}/100
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </AnalyticsCard>
  );
}

export function SecondaryAnalyticsGrid({
  domains,
  phones,
  organisations,
  scamCategories,
  caseStatusCounts,
  recentInvestigations,
  onOpenEntity,
  onNavigate,
}: {
  domains: DashboardOverview["frequent_domains"];
  phones: NonNullable<DashboardOverview["frequent_phones"]>;
  organisations: NonNullable<DashboardOverview["frequent_organisations"]>;
  scamCategories: DashboardOverview["scam_categories"];
  caseStatusCounts: NonNullable<DashboardOverview["investigation_status_counts"]>;
  recentInvestigations: DashboardOverview["recent_investigations"];
  onOpenEntity: (entityId: number) => void;
  onNavigate: (sec: NavSection) => void;
}) {
  const [indTab, setIndTab] = useState<"domains" | "phones" | "orgs">("domains");

  const activeIndicators =
    indTab === "domains"
      ? domains.slice(0, 6).map((d) => ({
          id: d.id,
          label: d.domain,
          freq: d.frequency,
          common: d.is_common_indicator,
          typeLabel: "domain",
        }))
      : indTab === "phones"
        ? phones.slice(0, 6).map((p) => ({
            id: p.id,
            label: p.value,
            freq: p.frequency,
            common: p.is_common_indicator,
            typeLabel: "phone",
          }))
        : organisations.slice(0, 6).map((o) => ({
            id: o.id,
            label: o.value,
            freq: o.frequency,
            common: o.is_common_indicator,
            typeLabel: "organisation",
          }));

  return (
    <div className="grid-3">
      {/* 1. Domains, Phones & Organisations */}
      <AnalyticsCard
        title="Observed Indicator Intelligence"
        subtitle="Frequency indicates repetition across reports, not proof of maliciousness"
        actionLabel="Explorer"
        onAction={() => onNavigate("entities")}
      >
        <div className="controls-row" style={{ marginBottom: 8 }}>
          <button
            type="button"
            className={`btn btn-sm ${indTab === "domains" ? "btn-primary" : ""}`}
            onClick={() => setIndTab("domains")}
          >
            Domains ({domains.length})
          </button>
          <button
            type="button"
            className={`btn btn-sm ${indTab === "phones" ? "btn-primary" : ""}`}
            onClick={() => setIndTab("phones")}
          >
            Phones ({phones.length})
          </button>
          <button
            type="button"
            className={`btn btn-sm ${indTab === "orgs" ? "btn-primary" : ""}`}
            onClick={() => setIndTab("orgs")}
          >
            Orgs ({organisations.length})
          </button>
        </div>

        {activeIndicators.length === 0 ? (
          <DashboardEmptyState
            title="No indicators extracted"
            description="No entities of this type found in stored reports."
          />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {activeIndicators.map((ent) => (
              <button
                key={ent.id}
                type="button"
                className="priority-pair-btn"
                onClick={() => onOpenEntity(ent.id)}
              >
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6, minWidth: 0 }}>
                  <Globe size={13} color="var(--accent-secondary)" />
                  <span className="mono" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {ent.label}
                  </span>
                </span>
                <span className={`badge ${ent.common ? "badge-amber" : "badge-blue"}`}>
                  {ent.freq}× {ent.common ? "common" : "rare"}
                </span>
              </button>
            ))}
          </div>
        )}
      </AnalyticsCard>

      {/* 2. Scam Category Distribution */}
      <AnalyticsCard
        title="Scam Category Distribution"
        subtitle="Observed thematic categories across ingested messages"
        actionLabel="Reports"
        onAction={() => onNavigate("analysis")}
      >
        {scamCategories.length === 0 ? (
          <DashboardEmptyState
            title="No scam categories recorded"
            description="Upload or classify reports to see category distribution."
          />
        ) : (
          <div style={{ width: "100%", height: 215 }}>
            <ResponsiveContainer>
              <BarChart data={scamCategories.slice(0, 6)} layout="vertical" margin={{ left: 10, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                <YAxis type="category" dataKey="category" stroke="var(--text-muted)" fontSize={10} width={96} />
                <Tooltip {...DASHBOARD_TOOLTIP_PROPS} />
                <Bar
                  dataKey="count"
                  name="Reports"
                  fill="#3B82F6"
                  radius={[0, 4, 4, 0]}
                  style={{ cursor: "pointer" }}
                  onClick={() => onNavigate("analysis")}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </AnalyticsCard>

      {/* 3. Investigation Status Distribution & Recent Cases */}
      <AnalyticsCard
        title="Investigation Status Distribution"
        subtitle="Active forensic cases and workflow progress"
        actionLabel="Cases"
        onAction={() => onNavigate("cases")}
      >
        {caseStatusCounts.length === 0 && recentInvestigations.length === 0 ? (
          <DashboardEmptyState
            title="No investigation cases yet"
            description="Create a case to group related reports and generate PDF reports."
            actionLabel="New Case"
            onAction={() => onNavigate("cases")}
          />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {caseStatusCounts.map((st) => (
                <span key={st.status} className="badge badge-blue">
                  {st.status}: {st.count}
                </span>
              ))}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {recentInvestigations.slice(0, 4).map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className="priority-pair-btn"
                  onClick={() => onNavigate("workspace")}
                >
                  <span style={{ textAlign: "left", minWidth: 0 }}>
                    <div className="mono" style={{ fontWeight: 600 }}>{c.case_uid}</div>
                    <div className="muted" style={{ fontSize: "0.74rem", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {c.title}
                    </div>
                  </span>
                  <span className="badge badge-cyan">{c.status}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </AnalyticsCard>
    </div>
  );
}

function getActivityIcon(evType: string) {
  const t = evType.toLowerCase();
  if (t.includes("decision") || t.includes("confirm")) return <CheckCircle2 size={14} color="var(--success)" />;
  if (t.includes("fail") || t.includes("error")) return <AlertCircle size={14} color="var(--danger)" />;
  if (t.includes("relationship") || t.includes("correlat")) return <GitBranch size={14} color="var(--accent-secondary)" />;
  if (t.includes("suspicious")) return <ShieldAlert size={14} color="var(--warning)" />;
  if (t.includes("upload") || t.includes("ingest")) return <UploadCloud size={14} color="var(--accent)" />;
  return <Clock size={14} color="var(--accent)" />;
}

export function ActivityFeed({
  timelineEvents,
  recentReports,
  onOpenReport,
  onNavigate,
}: {
  timelineEvents: DashboardOverview["activity_timeline"];
  recentReports: NonNullable<DashboardOverview["recent_reports"]>;
  onOpenReport: (reportId: number) => void;
  onNavigate: (sec: NavSection) => void;
}) {
  return (
    <div className="grid-2">
      <AnalyticsCard
        title="Recent Investigation Activity"
        subtitle="Uploads, analysis, relationships & analyst decisions from the timeline log"
        actionLabel="Full Timeline"
        onAction={() => onNavigate("timeline")}
      >
        {timelineEvents.length === 0 ? (
          <DashboardEmptyState
            title="No recorded activity events"
            description="Events appear here as reports are uploaded and relationships are reviewed."
          />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {timelineEvents.slice(0, 6).map((ev) => (
              <button
                key={ev.id}
                type="button"
                className="activity-feed-row"
                onClick={() => (ev.report_id ? onOpenReport(ev.report_id) : onNavigate("timeline"))}
              >
                <span className="activity-icon-wrap">{getActivityIcon(ev.event_type)}</span>
                <div style={{ flex: 1, minWidth: 0, textAlign: "left" }}>
                  <div style={{ fontSize: "0.81rem", fontWeight: 500 }}>{ev.title}</div>
                  <div className="muted" style={{ fontSize: "0.73rem" }}>
                    {new Date(ev.timestamp).toLocaleString()} · {ev.date_source}
                  </div>
                </div>
                <ArrowUpRight size={13} color="var(--text-muted)" />
              </button>
            ))}
          </div>
        )}
      </AnalyticsCard>

      <AnalyticsCard
        title="Latest Ingested Reports"
        subtitle="Click any report to inspect original text, entity offsets & classification"
        actionLabel="All Reports"
        onAction={() => onNavigate("analysis")}
      >
        {recentReports.length === 0 ? (
          <DashboardEmptyState
            title="No reports ingested yet"
            description="Upload Email, SMS, or Call Transcript files to start."
            actionLabel="Upload"
            onAction={() => onNavigate("upload")}
          />
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {recentReports.slice(0, 6).map((r) => (
              <button
                key={r.id}
                type="button"
                className="activity-feed-row"
                onClick={() => onOpenReport(r.id)}
              >
                <span className="activity-icon-wrap">
                  {r.classification_label === "suspicious" ? (
                    <AlertTriangle size={14} color="var(--danger)" />
                  ) : (
                    <FileText size={14} color="var(--accent)" />
                  )}
                </span>
                <div style={{ flex: 1, minWidth: 0, textAlign: "left" }}>
                  <div className="mono" style={{ fontSize: "0.8rem", fontWeight: 600 }}>
                    {r.report_uid} · {r.channel}
                  </div>
                  <div className="muted" style={{ fontSize: "0.73rem", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {r.filename}
                  </div>
                </div>
                <span
                  className={`badge ${
                    r.classification_label === "suspicious"
                      ? "badge-red"
                      : r.classification_label === "non_suspicious"
                        ? "badge-green"
                        : "badge-neutral"
                  }`}
                >
                  {r.classification_label || "unscored"}
                </span>
              </button>
            ))}
          </div>
        )}
      </AnalyticsCard>
    </div>
  );
}
