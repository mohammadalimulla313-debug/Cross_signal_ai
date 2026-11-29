import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardOverview, NavSection } from "../../types";
import { AnalyticsCard, DashboardEmptyState } from "./DashboardStates";

export const DASHBOARD_TOOLTIP_PROPS = {
  contentStyle: {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: 8,
    color: "var(--text-primary)",
    boxShadow: "var(--shadow-card)",
  },
  labelStyle: { color: "var(--text-secondary)", fontWeight: 600, marginBottom: 2 },
  itemStyle: { color: "var(--text-primary)", fontSize: "0.78rem" },
};

const CHANNEL_COLORS: Record<string, string> = {
  email: "#06B6D4",
  sms: "#3B82F6",
  call_transcript: "#22C55E",
};

const REL_STATUS_COLORS: Record<string, string> = {
  candidate: "#3B82F6",
  confirmed: "#22C55E",
  needs_review: "#F59E0B",
  rejected: "#EF4444",
};

function formatChannelLabel(ch: string): string {
  if (ch === "call_transcript") return "Call Transcripts";
  if (ch === "sms") return "SMS";
  if (ch === "email") return "Email";
  return ch;
}

export function ThreatActivityChart({
  data,
  totalReports,
  onDeepAnalytics,
  onUpload,
}: {
  data: DashboardOverview["reports_over_time"];
  totalReports: number;
  onDeepAnalytics: () => void;
  onUpload: () => void;
}) {
  return (
    <AnalyticsCard
      title="Threat Activity Overview"
      subtitle={`Report volume, suspicious flags & relationship activity (${totalReports} records)`}
      actionLabel="Deep Analytics"
      onAction={onDeepAnalytics}
    >
      {data.length === 0 ? (
        <DashboardEmptyState
          title="No timestamped threat activity"
          description="Upload scam reports or adjust the date filter to view chronological activity."
          actionLabel="Upload Report"
          onAction={onUpload}
        />
      ) : (
        <div style={{ width: "100%", height: 240 }}>
          <ResponsiveContainer>
            <AreaChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="period" stroke="var(--text-muted)" fontSize={11} />
              <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
              <Tooltip {...DASHBOARD_TOOLTIP_PROPS} />
              <Legend wrapperStyle={{ fontSize: "0.75rem", color: "var(--text-secondary)" }} />
              <Area
                type="monotone"
                dataKey="count"
                name="Total Reports"
                stroke="#3B82F6"
                fill="rgba(59, 130, 246, 0.22)"
                strokeWidth={2}
              />
              <Area
                type="monotone"
                dataKey="suspicious"
                name="Suspicious"
                stroke="#EF4444"
                fill="rgba(239, 68, 68, 0.16)"
                strokeWidth={2}
              />
              <Area
                type="monotone"
                dataKey="relationships"
                name="Relationships"
                stroke="#06B6D4"
                fill="rgba(6, 182, 212, 0.16)"
                strokeWidth={2}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </AnalyticsCard>
  );
}

export function ChannelDistributionChart({
  channels,
  onSelectChannel,
}: {
  channels: DashboardOverview["reports_by_channel"];
  onSelectChannel: (channel?: string) => void;
}) {
  const total = channels.reduce((acc, c) => acc + c.count, 0);
  const enriched = channels.map((c) => ({
    ...c,
    displayName: formatChannelLabel(c.channel),
    pct: total > 0 ? ((c.count / total) * 100).toFixed(1) : "0.0",
  }));

  return (
    <AnalyticsCard
      title="Channel Distribution"
      subtitle="Email, SMS & Call Transcript share — click a slice to filter reports"
      actionLabel="View Reports"
      onAction={() => onSelectChannel()}
    >
      {enriched.length === 0 || total === 0 ? (
        <DashboardEmptyState
          title="No channel distribution available"
          description="Ingest reports across Email, SMS, or Call Transcripts to compare coverage."
        />
      ) : (
        <div className="channel-donut-layout">
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie
                  data={enriched}
                  dataKey="count"
                  nameKey="displayName"
                  innerRadius={54}
                  outerRadius={84}
                  paddingAngle={3}
                  style={{ cursor: "pointer" }}
                  onClick={(_d, idx) => {
                    const row = enriched[idx];
                    if (row?.channel) onSelectChannel(row.channel);
                  }}
                >
                  {enriched.map((entry) => (
                    <Cell key={entry.channel} fill={CHANNEL_COLORS[entry.channel] || "#64748B"} />
                  ))}
                </Pie>
                <Tooltip
                  {...DASHBOARD_TOOLTIP_PROPS}
                  formatter={(val: unknown, name: unknown) => {
                    const n = Number(val) || 0;
                    const pct = total > 0 ? ((n / total) * 100).toFixed(1) : "0.0";
                    return [`${n} (${pct}%)`, String(name)];
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="channel-legend-list">
            {enriched.map((c) => (
              <button
                key={c.channel}
                type="button"
                className="channel-legend-row"
                onClick={() => onSelectChannel(c.channel)}
              >
                <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <span
                    className="legend-dot"
                    style={{ background: CHANNEL_COLORS[c.channel] || "#64748B" }}
                  />
                  <span>{c.displayName}</span>
                </span>
                <span className="mono">
                  <strong>{c.count}</strong>{" "}
                  <span className="muted">({c.pct}%)</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </AnalyticsCard>
  );
}

export function RelationshipStatusChart({
  statusCounts,
  crossChannelStats,
  onNavigate,
}: {
  statusCounts: { status: string; count: number }[];
  crossChannelStats: DashboardOverview["cross_channel_stats"];
  onNavigate: (sec: NavSection) => void;
}) {
  const labelMap: Record<string, string> = {
    candidate: "Candidate",
    confirmed: "Confirmed",
    needs_review: "Pending Review",
    rejected: "Rejected",
  };
  const chartData = statusCounts.map((s) => ({
    ...s,
    name: labelMap[s.status] || s.status,
  }));
  const totalRels = chartData.reduce((acc, x) => acc + x.count, 0);

  return (
    <AnalyticsCard
      title="Cross-Channel Relationship Overview"
      subtitle="Candidate vs confirmed, pending review & rejected links (heuristic scoring aids)"
      actionLabel="Open Correlation"
      onAction={() => onNavigate("correlation")}
    >
      {totalRels === 0 && crossChannelStats.length === 0 ? (
        <DashboardEmptyState
          title="No cross-channel relationships scored yet"
          description="Run Correlation to detect shared infrastructure and semantic links across reports."
          actionLabel="Go to Correlation"
          onAction={() => onNavigate("correlation")}
        />
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ width: "100%", height: 185 }}>
            <ResponsiveContainer>
              <BarChart data={chartData} margin={{ top: 6, right: 8, left: -14, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={11} />
                <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                <Tooltip {...DASHBOARD_TOOLTIP_PROPS} />
                <Bar
                  dataKey="count"
                  name="Relationships"
                  radius={[5, 5, 0, 0]}
                  style={{ cursor: "pointer" }}
                  onClick={() => onNavigate("correlation")}
                >
                  {chartData.map((row) => (
                    <Cell key={row.status} fill={REL_STATUS_COLORS[row.status] || "#3B82F6"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          {crossChannelStats.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {crossChannelStats.slice(0, 6).map((cs) => (
                <button
                  key={cs.channel_pair}
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onNavigate("correlation")}
                >
                  <span className="mono">{cs.channel_pair}</span>
                  <span className="badge badge-cyan">{cs.count}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </AnalyticsCard>
  );
}
