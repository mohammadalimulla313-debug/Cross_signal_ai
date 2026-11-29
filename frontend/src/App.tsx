import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bookmark,
  BookOpen,
  Briefcase,
  ChevronDown,
  ChevronRight,
  Clock,
  Command,
  Cpu,
  Database,
  FileSearch,
  FileText,
  GitBranch,
  Globe,
  HardDrive,
  Layers,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Moon,
  Network,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  Sun,
  UploadCloud,
  User,
} from "lucide-react";
import { api, getStoredToken, setStoredToken } from "./api";
import { CommandPalette, type PaletteAction } from "./components/CommandPalette";
import { GlossaryModal } from "./components/HelpTooltip";
import type { HealthStatus, NavSection, UserAccount } from "./types";
import { AdvancedAnalyticsView } from "./views/AdvancedAnalyticsView";
import { AuditLogsView } from "./views/AuditLogsView";
import { CasesView } from "./views/CasesView";
import { ClustersView } from "./views/ClustersView";
import { CorrelationView } from "./views/CorrelationView";
import { DatasetsView } from "./views/DatasetsView";
import { EntityIntelligenceView } from "./views/EntityIntelligenceView";
import { EvidenceExplorerView } from "./views/EvidenceExplorerView";
import { EvidenceGraphView } from "./views/EvidenceGraphView";
import { ExportsView } from "./views/ExportsView";
import { GlobalSearchView } from "./views/GlobalSearchView";
import { IntelligenceView } from "./views/IntelligenceView";
import { InvestigationWorkspaceView } from "./views/InvestigationWorkspaceView";
import { NotificationsView } from "./views/NotificationsView";
import { OverviewView } from "./views/OverviewView";
import { PerformanceView } from "./views/PerformanceView";
import { ReportAnalysisView } from "./views/ReportAnalysisView";
import { SavedViewsView } from "./views/SavedViewsView";
import { ScamDetectionView } from "./views/ScamDetectionView";
import { SettingsView } from "./views/SettingsView";
import { SystemHealthView } from "./views/SystemHealthView";
import { TimelineView } from "./views/TimelineView";
import { UploadView } from "./views/UploadView";

interface NavGroup {
  group: string;
  items: { id: NavSection; label: string; tip: string; icon: typeof Activity }[];
}

// Simplified 6-Section Information Architecture
const NAV_GROUPS: NavGroup[] = [
  {
    group: "OVERVIEW",
    items: [
      { id: "overview", label: "Dashboard", tip: "Executive SOC intelligence overview", icon: Activity },
      { id: "notifications", label: "Recent Activity", tip: "Alerts and system notifications", icon: Bell },
      { id: "health", label: "System Status", tip: "Subsystem availability & DB backups", icon: HardDrive },
    ],
  },
  {
    group: "ANALYZE",
    items: [
      { id: "upload", label: "Upload Reports", tip: "Guided 7-step upload & analysis workflow", icon: UploadCloud },
      { id: "analysis", label: "All Reports", tip: "Browse and inspect report details", icon: FileSearch },
      { id: "detection", label: "Scam Detection", tip: "TF-IDF + Logistic Regression classifier", icon: Cpu },
    ],
  },
  {
    group: "INVESTIGATE",
    items: [
      { id: "correlation", label: "Relationships", tip: "Cross-channel link scoring & decisions", icon: GitBranch },
      { id: "entities", label: "Entity Explorer", tip: "Normalized URLs, domains, phones & emails", icon: Network },
      { id: "graph", label: "Evidence Graph", tip: "Interactive Cytoscape.js network", icon: Shield },
      { id: "clusters", label: "Incident Clusters", tip: "Machine-suggested vs confirmed groups", icon: Layers },
      { id: "timeline", label: "Timeline", tip: "Chronological event explorer", icon: Clock },
      { id: "evidence", label: "Evidence Library", tip: "SHA-256 verification & custody logs", icon: ShieldCheck },
    ],
  },
  {
    group: "CASES",
    items: [
      { id: "cases", label: "All Cases", tip: "Create & manage investigation cases", icon: Briefcase },
      { id: "workspace", label: "Active Investigations", tip: "Unified case workbench", icon: LayoutDashboard },
      { id: "views", label: "Saved Views", tip: "Reusable investigation filters", icon: Bookmark },
    ],
  },
  {
    group: "INTELLIGENCE & ANALYTICS",
    items: [
      { id: "analytics", label: "Advanced Analytics", tip: "4-tab Recharts data visualization center", icon: BarChart3 },
      { id: "intelligence", label: "Threat Intelligence", tip: "URLhaus indicator enrichment", icon: Globe },
      { id: "performance", label: "Model Performance", tip: "Benchmark metrics & ablation study", icon: Activity },
      { id: "datasets", label: "Dataset Insights", tip: "Public vs synthetic dataset separation", icon: Database },
    ],
  },
  {
    group: "ADMINISTRATION",
    items: [
      { id: "exports", label: "Reports & Exports", tip: "Custom PDF builder & CSV downloads", icon: FileText },
      { id: "audit", label: "Audit Logs", tip: "Security & analyst audit trail", icon: Lock },
      { id: "settings", label: "Settings", tip: "Users, thresholds & theme settings", icon: Settings },
    ],
  },
];

