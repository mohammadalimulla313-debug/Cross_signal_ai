import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Briefcase,
  Clock,
  FileText,
  GitBranch,
  Layers,
} from "lucide-react";
import { api } from "../api";
import {
  ChannelDistributionChart,
  RelationshipStatusChart,
  ThreatActivityChart,
} from "../components/dashboard/DashboardCharts";
import {
  ActivityFeed,
  DashboardHeader,
  InvestigationPriorityPanel,
  SecondaryAnalyticsGrid,
} from "../components/dashboard/DashboardPanels";
import {
  AnalyticsCard,
  DashboardEmptyState,
  DashboardErrorState,
  DashboardSkeleton,
  MetricCard,
  QuickAction,
} from "../components/dashboard/DashboardStates";
import type { DashboardOverview, HealthStatus, NavSection } from "../types";

interface Props {
  health: HealthStatus | null;
  userName?: string;
  onNavigate: (sec: NavSection) => void;
  onOpenReport: (reportId: number) => void;
  onOpenEntity: (entityId: number) => void;
  onDrillDownReports: (channel?: string) => void;
  onDataChanged?: () => void;
}

export function OverviewView({
  health,
  userName,
  onNavigate,
  onOpenReport,
  onOpenEntity,
  onDrillDownReports,
  onDataChanged,
}: Props) {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [channel, setChannel] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [lastUpdated, setLastUpdated] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [correlating, setCorrelating] = useState(false);
  const [actionBanner, setActionBanner] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.overview({
        channel,
        date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
        date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
      });
      setData(res);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load dashboard summary");
    } finally {
      setLoading(false);
    }
  }, [channel, dateFrom, dateTo]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRunCorrelation = async () => {
    setCorrelating(true);
    setActionBanner("");
    try {
      const res = await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      setActionBanner(
        `Correlation finished: evaluated ${res.pairs_evaluated} report pairs and persisted ${res.relationships_saved} candidate relationships.`
      );
      await load();
      onDataChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Correlation failed");
    } finally {
      setCorrelating(false);
    }
  };

  if (loading && !data) {
    return <DashboardSkeleton />;
  }

  if (error && !data) {
    return <DashboardErrorState message={error} onRetry={() => void load()} />;
  }

  if (!data) {
    return (
      <DashboardEmptyState
        title="No dashboard intelligence available"
        description="Upload reports across Email, SMS, or Call Transcripts to begin."
        actionLabel="Go to Upload Center"
        onAction={() => onNavigate("upload")}
      />
    );
  }

  const m = data.metrics;
  const relStatusCounts =
    data.relationship_status_counts || [
      { status: "candidate", count: Math.max(0, (m.candidate_relationships ?? m.pending_investigations) - m.confirmed_relationships) },
      { status: "confirmed", count: m.confirmed_relationships },
      { status: "needs_review", count: m.pending_investigations },
      { status: "rejected", count: 0 },
    ];

  return (
    <div className="dashboard-stack">
      {/* A. TOP HEADER */}
      <DashboardHeader
        userName={userName}
        channel={channel}
        channels={data.filter_options.channels}
        dateFrom={dateFrom}
        dateTo={dateTo}
        loading={loading}
        lastUpdated={lastUpdated}
        onChannelChange={setChannel}
        onDateFromChange={setDateFrom}
        onDateToChange={setDateTo}
        onRefresh={() => void load()}
        onUpload={() => onNavigate("upload")}
      />

      {error && <div className="alert-banner alert-error">{error}</div>}
      {actionBanner && <div className="alert-banner alert-success">{actionBanner}</div>}

      {/* B. KPI METRIC ROW (6 compact cards) */}
      <section className="dashboard-kpi-grid" aria-label="Key Threat Intelligence Metrics">
        <MetricCard
          label="Total Reports"
          value={m.total_reports}
          description="Email, SMS & Call Transcripts"
          icon={<FileText size={16} />}
          onClick={() => onNavigate("analysis")}
        />
        <MetricCard
          label="Suspicious Reports"
          value={m.suspicious_reports}
          description="ML-flagged suspicious items"
          icon={<AlertTriangle size={16} />}
          accentColor="var(--danger)"
          onClick={() => onNavigate("analysis")}
        />
        <MetricCard
          label="Cross-Channel Links"
          value={m.candidate_relationships ?? m.confirmed_relationships + m.pending_investigations}
          description="Scored indicator pairs"
          icon={<GitBranch size={16} />}
          accentColor="var(--accent-secondary)"
          onClick={() => onNavigate("correlation")}
        />
        <MetricCard
          label="Active Investigations"
          value={m.active_cases ?? data.recent_investigations.length}
          description="Open forensic cases"
          icon={<Briefcase size={16} />}
          onClick={() => onNavigate("cases")}
        />
        <MetricCard
          label="Pending Reviews"
          value={m.pending_investigations}
          description="Awaiting analyst decision"
          icon={<Clock size={16} />}
          accentColor="var(--warning)"
          onClick={() => onNavigate("correlation")}
        />
        <MetricCard
          label="Incident Clusters"
          value={m.candidate_clusters}
          description="Suggested & confirmed groups"
          icon={<Layers size={16} />}
          accentColor="var(--success)"
          onClick={() => onNavigate("clusters")}
        />
      </section>

      {/* C. MAIN INTELLIGENCE ANALYTICS */}
      <div className="grid-2">
        <ThreatActivityChart
          data={data.reports_over_time}
          totalReports={m.total_reports}
          onDeepAnalytics={() => onNavigate("analytics")}
          onUpload={() => onNavigate("upload")}
        />
        <ChannelDistributionChart
          channels={data.reports_by_channel}
          onSelectChannel={onDrillDownReports}
        />
      </div>

      {/* D. CROSS-CHANNEL INTELLIGENCE SECTION */}
      <div className="grid-2">
        <RelationshipStatusChart
          statusCounts={relStatusCounts}
          crossChannelStats={data.cross_channel_stats}
          onNavigate={onNavigate}
        />
        <InvestigationPriorityPanel
          priorities={data.investigation_priorities || []}
          priorityQueue={data.priority_queue || []}
          onNavigate={onNavigate}
        />
      </div>

      {/* E. SECONDARY ANALYTICS */}
      <SecondaryAnalyticsGrid
        domains={data.frequent_domains}
        phones={data.frequent_phones || []}
        organisations={data.frequent_organisations || []}
        scamCategories={data.scam_categories}
        caseStatusCounts={data.investigation_status_counts || []}
        recentInvestigations={data.recent_investigations}
        onOpenEntity={onOpenEntity}
        onNavigate={onNavigate}
      />

      {/* F. RECENT ACTIVITY */}
      <ActivityFeed
        timelineEvents={data.activity_timeline}
        recentReports={data.recent_reports || []}
        onOpenReport={onOpenReport}
        onNavigate={onNavigate}
      />

      {/* G. QUICK ACTIONS & SUBSYSTEM STATUS */}
      <div className="grid-2">
        <AnalyticsCard
          title="Quick Actions"
          subtitle="Direct workflows for ingestion, correlation, graph forensics & case reporting"
        >
          <QuickAction
            onNavigate={onNavigate}
            onRunCorrelation={() => void handleRunCorrelation()}
            correlating={correlating}
          />
        </AnalyticsCard>

        <AnalyticsCard
          title="Subsystem Health Status"
          subtitle="Honest backend & ML/TI readiness (no placeholder green states)"
          actionLabel="System Health"
          onAction={() => onNavigate("health")}
        >
          {!health?.subsystems ? (
            <div className="muted">Health telemetry unavailable.</div>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 8 }}>
              {Object.entries(health.subsystems).map(([k, v]) => (
                <div
                  key={k}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "8px 10px",
                    borderRadius: 8,
                    background: "var(--surface-elevated)",
                    border: "1px solid var(--border)",
                    fontSize: "0.79rem",
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6, textTransform: "capitalize" }}>
                    <Activity size={13} color={v.status === "available" ? "var(--success)" : "var(--warning)"} />
                    {k.replace("_", " ")}
                  </span>
                  <span
                    className={`badge ${
                      v.status === "available"
                        ? "badge-green"
                        : v.status === "not_configured"
                          ? "badge-amber"
                          : "badge-red"
                    }`}
                  >
                    {v.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </AnalyticsCard>
      </div>
    </div>
  );
}
