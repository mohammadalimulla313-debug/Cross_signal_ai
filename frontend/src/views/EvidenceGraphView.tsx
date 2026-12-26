import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape from "cytoscape";
import {
  Building2,
  Download,
  Eye,
  EyeOff,
  FileText,
  Focus,
  Globe,
  Image,
  Link2,
  Mail,
  Maximize2,
  MessageSquare,
  Minimize2,
  Phone,
  RefreshCw,
  RotateCcw,
  Search,
  SlidersHorizontal,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { api } from "../api";
import {
  buildLayoutOptions,
  formatNodeLabel,
  getGraphThemePalette,
  GRAPH_NODE_VISUALS,
  makeNodeIconUri,
  type GraphLayoutMode,
} from "../components/graph/graphVisuals";
import { RelationshipInspector } from "../components/graph/RelationshipInspector";
import type { GraphResponse, IncidentCluster, RelationshipRecord } from "../types";

interface Props {
  theme: "dark" | "light";
  onOpenReport: (reportId: number) => void;
  onOpenEntity: (entityId: number) => void;
}

type LabelMode = "key" | "all" | "none";
type LabelSize = "sm" | "md" | "lg";

const FILTER_NODES: { key: string; label: string; icon: typeof FileText }[] = [
  { key: "report", label: "Reports", icon: FileText },
  { key: "sms", label: "SMS", icon: MessageSquare },
  { key: "email", label: "Email", icon: Mail },
  { key: "call", label: "Call", icon: Phone },
  { key: "domain", label: "Domains", icon: Globe },
  { key: "url", label: "URLs", icon: Link2 },
  { key: "phone", label: "Phones", icon: Phone },
  { key: "email_address", label: "Email Addr", icon: Mail },
  { key: "organisation", label: "Orgs", icon: Building2 },
];

const ALL_FILTER_KEYS = FILTER_NODES.map((f) => f.key);

const FONT_SIZE_MAP: Record<LabelSize, number> = { sm: 11, md: 13, lg: 15 };

export function EvidenceGraphView({ theme, onOpenReport, onOpenEntity }: Props) {
  const workspaceRef = useRef<HTMLDivElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);

  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [clusters, setClusters] = useState<IncidentCluster[]>([]);
  const [selectedClusterId, setSelectedClusterId] = useState<string>("all");
  const [relStatus, setRelStatus] = useState<string>("all");
  const [enabledTypes, setEnabledTypes] = useState<string[]>(ALL_FILTER_KEYS);
  const [layoutMode, setLayoutMode] = useState<GraphLayoutMode>("force");
  const [searchQuery, setSearchQuery] = useState("");
  const [keyboardNodeId, setKeyboardNodeId] = useState("");
  const [focusMode, setFocusMode] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [labelMode, setLabelMode] = useState<LabelMode>("key");
  const [labelSize, setLabelSize] = useState<LabelSize>("md");
  const [zoomPct, setZoomPct] = useState<number>(100);
  const [hoverInfo, setHoverInfo] = useState<{ title: string; meta: string } | null>(null);

  const [selection, setSelection] = useState<
    | {
        kind: "node";
        data: Record<string, unknown>;
        connectedReports: { id: string; label: string; reportId?: number }[];
        connectedEntities: { id: string; label: string; visualType: string; entityId?: number }[];
        connectedEdges: { id: string; edgeType: string; label: string; metadata: Record<string, unknown> }[];
      }
    | { kind: "edge"; data: Record<string, unknown> }
    | null
  >(null);
  const [selectedRelationship, setSelectedRelationship] = useState<RelationshipRecord | null>(null);
  const [loadingRel, setLoadingRel] = useState(false);

  const palette = useMemo(() => getGraphThemePalette(theme), [theme]);

  const inspectNode = (nodeId: string) => {
    const cy = cyRef.current;
    const node = cy?.getElementById(nodeId);
    if (!cy || !node || node.empty()) return;

    const hood = node.closedNeighborhood();
    const connectedReports: { id: string; label: string; reportId?: number }[] = [];
    const connectedEntities: { id: string; label: string; visualType: string; entityId?: number }[] = [];
    const connectedEdges: { id: string; edgeType: string; label: string; metadata: Record<string, unknown> }[] = [];

    hood.nodes().forEach((nbr: cytoscape.NodeSingular) => {
      if (nbr.id() === node.id()) return;
      const nt = String(nbr.data("node_type") || "");
      const vt = String(nbr.data("visual_type") || nt);
      const meta = (nbr.data("metadata") as Record<string, unknown>) || {};
      if (nt === "report") {
        connectedReports.push({ id: nbr.id(), label: String(nbr.data("fullLabel") || nbr.id()), reportId: meta.report_id ? Number(meta.report_id) : undefined });
      } else {
        connectedEntities.push({ id: nbr.id(), label: String(nbr.data("fullLabel") || nbr.id()), visualType: vt, entityId: meta.entity_id ? Number(meta.entity_id) : undefined });
      }
    });
    node.connectedEdges().forEach((ed: cytoscape.EdgeSingular) => {
      connectedEdges.push({
        id: ed.id(),
        edgeType: String(ed.data("edge_type") || ""),
        label: String(ed.data("label") || ""),
        metadata: (ed.data("metadata") as Record<string, unknown>) || {},
      });
    });

    setKeyboardNodeId(node.id());
    setSelectedRelationship(null);
    setSelection({ kind: "node", data: node.data(), connectedReports, connectedEntities, connectedEdges });
    cy.elements().removeClass("dimmed highlighted neighbor-highlight");
    cy.elements().not(hood).addClass("dimmed");
    hood.edges().addClass("highlighted");
    hood.nodes().not(node).addClass("neighbor-highlight");
    node.addClass("highlighted");
    applyLabelVisibility(cy, labelMode, cy.zoom());
  };

  const loadGraph = async () => {
    setLoading(true);
    setError("");
    try {
      const [g, c] = await Promise.all([
        api.getGraph({
          cluster_id: selectedClusterId === "all" ? undefined : Number(selectedClusterId),
          node_types: enabledTypes,
          relationship_status: relStatus,
          limit_reports: 26,
        }),
        api.listClusters(),
      ]);
      setGraph(g);
      setClusters(c.items);
      setSelection(null);
      setSelectedRelationship(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load evidence graph from backend.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadGraph();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedClusterId, relStatus, enabledTypes]);

  const applyLabelVisibility = (cy: cytoscape.Core, mode: LabelMode, currentZoom: number) => {
    cy.batch(() => {
      cy.nodes().forEach((n) => {
        const vtype = String(n.data("visual_type") || n.data("node_type") || "report");
        const degree = Number(n.data("degree") || 0);
        const isSel = n.selected() || n.hasClass("highlighted");
        const expanded = currentZoom >= 1.35 || isSel;
        const formatted = formatNodeLabel(
          String(n.data("fullLabel") || ""),
          vtype,
          (n.data("metadata") as Record<string, unknown>) || {},
          expanded
        );
        n.data("displayLabel", formatted);

        let show = true;
        if (mode === "none") {
          show = isSel;
        } else if (mode === "key") {
          if (isSel) show = true;
          else if (currentZoom < 0.6) show = n.data("node_type") === "report" || degree >= 3;
          else if (currentZoom < 0.92) show = n.data("node_type") === "report" || degree >= 2 || vtype === "domain";
          else show = true;
        }
        n.toggleClass("label-hidden", !show);
      });
    });
  };

  // Build Cytoscape instance cleanly when graph data updates
  useEffect(() => {
    if (!containerRef.current || !graph) return;
    if (cyRef.current) cyRef.current.destroy();

    const sortedNodes = [...graph.nodes].sort((a, b) => a.id.localeCompare(b.id));
    const sortedEdges = [...graph.edges].sort((a, b) => a.id.localeCompare(b.id));

    const elements: cytoscape.ElementDefinition[] = [
      ...sortedNodes.map((n) => {
        const vtype = n.visual_type || (n.node_type === "email" ? "email_address" : n.node_type);
        return {
          data: {
            id: n.id,
            fullLabel: n.label,
            displayLabel: formatNodeLabel(n.label, vtype, n.metadata, false),
            node_type: n.node_type,
            visual_type: vtype,
            status: n.status,
            degree: n.degree,
            metadata: n.metadata,
          },
        };
      }),
      ...sortedEdges.map((e) => ({
        data: {
          id: e.id,
          source: e.source,
          target: e.target,
          edge_type: e.edge_type,
          label: e.label,
          weight: e.weight,
          relationship_id: e.relationship_id,
          metadata: e.metadata,
        },
      })),
    ];

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      minZoom: 0.25,
      maxZoom: 3.0,
      wheelSensitivity: 0.25,
    });

    cy.on("tap", "node", (evt) => {
      inspectNode(evt.target.id());
    });

    cy.on("dbltap", "node", (evt) => {
      void handleExpandNode(String(evt.target.id()));
    });

    cy.on("tap", "edge", (evt) => {
      const edge = evt.target;
      cy.elements().removeClass("dimmed highlighted neighbor-highlight");
      const connected = edge.connectedNodes().union(edge);
      cy.elements().not(connected).addClass("dimmed");
      edge.addClass("highlighted");
      edge.connectedNodes().addClass("neighbor-highlight");

      setSelection({ kind: "edge", data: edge.data() });
      const relId = edge.data("relationship_id");
      if (relId) {
        setLoadingRel(true);
        void api
          .getRelationship(Number(relId))
          .then(setSelectedRelationship)
          .finally(() => setLoadingRel(false));
      } else {
        setSelectedRelationship(null);
      }
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        cy.elements().removeClass("dimmed highlighted neighbor-highlight");
        setSelection(null);
        setSelectedRelationship(null);
        applyLabelVisibility(cy, labelMode, cy.zoom());
      }
    });

    cy.on("mouseover", "node", (evt) => {
      const n = evt.target;
      n.addClass("hovered");
      const meta = (n.data("metadata") as Record<string, unknown>) || {};
      const vt = String(n.data("visual_type") || n.data("node_type") || "").toUpperCase();
      setHoverInfo({
        title: `${vt}: ${String(n.data("fullLabel") || "")}`,
        meta: `Reports: ${String(meta.shared_across_reports ?? 1)} · Connections: ${String(n.data("degree") || 0)} · Status: ${String(n.data("status") || "N/A")}`,
      });
    });

    cy.on("mouseout", "node", (evt) => {
      evt.target.removeClass("hovered");
      setHoverInfo(null);
    });

    cy.on("mouseover", "edge", (evt) => {
      const e = evt.target;
      e.addClass("hovered");
      setHoverInfo({
        title: String(e.data("edge_type") || "").replace("_", " ").toUpperCase(),
        meta: String(e.data("label") || "Click to open Relationship Inspector"),
      });
    });

    cy.on("mouseout", "edge", (evt) => {
      evt.target.removeClass("hovered");
      setHoverInfo(null);
    });

    cy.on("zoom", () => {
      const z = cy.zoom();
      setZoomPct(Math.round(z * 100));
      applyLabelVisibility(cy, labelMode, z);
    });

    cyRef.current = cy;
    cy.layout(buildLayoutOptions(layoutMode, cy)).run();
    setZoomPct(Math.round(cy.zoom() * 100));

    const ro = new ResizeObserver(() => cy.resize());
    ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      cy.destroy();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graph]);

  // Re-run layout when layoutMode changes
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.layout(buildLayoutOptions(layoutMode, cy)).run();
  }, [layoutMode]);

  // Apply theme, node icons, edge styles, label mode & size dynamically
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const fontSizePx = FONT_SIZE_MAP[labelSize];

    const iconRules = Object.entries(GRAPH_NODE_VISUALS).map(([vtype, cfg]) => ({
      selector: `node[visual_type="${vtype}"]`,
      style: {
        shape: cfg.shape,
        "background-color": cfg.color,
        "background-image": makeNodeIconUri(vtype),
        "background-fit": "none",
        "background-width": "58%",
        "background-height": "58%",
        width: vtype === "report" || vtype === "sms" || vtype === "email" || vtype === "call" ? 40 : 36,
        height: vtype === "report" || vtype === "sms" || vtype === "email" || vtype === "call" ? 40 : 36,
      },
    }));

    const styleSheet = [
      {
        selector: "node",
        style: {
          label: "data(displayLabel)",
          color: palette.labelColor,
          "font-family": "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
          "font-size": `${fontSizePx}px`,
          "font-weight": 600,
          "text-opacity": 1,
          "text-valign": "bottom",
          "text-halign": "center",
          "text-margin-y": 8,
          "text-wrap": "wrap",
          "text-max-width": "155px",
          "text-background-color": palette.labelBg,
          "text-background-opacity": palette.labelBgOpacity,
          "text-background-padding": "4px",
          "text-background-shape": "roundrectangle",
          "text-border-width": 1,
          "text-border-color": palette.labelBorder,
          "text-border-opacity": 1,
          "text-outline-color": palette.labelOutline,
          "text-outline-width": 1.2,
          "border-width": 2,
          "border-color": palette.nodeBorder,
          "z-index": 10,
          "min-zoomed-font-size": labelMode === "all" ? 0 : 6,
        },
      },
      ...iconRules,
      {
        selector: "node.label-hidden",
        style: {
          "text-opacity": 0,
          "text-background-opacity": 0,
          "text-border-opacity": 0,
          "text-outline-width": 0,
        },
      },
      {
        selector: "node.hovered",
        style: {
          "border-width": 3,
          "border-color": "#06B6D4",
          "text-opacity": 1,
          "text-background-opacity": 1,
          "text-border-opacity": 1,
          "z-index": 25,
        },
      },
      {
        selector: "edge",
        style: {
          width: 1.7,
          "line-color": palette.edgeContains,
          "line-opacity": 0.72,
          "curve-style": "bezier",
          "target-arrow-shape": "none",
          "z-index": 1,
        },
      },
      {
        selector: 'edge[edge_type="contains_entity"]',
        style: {
          "line-color": palette.edgeContains,
          "target-arrow-shape": "triangle",
          "target-arrow-color": palette.edgeContains,
          "arrow-scale": 0.75,
        },
      },
      {
        selector: 'edge[edge_type="candidate_relationship"]',
        style: {
          "line-color": "#3B82F6",
          "line-style": "dashed",
          width: 2.6,
          "line-opacity": 0.92,
        },
      },
      {
        selector: 'edge[edge_type="confirmed_relationship"]',
        style: {
          "line-color": "#22C55E",
          "line-style": "solid",
          width: 3.8,
          "line-opacity": 0.96,
        },
      },
      {
        selector: 'edge[edge_type="rejected_relationship"]',
        style: {
          "line-color": "#EF4444",
          "line-style": "dashed",
          width: 2.2,
          "line-opacity": 0.8,
        },
      },
      {
        selector: "edge.hovered, edge.highlighted",
        style: {
          width: 4.2,
          "line-opacity": 1,
          label: "data(label)",
          color: palette.edgeLabelColor,
          "font-size": "11px",
          "font-weight": 600,
          "text-background-color": palette.edgeLabelBg,
          "text-background-opacity": 0.95,
          "text-background-padding": "4px",
          "text-background-shape": "roundrectangle",
          "text-rotation": "autorotate",
          "z-index": 20,
        },
      },
      {
        selector: ".dimmed",
        style: {
          opacity: 0.16,
          "text-opacity": 0.12,
        },
      },
      {
        selector: "node.neighbor-highlight",
        style: {
          "border-width": 3,
          "border-color": "#06B6D4",
          "text-opacity": 1,
          "text-background-opacity": 1,
          "text-border-opacity": 1,
          "z-index": 22,
        },
      },
      {
        selector: "node.highlighted",
        style: {
          "border-width": 4,
          "border-color": palette.selectedBorder,
          "font-size": `${fontSizePx + 1}px`,
          "text-opacity": 1,
          "text-background-opacity": 1,
          "text-border-opacity": 1,
          "z-index": 30,
        },
      },
    ] as unknown as cytoscape.StylesheetJson;

    cy.style(styleSheet);
    applyLabelVisibility(cy, labelMode, cy.zoom());
  }, [palette, labelMode, labelSize, graph]);

  const handleExpandNode = async (nodeId: string) => {
    const cy = cyRef.current;
    if (!cy) return;
    try {
      const sub = await api.expandGraphNode(nodeId);
      const toAdd: cytoscape.ElementDefinition[] = [];
      sub.nodes.forEach((n) => {
        if (cy.getElementById(n.id).length === 0) {
          const vt = n.visual_type || (n.node_type === "email" ? "email_address" : n.node_type);
          toAdd.push({
            data: {
              id: n.id,
              fullLabel: n.label,
              displayLabel: formatNodeLabel(n.label, vt, n.metadata, false),
              node_type: n.node_type,
              visual_type: vt,
              status: n.status,
              degree: n.degree,
              metadata: n.metadata,
            },
          });
        }
      });
      sub.edges.forEach((e) => {
        if (
          cy.getElementById(e.id).length === 0 &&
          (cy.getElementById(e.source).length > 0 || toAdd.some((x) => x.data.id === e.source)) &&
          (cy.getElementById(e.target).length > 0 || toAdd.some((x) => x.data.id === e.target))
        ) {
          toAdd.push({
            data: {
              id: e.id,
              source: e.source,
              target: e.target,
              edge_type: e.edge_type,
              label: e.label,
              weight: e.weight,
              relationship_id: e.relationship_id,
              metadata: e.metadata,
            },
          });
        }
      });
      if (toAdd.length > 0) {
        cy.add(toAdd);
        cy.layout(buildLayoutOptions(layoutMode, cy)).run();
        applyLabelVisibility(cy, labelMode, cy.zoom());
      }
    } catch {
      // Ignore expansion errors gracefully
    }
  };

  const handleHighlightIndicator = (indicatorText: string) => {
    const cy = cyRef.current;
    if (!cy) return;
    const target = cy
      .nodes()
      .filter((n) => String(n.data("fullLabel") || "").toLowerCase() === indicatorText.toLowerCase());
    if (target.length > 0) {
      cy.elements().removeClass("dimmed highlighted neighbor-highlight");
      const hood = target.closedNeighborhood();
      cy.elements().not(hood).addClass("dimmed");
      target.addClass("highlighted");
      hood.edges().addClass("highlighted");
      cy.fit(hood, 60);
      applyLabelVisibility(cy, labelMode, cy.zoom());
    }
  };

  const handleSearch = () => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed highlighted neighbor-highlight");
    const q = searchQuery.trim().toLowerCase();
    if (!q) {
      applyLabelVisibility(cy, labelMode, cy.zoom());
      return;
    }
    const matches = cy.nodes().filter((n) => String(n.data("fullLabel") || "").toLowerCase().includes(q));
    if (matches.length > 0) {
      cy.elements().not(matches.closedNeighborhood()).addClass("dimmed");
      matches.addClass("highlighted");
      cy.fit(matches, 70);
      applyLabelVisibility(cy, labelMode, cy.zoom());
    }
  };

  const handleZoom = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({
      level: Math.max(0.25, Math.min(3.0, cy.zoom() * factor)),
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    });
  };

  const handleExportPng = () => {
    if (!cyRef.current) return;
    const dataUrl = cyRef.current.png({ full: true, scale: 2, bg: palette.exportBg });
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = "crosssignal_evidence_graph.png";
    a.click();
  };

  const handleExportSvg = () => {
    const cy = cyRef.current;
    if (!cy) return;
    const bb = cy.elements().boundingBox();
    const pad = 60;
    const minX = (bb.x1 || 0) - pad;
    const minY = (bb.y1 || 0) - pad;
    const width = Math.max(600, (bb.w || 600) + pad * 2);
    const height = Math.max(400, (bb.h || 400) + pad * 2);
    const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

    const lines = cy
      .edges()
      .map((e) => {
        const sp = e.source().position();
        const tp = e.target().position();
        const et = String(e.data("edge_type") || "");
        const stroke =
          et === "confirmed_relationship"
            ? "#22C55E"
            : et === "candidate_relationship"
              ? "#3B82F6"
              : et === "rejected_relationship"
                ? "#EF4444"
                : palette.edgeContains;
        const dash = et === "candidate_relationship" || et === "rejected_relationship" ? ' stroke-dasharray="6,4"' : "";
        return `<line x1="${sp.x.toFixed(1)}" y1="${sp.y.toFixed(1)}" x2="${tp.x.toFixed(1)}" y2="${tp.y.toFixed(1)}" stroke="${stroke}" stroke-width="2"${dash}/>`;
      })
      .join("\n  ");

    const nodesSvg = cy
      .nodes()
      .map((n) => {
        const p = n.position();
        const vt = String(n.data("visual_type") || "report");
        const fill = GRAPH_NODE_VISUALS[vt]?.color || "#3B82F6";
        const lbl = esc(String(n.data("displayLabel") || n.data("fullLabel") || ""));
        const pw = Math.max(64, Math.min(180, lbl.length * 7.2 + 14));
        return `<g>
      <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="16" fill="${fill}" stroke="${palette.nodeBorder}" stroke-width="2"/>
      <rect x="${(p.x - pw / 2).toFixed(1)}" y="${(p.y + 20).toFixed(1)}" width="${pw.toFixed(1)}" height="20" rx="5" fill="${palette.labelBg}" stroke="${palette.labelBorder}"/>
      <text x="${p.x.toFixed(1)}" y="${(p.y + 34).toFixed(1)}" fill="${palette.labelColor}" font-family="Inter, sans-serif" font-size="11" font-weight="600" text-anchor="middle">${lbl}</text>
    </g>`;
      })
      .join("\n  ");

    const svg = `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="${minX.toFixed(1)} ${minY.toFixed(1)} ${width.toFixed(1)} ${height.toFixed(1)}" width="${width.toFixed(0)}" height="${height.toFixed(0)}">
  <rect x="${minX.toFixed(1)}" y="${minY.toFixed(1)}" width="${width.toFixed(1)}" height="${height.toFixed(1)}" fill="${palette.exportBg}"/>
  ${lines}
  ${nodesSvg}
</svg>`;
    const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "crosssignal_evidence_graph.svg";
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggleFullscreen = () => {
    if (!workspaceRef.current) return;
    if (!document.fullscreenElement) {
      void workspaceRef.current.requestFullscreen().then(() => setIsFullscreen(true));
    } else {
      void document.exitFullscreen().then(() => setIsFullscreen(false));
    }
  };

  return (
    <div ref={workspaceRef} style={{ background: isFullscreen ? "var(--bg)" : undefined, padding: isFullscreen ? 16 : 0 }}>
      {/* TOP TOOLBAR */}
      <div className="card" style={{ marginBottom: 14, padding: "12px 14px" }}>
        <div className="controls-row" style={{ justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <h1 style={{ margin: 0, fontSize: "1.12rem", fontWeight: 700 }}>Interactive Evidence Graph</h1>
            {graph && (
              <span className="badge badge-neutral">
                {graph.stats.node_count} nodes · {graph.stats.edge_count} edges
              </span>
            )}
          </div>

          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSearch();
              }}
              style={{ display: "flex", gap: 5 }}
            >
              <input
                className="input"
                style={{ width: 190 }}
                placeholder="Search report, domain, phone..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <button className="btn btn-sm btn-primary" type="submit" aria-label="Search nodes">
                <Search size={13} />
              </button>
            </form>

            <button className="btn btn-sm" onClick={() => handleZoom(1.22)} title="Zoom In">
              <ZoomIn size={14} />
            </button>
            <button className="btn btn-sm" onClick={() => handleZoom(0.82)} title="Zoom Out">
              <ZoomOut size={14} />
            </button>
            <span className="badge badge-neutral">{zoomPct}%</span>
            <button className="btn btn-sm" onClick={() => cyRef.current?.fit(undefined, 40)} title="Fit">
              <Maximize2 size={14} /> Fit
            </button>
            <button
              className="btn btn-sm"
              onClick={() => cyRef.current?.layout(buildLayoutOptions(layoutMode, cyRef.current)).run()}
            >
              <RotateCcw size={14} /> Reset Layout
            </button>
            <button className={`btn btn-sm ${focusMode ? "btn-primary" : ""}`} onClick={() => setFocusMode((f) => !f)}>
              <Focus size={14} /> Focus
            </button>
            <button className="btn btn-sm" onClick={toggleFullscreen} title="Toggle Fullscreen">
              {isFullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
            </button>
            <button className="btn btn-sm" onClick={handleExportPng}>
              <Image size={14} /> Export PNG
            </button>
            <button className="btn btn-sm" onClick={handleExportSvg}>
              <Download size={14} /> SVG
            </button>
            <button
              className={`btn btn-sm ${showSettings ? "btn-primary" : ""}`}
              onClick={() => setShowSettings((s) => !s)}
              title="Graph Settings"
            >
              <SlidersHorizontal size={14} /> Settings
            </button>
          </div>
        </div>

        {/* Filter Row */}
        <div className="controls-row" style={{ marginBottom: showSettings ? 10 : 0 }}>
          <select className="select" value={selectedClusterId} onChange={(e) => setSelectedClusterId(e.target.value)}>
            <option value="all">Global Evidence Graph</option>
            {clusters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.cluster_uid}: {c.name}
              </option>
            ))}
          </select>

          <select className="select" value={relStatus} onChange={(e) => setRelStatus(e.target.value)}>
            <option value="all">All Relationship Statuses</option>
            <option value="candidate">Candidate</option>
            <option value="confirmed">Confirmed</option>
            <option value="rejected">Rejected</option>
          </select>

          <select
            className="select"
            value={layoutMode}
            onChange={(e) => setLayoutMode(e.target.value as GraphLayoutMode)}
          >
            <option value="force">Layout: Force-Directed</option>
            <option value="hierarchical">Layout: Hierarchical</option>
            <option value="circular">Layout: Circular</option>
            <option value="cluster">Layout: Cluster-Based</option>
          </select>

          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            {FILTER_NODES.map((fn) => {
              const Icon = fn.icon;
              const active = enabledTypes.includes(fn.key);
              return (
                <button
                  key={fn.key}
                  className={`btn btn-sm ${active ? "btn-primary" : ""}`}
                  onClick={() =>
                    setEnabledTypes((prev) =>
                      prev.includes(fn.key) ? prev.filter((x) => x !== fn.key) : [...prev, fn.key]
                    )
                  }
                >
                  <Icon size={12} /> {fn.label}
                </button>
              );
            })}
          </div>
        </div>

        {showSettings && (
          <div
            style={{
              display: "flex",
              gap: 14,
              flexWrap: "wrap",
              alignItems: "center",
              paddingTop: 10,
              borderTop: "1px solid var(--border)",
            }}
          >
            <div style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
              <span className="muted">Labels:</span>
              <button className={`btn btn-sm ${labelMode === "key" ? "btn-primary" : ""}`} onClick={() => setLabelMode("key")}>
                <Eye size={13} /> Key Labels
              </button>
              <button className={`btn btn-sm ${labelMode === "all" ? "btn-primary" : ""}`} onClick={() => setLabelMode("all")}>
                Show All
              </button>
              <button className={`btn btn-sm ${labelMode === "none" ? "btn-primary" : ""}`} onClick={() => setLabelMode("none")}>
                <EyeOff size={13} /> Hide Labels
              </button>
            </div>
            <div style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
              <span className="muted">Label Size:</span>
              {(["sm", "md", "lg"] as const).map((sz) => (
                <button key={sz} className={`btn btn-sm ${labelSize === sz ? "btn-primary" : ""}`} onClick={() => setLabelSize(sz)}>
                  {sz.toUpperCase()}
                </button>
              ))}
            </div>
            <button className="btn btn-sm" onClick={() => void loadGraph()}>
              <RefreshCw size={13} /> Reload From Backend
            </button>
          </div>
        )}
      </div>

      {/* MAIN GRAPH + RIGHT RELATIONSHIP INSPECTOR */}
      {graph && graph.nodes.length > 0 && !loading && !error && (
        <div className="controls-row" style={{ marginBottom: 10 }}>
          <label className="muted" htmlFor="keyboard-graph-node">Keyboard node inspection</label>
          <select
            id="keyboard-graph-node"
            className="select"
            value={keyboardNodeId}
            onChange={(event) => inspectNode(event.target.value)}
          >
            <option value="">Choose a graph node…</option>
            {[...graph.nodes].sort((a, b) => a.id.localeCompare(b.id)).map((node) => (
              <option key={node.id} value={node.id}>{node.label} ({node.node_type})</option>
            ))}
          </select>
          <span className="muted" aria-live="polite">Choose a node to open its details in the inspector.</span>
        </div>
      )}
      <div className="graph-workspace-grid">
        <div>
          {error ? (
            <div className="card" style={{ padding: 32, textAlign: "center" }}>
              <div className="alert-banner alert-error">{error}</div>
              <button className="btn btn-primary btn-sm" onClick={() => void loadGraph()}>
                <RefreshCw size={14} /> Retry
              </button>
            </div>
          ) : loading ? (
            <div className="cytoscape-box" style={{ display: "grid", placeItems: "center" }}>
              <div className="muted">Constructing NetworkX &amp; Cytoscape.js forensic graph...</div>
            </div>
          ) : graph && graph.nodes.length === 0 ? (
            <div className="cytoscape-box" style={{ display: "grid", placeItems: "center", padding: 24, textAlign: "center" }}>
              <div>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>
                  {enabledTypes.length < ALL_FILTER_KEYS.length || relStatus !== "all"
                    ? "Nothing matches the selected filters."
                    : "No evidence connections available yet."}
                </div>
                <div className="muted" style={{ marginBottom: 12 }}>
                  Adjust your filters or upload reports and run correlation analysis.
                </div>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() => {
                    setEnabledTypes(ALL_FILTER_KEYS);
                    setRelStatus("all");
                    setSelectedClusterId("all");
                  }}
                >
                  Reset Filters
                </button>
              </div>
            </div>
          ) : (
            <div style={{ position: "relative" }}>
              <div
                ref={containerRef}
                className="cytoscape-box"
                style={{
                  backgroundColor: palette.canvasBg,
                  backgroundImage: `linear-gradient(to right, ${palette.gridColor} 1px, transparent 1px), linear-gradient(to bottom, ${palette.gridColor} 1px, transparent 1px)`,
                  backgroundSize: "24px 24px",
                }}
              />
              {hoverInfo && (
                <div
                  style={{
                    position: "absolute",
                    bottom: 14,
                    left: 14,
                    maxWidth: "85%",
                    padding: "8px 12px",
                    borderRadius: 8,
                    background: palette.labelBg,
                    border: `1px solid ${palette.labelBorder}`,
                    color: palette.labelColor,
                    fontSize: "0.78rem",
                    pointerEvents: "none",
                  }}
                >
                  <div className="mono" style={{ fontWeight: 700, wordBreak: "break-all" }}>{hoverInfo.title}</div>
                  <div className="muted" style={{ fontSize: "0.72rem" }}>{hoverInfo.meta}</div>
                </div>
              )}
            </div>
          )}

          {/* Legend */}
          <div
            className="card"
            style={{
              marginTop: 12,
              padding: "10px 14px",
              display: "flex",
              flexWrap: "wrap",
              gap: 12,
              alignItems: "center",
              fontSize: "0.76rem",
            }}
          >
            <strong className="muted">Nodes:</strong>
            {Object.entries(GRAPH_NODE_VISUALS).map(([k, cfg]) => (
              <span key={k} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <span
                  style={{
                    width: 11,
                    height: 11,
                    borderRadius: cfg.shape === "round-rectangle" ? 3 : 999,
                    background: cfg.color,
                    display: "inline-block",
                  }}
                />
                {cfg.label}
              </span>
            ))}
            <span style={{ borderLeft: "1px solid var(--border)", paddingLeft: 10, display: "inline-flex", gap: 10, flexWrap: "wrap" }}>
              <span><span style={{ borderBottom: "2px dashed #3B82F6", display: "inline-block", width: 16, marginRight: 4 }} />Candidate</span>
              <span><span style={{ borderBottom: "3px solid #22C55E", display: "inline-block", width: 16, marginRight: 4 }} />Confirmed</span>
              <span><span style={{ borderBottom: "2px dashed #EF4444", display: "inline-block", width: 16, marginRight: 4 }} />Rejected</span>
              <span><span style={{ borderBottom: "2px solid #64748B", display: "inline-block", width: 16, marginRight: 4 }} />Contains Entity</span>
            </span>
          </div>
        </div>

        {/* Right-Side Relationship & Node Inspector */}
        <RelationshipInspector
          selection={selection}
          relationship={selectedRelationship}
          loadingRelationship={loadingRel}
          onOpenReport={onOpenReport}
          onOpenEntity={onOpenEntity}
          onHighlightIndicator={handleHighlightIndicator}
          onExpandNode={(nid) => void handleExpandNode(nid)}
          onDecisionSaved={(updated) => {
            setSelectedRelationship(updated);
            void loadGraph();
          }}
        />
      </div>
    </div>
  );
}