function getInitialTheme(): "dark" | "light" {
  const saved = localStorage.getItem("crosssignal_theme");
  if (saved === "dark" || saved === "light") return saved;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function App() {
  const [user, setUser] = useState<UserAccount | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [loginEmail, setLoginEmail] = useState("investigator@crosssignal.ai");
  const [loginPassword, setLoginPassword] = useState("Investigator@123");
  const [loginError, setLoginError] = useState("");

  const [section, setSection] = useState<NavSection>("overview");
  const [theme, setTheme] = useState<"dark" | "light">(getInitialTheme);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  // Keep primary OVERVIEW & ANALYZE expanded by default; collapse secondary groups until clicked
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({
    ADMINISTRATION: true,
  });
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [glossaryOpen, setGlossaryOpen] = useState(false);

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthFailed, setHealthFailed] = useState(false);
  const [globalQuery, setGlobalQuery] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [selectedReportId, setSelectedReportId] = useState<number | null>(null);
  const [reportChannelFilter, setReportChannelFilter] = useState<string>("all");
  const [selectedEntityId, setSelectedEntityId] = useState<number | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<number | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("crosssignal_theme", theme);
  }, [theme]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    const onUnauth = () => {
      setStoredToken(null);
      setUser(null);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("crosssignal:unauthorized", onUnauth);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("crosssignal:unauthorized", onUnauth);
    };
  }, []);

  const refreshHealth = () => {
    void api
      .health()
      .then((res) => {
        setHealth(res);
        setHealthFailed(false);
      })
      .catch(() => {
        setHealth(null);
        setHealthFailed(true);
      });
  };

  useEffect(() => {
    refreshHealth();
    const tok = getStoredToken();
    if (!tok) {
      setAuthChecking(false);
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => setStoredToken(null))
      .finally(() => setAuthChecking(false));
  }, []);

  const performLogin = async (email: string, pwd: string) => {
    setLoginError("");
    try {
      const res = await api.login(email, pwd);
      setStoredToken(res.access_token);
      setUser(res.user);
      refreshHealth();
    } catch (e) {
      setLoginError(e instanceof Error ? e.message : "Authentication failed");
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setStoredToken(null);
    setUser(null);
  };

  const paletteActions: PaletteAction[] = useMemo(
    () => [
      ...NAV_GROUPS.flatMap((g) =>
        g.items.map((item) => ({
          id: item.id,
          label: `${item.label} — ${item.tip}`,
          category: g.group,
          section: item.id,
          onTrigger: () => setSection(item.id),
        }))
      ),
      {
        id: "glossary",
        label: "Open Investigator Glossary",
        category: "HELP",
        onTrigger: () => setGlossaryOpen(true),
      },
    ],
    []
  );

  const activeGroup =
    NAV_GROUPS.find((g) => g.items.some((i) => i.id === section))?.group || "INTELLIGENCE";
  const activeLabel =
    NAV_GROUPS.flatMap((g) => g.items).find((i) => i.id === section)?.label ||
    (section === "search" ? "Global Search" : "Overview");

  if (authChecking) {
    return <div className="login-shell">Verifying CrossSignal AI session...</div>;
  }

  if (!user) {
    return (
      <div className="login-shell">
        <div className="card" style={{ width: "min(450px, 95vw)", padding: 26 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 14 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <div className="brand-badge">
                <Shield size={18} />
              </div>
              <div>
                <h1 style={{ margin: 0, fontSize: "1.15rem" }}>CrossSignal AI</h1>
                <div className="muted">Explainable Scam Intelligence &amp; Forensics</div>
              </div>
            </div>
            <div className="segmented-theme" role="group" aria-label="Color theme">
              <button
                type="button"
                className={`segmented-theme-btn ${theme === "light" ? "active" : ""}`}
                aria-pressed={theme === "light"}
                onClick={() => setTheme("light")}
              >
                <Sun size={13} /> Light
              </button>
              <button
                type="button"
                className={`segmented-theme-btn ${theme === "dark" ? "active" : ""}`}
                aria-pressed={theme === "dark"}
                onClick={() => setTheme("dark")}
              >
                <Moon size={13} /> Dark
              </button>
            </div>
          </div>

          {healthFailed && (
            <div className="alert-banner alert-error">
              Backend API is offline at <span className="mono">/api</span>. Start FastAPI with:{" "}
              <span className="mono">python -m uvicorn backend.app.main:app --reload --port 8000</span>
            </div>
          )}
          {loginError && <div className="alert-banner alert-error">{loginError}</div>}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void performLogin(loginEmail, loginPassword);
            }}
            style={{ display: "flex", flexDirection: "column", gap: 10 }}
          >
            <input className="input" type="email" placeholder="Email" value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} />
            <input className="input" type="password" placeholder="Password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} />
            <button className="btn btn-primary" type="submit">Sign In</button>
          </form>

          <div style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
            <div className="muted" style={{ marginBottom: 8 }}>Quick Role-Based Demo Sign-In</div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <button className="btn btn-sm" onClick={() => void performLogin("investigator@crosssignal.ai", "Investigator@123")}>
                Lead Investigator
              </button>
              <button className="btn btn-sm" onClick={() => void performLogin("admin@crosssignal.ai", "Admin@123")}>
                Administrator
              </button>
              <button className="btn btn-sm" onClick={() => void performLogin("viewer@crosssignal.ai", "Viewer@123")}>
                SOC Viewer
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="layout-shell app-shell">
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} actions={paletteActions} />
      <GlossaryModal open={glossaryOpen} onClose={() => setGlossaryOpen(false)} />

      <aside className={`sidebar ${sidebarOpen ? "open" : ""} ${sidebarCollapsed ? "collapsed" : ""}`}>
        <div className="sidebar-brand">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="brand-badge">
              <Shield size={18} />
            </div>
            {!sidebarCollapsed && (
              <div>
                <div style={{ fontWeight: 700, fontSize: "0.94rem" }}>CrossSignal AI</div>
                <div className="muted" style={{ fontSize: "0.71rem" }}>Scam Intelligence</div>
              </div>
            )}
          </div>
          <button className="btn btn-sm" onClick={() => setSidebarCollapsed((c) => !c)} title="Toggle sidebar">
            {sidebarCollapsed ? "»" : "«"}
          </button>
        </div>

        {NAV_GROUPS.map((grp) => {
          const isCollapsed = !!collapsedGroups[grp.group];
          return (
            <div key={grp.group}>
              {!sidebarCollapsed && (
                <div
                  className="nav-group-label"
                  onClick={() =>
                    setCollapsedGroups((prev) => ({ ...prev, [grp.group]: !prev[grp.group] }))
                  }
                >
                  <span>{grp.group}</span>
                  {isCollapsed ? <ChevronRight size={12} /> : <ChevronDown size={12} />}
                </div>
              )}
              {!isCollapsed && (
                <nav className="nav-list">
                  {grp.items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <button
                        key={item.id}
                        className={`nav-item ${section === item.id ? "active" : ""}`}
                        title={item.tip}
                        onClick={() => {
                          setSection(item.id);
                          setSidebarOpen(false);
                        }}
                      >
                        <Icon size={15} />
                        {!sidebarCollapsed && <span>{item.label}</span>}
                      </button>
                    );
                  })}
                </nav>
              )}
            </div>
          );
        })}
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button className="btn btn-sm mobile-menu-btn" onClick={() => setSidebarOpen((o) => !o)} aria-label="Menu">
              <Menu size={16} />
            </button>

            <span className="muted" style={{ fontSize: "0.79rem" }}>
              {activeGroup} / <strong>{activeLabel}</strong>
            </span>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!globalQuery.trim()) return;
                setSubmittedSearch(globalQuery.trim());
                setSection("search");
              }}
              style={{ display: "flex", gap: 6 }}
            >
              <input
                className="input"
                style={{ width: 190 }}
                placeholder="Search indicators..."
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
              />
              <button className="btn btn-sm" type="submit" aria-label="Search">
                <Search size={13} />
              </button>
            </form>

            <button className="btn btn-sm" onClick={() => setPaletteOpen(true)} title="Command Palette">
              <Command size={13} /> Ctrl+K
            </button>
          </div>

          {/* Quick Actions + Status + Theme + Profile */}
          <div className="topbar-right">
            <button className="btn btn-primary btn-sm" onClick={() => setSection("upload")}>
              + Upload
            </button>
            <button className="btn btn-sm" onClick={() => setSection("correlation")}>
              Review Links
            </button>
            <button className="btn btn-sm" onClick={() => setSection("cases")}>
              {selectedCaseId ? `Case #${selectedCaseId}` : "New Case"}
            </button>
            <button className="btn btn-sm" onClick={() => setGlossaryOpen(true)} title="Investigator Glossary">
              <BookOpen size={13} /> Glossary
            </button>

            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setSection("health")}
              title="System Health Status"
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: health?.status === "ok" ? "var(--success)" : "var(--warning)",
                }}
              />
              {health?.status === "ok" ? "API OK" : "Status"}
            </button>

            <button className="btn btn-sm" onClick={() => setSection("notifications")} aria-label="Notifications">
              <Bell size={14} />
              {Number(health?.counts.unread_notifications || 0) > 0 && (
                <span className="badge badge-red">{health?.counts.unread_notifications}</span>
              )}
            </button>

            <div className="segmented-theme" role="group" aria-label="Color theme">
              <button
                type="button"
                className={`segmented-theme-btn ${theme === "light" ? "active" : ""}`}
                aria-pressed={theme === "light"}
                aria-label="Switch to Light theme"
                onClick={() => setTheme("light")}
              >
                <Sun size={13} /> Light
              </button>
              <button
                type="button"
                className={`segmented-theme-btn ${theme === "dark" ? "active" : ""}`}
                aria-pressed={theme === "dark"}
                aria-label="Switch to Dark theme"
                onClick={() => setTheme("dark")}
              >
                <Moon size={13} /> Dark
              </button>
            </div>

            <span className="badge badge-blue">
              <User size={12} /> {user.role}
            </span>

            <button className="btn btn-sm" onClick={() => void handleLogout()} title="Sign Out">
              <LogOut size={14} />
            </button>
          </div>
        </header>

        <main className="page-body">
          {section === "overview" && (
            <OverviewView
              health={health}
              userName={user.full_name}
              onNavigate={setSection}
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
              onDrillDownReports={(ch) => {
                setReportChannelFilter(ch || "all");
                setSection("analysis");
              }}
            />
          )}
          {section === "search" && (
            <GlobalSearchView
              initialQuery={submittedSearch}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
              onOpenCase={(cid) => {
                setSelectedCaseId(cid);
                setSection("cases");
              }}
            />
          )}
          {section === "notifications" && (
            <NotificationsView
              onNavigate={setSection}
              onRefresh={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "upload" && (
            <UploadView
              onDataChanged={refreshHealth}
              onNavigate={setSection}
              onReportUploaded={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
            />
          )}
          {section === "analysis" && (
            <ReportAnalysisView
              selectedReportId={selectedReportId}
              initialChannelFilter={reportChannelFilter}
              onSelectReport={setSelectedReportId}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
            />
          )}
          {section === "detection" && <ScamDetectionView />}
          {section === "entities" && (
            <EntityIntelligenceView
              selectedEntityId={selectedEntityId}
              onSelectEntity={setSelectedEntityId}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "correlation" && (
            <CorrelationView
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "graph" && (
            <EvidenceGraphView
              theme={theme}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
            />
          )}
          {section === "clusters" && (
            <ClustersView
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "timeline" && (
            <TimelineView
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "evidence" && (
            <EvidenceExplorerView
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "cases" && (
            <CasesView
              selectedCaseId={selectedCaseId}
              onSelectCase={setSelectedCaseId}
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "workspace" && (
            <InvestigationWorkspaceView
              selectedCaseId={selectedCaseId}
              onSelectCase={setSelectedCaseId}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                setSection("analysis");
              }}
            />
          )}
          {section === "views" && <SavedViewsView onApplyView={(sec) => setSection(sec)} />}
          {section === "analytics" && (
            <AdvancedAnalyticsView
              onNavigate={setSection}
              onDrillDownReports={(ch) => {
                setReportChannelFilter(ch || "all");
                setSection("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                setSection("entities");
              }}
            />
          )}
          {section === "intelligence" && <IntelligenceView />}
          {section === "performance" && <PerformanceView />}
          {section === "datasets" && <DatasetsView onDataChanged={refreshHealth} />}
          {section === "exports" && <ExportsView />}
          {section === "health" && <SystemHealthView />}
          {section === "audit" && <AuditLogsView />}
          {section === "settings" && (
            <SettingsView theme={theme} onChangeTheme={setTheme} user={user} health={health} />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
