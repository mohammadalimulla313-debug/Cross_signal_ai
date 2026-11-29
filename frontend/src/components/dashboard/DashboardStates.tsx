import type { ReactNode } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Briefcase,
  FileText,
  GitBranch,
  Play,
  RefreshCw,
  Shield,
  UploadCloud,
} from "lucide-react";
import type { NavSection } from "../../types";

export function DashboardSkeleton() {
  return (
    <div className="dashboard-stack" aria-busy="true" aria-label="Loading dashboard">
      <div className="card skeleton-block" style={{ height: 74 }} />
      <div className="dashboard-kpi-grid">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="card skeleton-block" style={{ height: 108 }} />
        ))}
      </div>
      <div className="grid-2">
        <div className="card skeleton-block" style={{ height: 290 }} />
        <div className="card skeleton-block" style={{ height: 290 }} />
      </div>
    </div>
  );
}

export function DashboardErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="card" style={{ padding: 28, textAlign: "center" }} role="alert">
      <AlertTriangle size={28} color="var(--warning)" style={{ marginBottom: 8 }} />
      <div style={{ fontWeight: 700, fontSize: "1rem", marginBottom: 6 }}>
        Dashboard Metrics Unavailable
      </div>
      <div className="muted" style={{ maxWidth: 520, margin: "0 auto 14px" }}>
        {message || "Could not retrieve database intelligence metrics from the FastAPI backend."}
      </div>
      <button type="button" className="btn btn-primary btn-sm" onClick={onRetry}>
        <RefreshCw size={14} /> Retry Connection
      </button>
    </div>
  );
}

export function DashboardEmptyState({
  title,
  description,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div style={{ padding: "26px 16px", textAlign: "center" }}>
      <div style={{ fontWeight: 600, fontSize: "0.9rem", marginBottom: 4 }}>{title}</div>
      <div className="muted" style={{ marginBottom: actionLabel ? 12 : 0 }}>{description}</div>
      {actionLabel && onAction && (
        <button type="button" className="btn btn-sm btn-primary" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export function MetricCard({
  label,
  value,
  description,
  icon,
  accentColor,
  badgeText,
  onClick,
}: {
  label: string;
  value: number | string;
  description: string;
  icon: ReactNode;
  accentColor?: string;
  badgeText?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className="card dashboard-kpi-card"
      onClick={onClick}
      aria-label={`${label}: ${value}. ${description}`}
    >
      <div className="dashboard-kpi-top">
        <span className="dashboard-kpi-label">{label}</span>
        <span className="dashboard-kpi-icon" style={{ color: accentColor || "var(--accent)" }}>
          {icon}
        </span>
      </div>
      <div className="dashboard-kpi-val" style={accentColor ? { color: accentColor } : undefined}>
        {value}
      </div>
      <div className="dashboard-kpi-foot">
        <span className="muted">{description}</span>
        {badgeText && <span className="badge badge-neutral">{badgeText}</span>}
      </div>
    </button>
  );
}

export function AnalyticsCard({
  title,
  subtitle,
  actionLabel,
  onAction,
  children,
}: {
  title: string;
  subtitle?: string;
  actionLabel?: string;
  onAction?: () => void;
  children: ReactNode;
}) {
  return (
    <section className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
        <div>
          <div className="card-title" style={{ marginBottom: 2 }}>{title}</div>
          {subtitle && <div className="muted">{subtitle}</div>}
        </div>
        {actionLabel && onAction && (
          <button type="button" className="btn btn-sm" onClick={onAction}>
            {actionLabel} <ArrowUpRight size={13} />
          </button>
        )}
      </div>
      <div style={{ flex: 1, minHeight: 0 }}>{children}</div>
    </section>
  );
}

export function QuickAction({
  onNavigate,
  onRunCorrelation,
  correlating,
}: {
  onNavigate: (sec: NavSection) => void;
  onRunCorrelation: () => void;
  correlating: boolean;
}) {
  const shortcuts: {
    id: string;
    label: string;
    detail: string;
    icon: ReactNode;
    primary?: boolean;
    disabled?: boolean;
    onClick: () => void;
  }[] = [
    {
      id: "upload",
      label: "Upload New Report",
      detail: "Ingest .eml, .txt, .csv",
      icon: <UploadCloud size={15} />,
      primary: true,
      onClick: () => onNavigate("upload"),
    },
    {
      id: "correlate",
      label: correlating ? "Running Correlation..." : "Run Correlation",
      detail: "Score cross-channel pairs",
      icon: <Play size={15} />,
      disabled: correlating,
      onClick: onRunCorrelation,
    },
    {
      id: "graph",
      label: "Explore Evidence Graph",
      detail: "Inspect network links",
      icon: <Shield size={15} />,
      onClick: () => onNavigate("graph"),
    },
    {
      id: "cases",
      label: "Create Investigation",
      detail: "Open forensic case",
      icon: <Briefcase size={15} />,
      onClick: () => onNavigate("cases"),
    },
    {
      id: "pending",
      label: "View Pending Reviews",
      detail: "Confirm or reject links",
      icon: <GitBranch size={15} />,
      onClick: () => onNavigate("correlation"),
    },
    {
      id: "export",
      label: "Generate Investigation Report",
      detail: "Case PDF & CSV exports",
      icon: <FileText size={15} />,
      onClick: () => onNavigate("exports"),
    },
  ];

  return (
    <div className="quick-actions-grid">
      {shortcuts.map((s) => (
        <button
          key={s.id}
          type="button"
          className={`quick-action-btn ${s.primary ? "primary" : ""}`}
          disabled={s.disabled}
          onClick={s.onClick}
        >
          <span className="quick-action-icon">{s.icon}</span>
          <span style={{ textAlign: "left" }}>
            <div style={{ fontWeight: 600, fontSize: "0.82rem" }}>{s.label}</div>
            <div className="muted" style={{ fontSize: "0.73rem" }}>{s.detail}</div>
          </span>
        </button>
      ))}
    </div>
  );
}
