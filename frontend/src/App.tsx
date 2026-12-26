import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  GitBranch,
  Layers,
  LogOut,
  Menu,
  Network,
  ScanSearch,
  Settings,
  X,
} from "lucide-react";
import CrossSignalMark from "./assets/CrossSignalMark.svg";
import { SignalBackdrop } from "./components/SignalBackdrop";
import { api, getStoredToken, setStoredToken } from "./api";
import { DigitalLockAuth, type AuthMode } from "./components/DigitalLockAuth";
import { StatusBadge } from "./components/ui/RelayPrimitives";
import type { HealthStatus, NavSection, UserAccount } from "./types";
import { CasesView } from "./views/CasesView";
import { ClustersView } from "./views/ClustersView";
import { CorrelationView } from "./views/CorrelationView";
import { DatasetsView } from "./views/DatasetsView";
import { EntityIntelligenceView } from "./views/EntityIntelligenceView";
import { EvidenceExplorerView } from "./views/EvidenceExplorerView";
import { EvidenceGraphView } from "./views/EvidenceGraphView";
import { IntelligenceView } from "./views/IntelligenceView";
import { InvestigationWorkspaceView } from "./views/InvestigationWorkspaceView";
import { OverviewView } from "./views/OverviewView";
import { PerformanceView } from "./views/PerformanceView";
import { ReportAnalysisView } from "./views/ReportAnalysisView";
import { ScamDetectionView } from "./views/ScamDetectionView";
import { SettingsView } from "./views/SettingsView";
import { TimelineView } from "./views/TimelineView";
import { UploadView } from "./views/UploadView";

interface PrimaryNavItem {
  id: NavSection;
  label: string;
  icon: typeof Activity;
  subViews?: { id: NavSection; label: string }[];
}

const PRIMARY_NAV: PrimaryNavItem[] = [
  { id: "overview", label: "Dashboard", icon: Activity },
  {
    id: "upload",
    label: "Threat Scanner",
    icon: ScanSearch,
    subViews: [
      { id: "upload", label: "Scanner" },
      { id: "analysis", label: "All Reports" },
    ],
  },
  {
    id: "entities",
    label: "Indicator Analysis",
    icon: Network,
    subViews: [
      { id: "entities", label: "Entities" },
      { id: "intelligence", label: "Threat Intel" },
      { id: "evidence", label: "Evidence" },
    ],
  },
  {
    id: "correlation",
    label: "Threat Correlation",
    icon: GitBranch,
    subViews: [
      { id: "correlation", label: "Correlations" },
      { id: "graph", label: "Evidence Graph" },
      { id: "timeline", label: "Timeline" },
    ],
  },
  {
    id: "clusters",
    label: "Scam Campaigns",
    icon: Layers,
    subViews: [
      { id: "clusters", label: "Clusters" },
      { id: "cases", label: "Cases" },
      { id: "workspace", label: "Workspace" },
    ],
  },
  {
    id: "detection",
    label: "Model Evaluation",
    icon: BarChart3,
    subViews: [
      { id: "detection", label: "Classifier" },
      { id: "performance", label: "Performance" },
      { id: "datasets", label: "Datasets" },
    ],
  },
];

function getInitialTheme(): "dark" | "light" {
  const saved = localStorage.getItem("crosssignal_theme");
  if (saved === "dark" || saved === "light") return saved;
  return "dark";
}

function getActiveGroup(section: NavSection): PrimaryNavItem | undefined {
  return PRIMARY_NAV.find(
    (item) => item.id === section || item.subViews?.some((sub) => sub.id === section)
  );
}

