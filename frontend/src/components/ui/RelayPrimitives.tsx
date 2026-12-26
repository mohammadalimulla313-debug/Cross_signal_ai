import type { ReactNode } from "react";
import { AlertTriangle, Inbox } from "lucide-react";

export type BadgeTone = "lime" | "success" | "warning" | "danger" | "neutral";

const BADGE_STYLES: Record<BadgeTone, { bg: string; border: string; text: string }> = {
  lime: {
    bg: "rgba(163, 230, 53, 0.12)",
    border: "rgba(163, 230, 53, 0.35)",
    text: "#bef264",
  },
  success: {
    bg: "rgba(34, 197, 94, 0.12)",
    border: "rgba(34, 197, 94, 0.35)",
    text: "#4ade80",
  },
  warning: {
    bg: "rgba(245, 158, 11, 0.12)",
    border: "rgba(245, 158, 11, 0.35)",
    text: "#fbbf24",
  },
  danger: {
    bg: "rgba(239, 68, 68, 0.12)",
    border: "rgba(239, 68, 68, 0.35)",
    text: "#f87171",
  },
  neutral: {
    bg: "rgba(161, 167, 179, 0.1)",
    border: "var(--border)",
    text: "var(--text-secondary)",
  },
};

export function StatusBadge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: BadgeTone;
}) {
  const s = BADGE_STYLES[tone];
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "0.35rem",
        padding: "0.15rem 0.5rem",
        borderRadius: "4px",
        fontSize: "0.72rem",
        fontWeight: 500,
        letterSpacing: "0.02em",
        fontFamily: '"JetBrains Mono", monospace',
        backgroundColor: s.bg,
        border: `1px solid ${s.border}`,
        color: s.text,
        whiteSpace: "nowrap",
      }}
    >
      {children}
    </span>
  );
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`card ${className}`}
      style={{
        backgroundColor: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "6px",
        padding: "1rem 1.125rem",
        boxShadow: "var(--shadow-card)",
      }}
    >
      {(title || actions) && (
        <div
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
            gap: "0.75rem",
            marginBottom: "0.85rem",
            paddingBottom: "0.65rem",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <div>
            {title && (
              <h3
                style={{
                  margin: 0,
                  fontSize: "0.88rem",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  letterSpacing: "-0.01em",
                }}
              >
                {title}
              </h3>
            )}
            {subtitle && (
              <p
                style={{
                  margin: "0.2rem 0 0",
                  fontSize: "0.76rem",
                  color: "var(--text-muted)",
                }}
              >
                {subtitle}
              </p>
            )}
          </div>
          {actions && <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "neutral",
  onClick,
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: BadgeTone;
  onClick?: () => void;
}) {
  const accentColor =
    tone === "lime"
      ? "#a3e635"
      : tone === "danger"
        ? "#f87171"
        : tone === "warning"
          ? "#fbbf24"
          : tone === "success"
            ? "#4ade80"
            : "var(--text-primary)";

  return (
    <div
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
      style={{
        backgroundColor: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "6px",
        padding: "0.9rem 1rem",
        cursor: onClick ? "pointer" : "default",
        display: "flex",
        flexDirection: "column",
        gap: "0.35rem",
      }}
    >
      <span
        style={{
          fontSize: "0.72rem",
          fontWeight: 500,
          textTransform: "uppercase",
          letterSpacing: "0.06em",
          color: "var(--text-muted)",
        }}
      >
        {label}
      </span>
      <span
        style={{
          fontSize: "1.55rem",
          fontWeight: 600,
          fontFamily: '"JetBrains Mono", monospace',
          color: accentColor,
          lineHeight: 1.15,
        }}
      >
        {value}
      </span>
      {hint && (
        <span style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>{hint}</span>
      )}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "0.75rem",
        marginBottom: "1rem",
      }}
    >
      <div>
        <h2
          style={{
            margin: 0,
            fontSize: "1.15rem",
            fontWeight: 600,
            color: "var(--text-primary)",
            letterSpacing: "-0.015em",
          }}
        >
          {title}
        </h2>
        {subtitle && (
          <p style={{ margin: "0.2rem 0 0", fontSize: "0.8rem", color: "var(--text-muted)" }}>
            {subtitle}
          </p>
        )}
      </div>
      {actions && <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>{actions}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div
      style={{
        border: "1px dashed var(--border)",
        borderRadius: "6px",
        padding: "2rem 1.25rem",
        textAlign: "center",
        backgroundColor: "var(--surface)",
      }}
    >
      <Inbox size={24} style={{ color: "var(--text-muted)", marginBottom: "0.5rem" }} />
      <div style={{ fontSize: "0.9rem", fontWeight: 600, color: "var(--text-primary)" }}>{title}</div>
      <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", margin: "0.35rem auto 0", maxWidth: "420px" }}>
        {description}
      </p>
      {action && <div style={{ marginTop: "0.85rem" }}>{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "0.75rem",
        padding: "0.75rem 1rem",
        borderRadius: "6px",
        backgroundColor: "rgba(239, 68, 68, 0.1)",
        border: "1px solid rgba(239, 68, 68, 0.35)",
        color: "#fca5a5",
        fontSize: "0.82rem",
        marginBottom: "1rem",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
        <AlertTriangle size={16} />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}
