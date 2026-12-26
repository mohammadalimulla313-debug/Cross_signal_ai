import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import HolographicDashboard from "../components/HolographicDashboard_V4";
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

export function OverviewView({ health, onOpenReport, onDrillDownReports, onDataChanged }: Props) {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [channel, setChannel] = useState("all");
  const [lastUpdated, setLastUpdated] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [correlating, setCorrelating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const overview = await api.overview({ channel });
      setData(overview);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load dashboard telemetry");
    } finally {
      setLoading(false);
    }
  }, [channel]);
  useEffect(() => { void load(); }, [load]);

  const handleRunCorrelation = async () => {
    setCorrelating(true);
    setError("");
    try {
      await api.runCorrelation({ min_score: 0.18, limit_reports: 120 });
      await load();
      onDataChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Correlation run failed");
    } finally {
      setCorrelating(false);
    }
  };

  const metrics = data?.metrics;
  return <HolographicDashboard
    metrics={{
      reports: metrics?.total_reports,
      suspicious: metrics?.suspicious_reports,
      indicators: metrics?.total_entities,
      confirmed: metrics?.confirmed_relationships,
      candidates: metrics?.candidate_relationships,
      clusters: metrics?.candidate_clusters,
    }}
    channels={data?.reports_by_channel.map((item) => ({ label: item.channel, value: item.count }))}
    trend={data?.reports_over_time.map((item) => ({ label: item.period, value: item.count }))}
    indicators={data?.top_entities?.map((item) => ({
      label: `${item.entity_type.replaceAll("_", " ")}: ${item.normalized_value}`,
      value: item.frequency,
    }))}
    reports={data?.recent_reports
      ?.filter((report) => report.classification_label === "suspicious")
      .slice(0, 8)
      .map((report) => ({
        id: String(report.id),
        channel: report.channel,
        category: report.classification_label ?? undefined,
        status: report.classification_label ?? undefined,
        source: report.filename,
      }))}
    channelOptions={[
      { label: "All channels", value: "all" },
      ...(data?.filter_options.channels ?? []).map((value) => ({ label: value.toUpperCase(), value })),
    ]}
    activeChannel={channel}
    onChannelChange={setChannel}
    onRefresh={() => void load()}
    onRunCorrelation={() => void handleRunCorrelation()}
    onOpenReport={(id) => onOpenReport(Number(id))}
    onViewReports={() => onDrillDownReports(channel)}
    loading={loading}
    correlating={correlating}
    error={error || null}
    updatedLabel={lastUpdated
      ? `Live backend telemetry · updated ${lastUpdated}${health?.ml_model_available ? ` · correlation model ${health.ml_model_version ?? "available"}` : ""}`
      : "Live backend telemetry"}
  />;
}