export function App() {
  const [user, setUser] = useState<UserAccount | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [authError, setAuthError] = useState("");
  const initialAuthMode: AuthMode =
    window.location.hash === "#login" ||
    new URLSearchParams(window.location.search).get("mode") === "login"
      ? "login"
      : "signup";

  const [section, setSection] = useState<NavSection>("overview");
  const [navOpen, setNavOpen] = useState(false);
  const [pageMotion, setPageMotion] = useState<"a" | "b" | "">("");
  const [signalSweep, setSignalSweep] = useState(false);
  const [navIndicator, setNavIndicator] = useState({ left: 0, width: 0, visible: false });
  const [subnavIndicator, setSubnavIndicator] = useState({ left: 0, width: 0, visible: false });
  const primaryNavItemsRef = useRef<HTMLDivElement>(null);
  const subnavItemsRef = useRef<HTMLDivElement>(null);
  const motionCounter = useRef(0);
  const outgoingSnapshot = useRef<HTMLElement | null>(null);
  const outgoingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sweepTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">(getInitialTheme);

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthFailed, setHealthFailed] = useState(false);
  const [selectedReportId, setSelectedReportId] = useState<number | null>(null);
  const [reportChannelFilter, setReportChannelFilter] = useState<string>("all");
  const [selectedEntityId, setSelectedEntityId] = useState<number | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<number | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("crosssignal_theme", theme);
  }, [theme]);

  useLayoutEffect(() => {
    const updateIndicator = () => {
      const container = primaryNavItemsRef.current;
      const activeItem = container?.querySelector<HTMLElement>(".primary-nav-item.active");
      if (!container || !activeItem || !activeItem.offsetParent) {
        setNavIndicator((current) => current.visible ? { ...current, visible: false } : current);
        return;
      }
      const next = { left: activeItem.offsetLeft, width: activeItem.offsetWidth, visible: true };
      setNavIndicator((current) => current.left === next.left && current.width === next.width && current.visible
        ? current
        : next);
    };
    updateIndicator();
    window.addEventListener("resize", updateIndicator);
    return () => window.removeEventListener("resize", updateIndicator);
  }, [section, navOpen]);

  useLayoutEffect(() => {
    const updateIndicator = () => {
      const container = subnavItemsRef.current;
      const activeItem = container?.querySelector<HTMLElement>("button.active");
      if (!container || !activeItem || !activeItem.offsetParent) {
        setSubnavIndicator((current) => current.visible ? { ...current, visible: false } : current);
        return;
      }
      const next = { left: activeItem.offsetLeft, width: activeItem.offsetWidth, visible: true };
      setSubnavIndicator((current) => current.left === next.left && current.width === next.width && current.visible
        ? current
        : next);
    };
    updateIndicator();
    window.addEventListener("resize", updateIndicator);
    return () => window.removeEventListener("resize", updateIndicator);
  }, [section]);

  useEffect(() => {
    const onUnauth = () => {
      setStoredToken(null);
      setUser(null);
      setAuthError("Session expired. Please sign in again.");
    };
    window.addEventListener("crosssignal:unauthorized", onUnauth);
    return () => window.removeEventListener("crosssignal:unauthorized", onUnauth);
  }, []);

  const refreshHealth = async () => {
    try {
      const h = await api.health();
      setHealth(h);
      setHealthFailed(false);
    } catch {
      setHealthFailed(true);
    }
  };

  const navigateTo = (nextSection: NavSection) => {
    if (nextSection === section) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const main = document.querySelector<HTMLElement>(".workspace-main");
    const currentPage = main?.querySelector<HTMLElement>(".workspace-page-transition:not(.workspace-page-outgoing)");

    if (outgoingTimer.current) clearTimeout(outgoingTimer.current);
    outgoingSnapshot.current?.remove();
    outgoingSnapshot.current = null;

    if (!reducedMotion && main && currentPage) {
      const pageRect = currentPage.getBoundingClientRect();
      const mainRect = main.getBoundingClientRect();
      const snapshot = currentPage.cloneNode(true) as HTMLElement;
      snapshot.classList.add("workspace-page-outgoing");
      snapshot.classList.remove("workspace-page-motion-a", "workspace-page-motion-b", "has-signal-sweep");
      snapshot.removeAttribute("id");
      snapshot.querySelectorAll("[id]").forEach((element) => element.removeAttribute("id"));
      snapshot.style.top = `${pageRect.top - mainRect.top}px`;
      snapshot.style.left = `${pageRect.left - mainRect.left}px`;
      snapshot.style.width = `${pageRect.width}px`;
      snapshot.style.height = `${pageRect.height}px`;
      snapshot.setAttribute("aria-hidden", "true");
      snapshot.inert = true;
      main.appendChild(snapshot);
      outgoingSnapshot.current = snapshot;
      outgoingTimer.current = setTimeout(() => {
        snapshot.remove();
        if (outgoingSnapshot.current === snapshot) outgoingSnapshot.current = null;
      }, 330);
    }

    if (sweepTimer.current) clearTimeout(sweepTimer.current);
    if (reducedMotion) {
      setPageMotion("");
      setSignalSweep(false);
    } else {
      motionCounter.current += 1;
      setPageMotion(motionCounter.current % 2 === 0 ? "b" : "a");
      setSignalSweep(true);
      sweepTimer.current = setTimeout(() => {
        setSignalSweep(false);
        setPageMotion("");
      }, 450);
    }
    setSection(nextSection);
  };

  useEffect(() => () => {
    if (outgoingTimer.current) clearTimeout(outgoingTimer.current);
    if (sweepTimer.current) clearTimeout(sweepTimer.current);
    outgoingSnapshot.current?.remove();
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        void refreshHealth();
      })
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  const handleLogin = async (email: string, password: string) => {
    setAuthError("");
    try {
      const res = await api.login(email, password);
      setStoredToken(res.access_token);
      setUser(res.user);
      void refreshHealth();
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Login failed");
    }
  };

  const handleSignup = async (payload: {
    full_name: string;
    email: string;
    password: string;
    confirm_password: string;
  }) => {
    setAuthError("");
    try {
      const res = await api.signup(payload);
      setStoredToken(res.access_token);
      setUser(res.user);
      void refreshHealth();
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Signup failed");
    }
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // Ignore network errors on logout
    }
    setStoredToken(null);
    setUser(null);
  };

  if (authChecking) {
    return (
      <div
        style={{
          minHeight: "100vh",
          display: "grid",
          placeItems: "center",
          backgroundColor: "var(--app-bg)",
          color: "var(--text-secondary)",
          fontSize: "0.85rem",
        }}
      >
        Verifying analyst session...
      </div>
    );
  }

  if (!user) {
    return (
      <DigitalLockAuth
        healthFailed={healthFailed}
        initialMode={initialAuthMode}
        onLogin={handleLogin}
        onSignup={handleSignup}
        authError={authError}
        onClearError={() => setAuthError("")}
      />
    );
  }

  const activeGroup = getActiveGroup(section);
  const activeTitle =
    section === "settings" ? "Settings" : activeGroup?.label ?? "Dashboard";

  return (
    <div
      className="app-shell cinematic-shell"
    >
      <SignalBackdrop placement="dashboard" />
      <div className="app-workspace">
        <header className="cinema-header">
          <div className="header-brand"><img className="dashboard-brand-mark" src={CrossSignalMark} alt="" /><span>CrossSignal <em>AI</em></span></div>
          <nav className={`primary-nav${navOpen ? " is-open" : ""}`} aria-label="Primary navigation">
            <button
              type="button"
              className="primary-nav-toggle"
              aria-expanded={navOpen}
              aria-controls="primary-nav-items"
              onClick={() => setNavOpen((open) => !open)}
            >
              {navOpen ? <X size={17} /> : <Menu size={17} />}
              <span>{navOpen ? "Close menu" : "Menu"}</span>
            </button>
            <div className="primary-nav-items" id="primary-nav-items" ref={primaryNavItemsRef}>
            <span className="primary-nav-indicator" aria-hidden="true" style={{ left: navIndicator.left, width: navIndicator.width, opacity: navIndicator.visible ? 1 : 0 }} />
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              const isActive = section === item.id || Boolean(item.subViews?.some((sub) => sub.id === section));
              return (
                <button key={item.id} type="button" className={`primary-nav-item ${isActive ? "active" : ""}`} aria-current={isActive ? "page" : undefined} onClick={() => { navigateTo(item.id); setNavOpen(false); }}>
                  <Icon size={15} strokeWidth={1.8} /><span>{item.label}</span>
                </button>
              );
            })}
            </div>
          </nav>
          <div className="header-controls">
            {healthFailed ? <StatusBadge tone="danger">API OFFLINE</StatusBadge> : health ? <StatusBadge tone="lime">API ONLINE</StatusBadge> : <StatusBadge tone="neutral">CONNECTING</StatusBadge>}
            <button type="button" className={`header-icon-button ${section === "settings" ? "active" : ""}`} onClick={() => navigateTo("settings")} aria-label="Settings" title="Settings"><Settings size={17} /></button>
            <button type="button" className="account-control" onClick={() => void handleLogout()} title={`Sign out ${user.full_name || user.email}`} aria-label={`Sign out ${user.full_name || user.email}`}><span className="account-avatar">{(user.full_name || user.email).slice(0, 1).toUpperCase()}</span><span className="account-name">{user.full_name || user.email}</span><LogOut size={14} /></button>
          </div>
        </header>
        {activeGroup?.subViews && <div className="subnav-row"><span>{activeTitle}</span><div className="subnav-items" ref={subnavItemsRef}><span className="subnav-indicator" aria-hidden="true" style={{ left: subnavIndicator.left, width: subnavIndicator.width, opacity: subnavIndicator.visible ? 1 : 0 }} />{activeGroup.subViews.map((sub) => <button key={sub.id} type="button" className={section === sub.id ? "active" : ""} onClick={() => navigateTo(sub.id)}>{sub.label}</button>)}</div></div>}
        <main className="workspace-main">
          <div className={`workspace-page-transition${pageMotion ? ` workspace-page-motion-${pageMotion}` : ""}${signalSweep ? " has-signal-sweep" : ""}`}>
          {section === "overview" && (
            <OverviewView
              health={health}
              userName={user.full_name}
              onNavigate={navigateTo}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                navigateTo("entities");
              }}
              onDrillDownReports={(ch) => {
                setReportChannelFilter(ch || "all");
                navigateTo("analysis");
              }}
              onDataChanged={refreshHealth}
            />
          )}
          {section === "upload" && (
            <UploadView
              onReportUploaded={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
              onDataChanged={() => {
                void refreshHealth();
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                navigateTo("entities");
              }}
              onNavigate={navigateTo}
            />
          )}
          {section === "analysis" && (
            <ReportAnalysisView
              selectedReportId={selectedReportId}
              initialChannelFilter={reportChannelFilter}
              onSelectReport={setSelectedReportId}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                navigateTo("entities");
              }}
            />
          )}
          {section === "entities" && (
            <EntityIntelligenceView
              selectedEntityId={selectedEntityId}
              onSelectEntity={setSelectedEntityId}
              onNavigate={navigateTo}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
            />
          )}
          {section === "intelligence" && <IntelligenceView />}
          {section === "evidence" && (
            <EvidenceExplorerView
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
            />
          )}
          {section === "correlation" && (
            <CorrelationView
              onNavigate={navigateTo}
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
            />
          )}
          {section === "graph" && (
            <EvidenceGraphView
              theme={theme}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
              onOpenEntity={(eid) => {
                setSelectedEntityId(eid);
                navigateTo("entities");
              }}
            />
          )}
          {section === "timeline" && (
            <TimelineView
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
            />
          )}
          {section === "clusters" && (
            <ClustersView
              onNavigate={navigateTo}
              onDataChanged={refreshHealth}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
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
                navigateTo("analysis");
              }}
            />
          )}
          {section === "workspace" && (
            <InvestigationWorkspaceView
              selectedCaseId={selectedCaseId}
              onSelectCase={setSelectedCaseId}
              onOpenReport={(rid) => {
                setSelectedReportId(rid);
                navigateTo("analysis");
              }}
            />
          )}
          {section === "detection" && <ScamDetectionView />}
          {section === "performance" && <PerformanceView />}
          {section === "datasets" && <DatasetsView onDataChanged={refreshHealth} />}
          {section === "settings" && (
            <SettingsView theme={theme} onChangeTheme={setTheme} user={user} health={health} />
          )}
          </div>
        </main>
      </div>
    </div>
  );
}
export default App;
