import type cytoscape from "cytoscape";

export type GraphLayoutMode = "force" | "hierarchical" | "circular" | "cluster";

export const GRAPH_NODE_VISUALS: Record<
  string,
  { label: string; color: string; shape: "round-rectangle" | "ellipse"; svgPath: string }
> = {
  report: {
    label: "Report",
    color: "#3B82F6",
    shape: "round-rectangle",
    svgPath:
      '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>',
  },
  sms: {
    label: "SMS",
    color: "#3B82F6",
    shape: "ellipse",
    svgPath: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  },
  email: {
    label: "Email",
    color: "#2563EB",
    shape: "round-rectangle",
    svgPath:
      '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
  },
  call: {
    label: "Call",
    color: "#F59E0B",
    shape: "ellipse",
    svgPath:
      '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>',
  },
  domain: {
    label: "Domain",
    color: "#06B6D4",
    shape: "ellipse",
    svgPath:
      '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
  },
  url: {
    label: "URL",
    color: "#14B8A6",
    shape: "ellipse",
    svgPath:
      '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  },
  phone: {
    label: "Phone Number",
    color: "#F59E0B",
    shape: "ellipse",
    svgPath:
      '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>',
  },
  email_address: {
    label: "Email Address",
    color: "#3B82F6",
    shape: "ellipse",
    svgPath:
      '<circle cx="12" cy="12" r="4"/><path d="M16 8v5a3 3 0 0 0 6 0v-1a10 10 0 1 0-4 8"/>',
  },
  organisation: {
    label: "Organisation",
    color: "#A855F7",
    shape: "ellipse",
    svgPath:
      '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
  },
};

export function makeNodeIconUri(visualType: string): string {
  const cfg = GRAPH_NODE_VISUALS[visualType] || GRAPH_NODE_VISUALS.report;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${cfg.svgPath}</svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

export function truncateMiddle(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  const keep = Math.floor((maxLen - 1) / 2);
  return `${text.slice(0, keep)}…${text.slice(text.length - keep)}`;
}

export function formatNodeLabel(
  rawLabel: string,
  visualType: string,
  metadata: Record<string, unknown>,
  expanded: boolean
): string {
  const maxLen = expanded ? 48 : 24;
  if (visualType === "report" || visualType === "sms" || visualType === "email" || visualType === "call") {
    const uid = String(metadata.report_uid || rawLabel.split(" ")[0] || rawLabel);
    return uid;
  }
  if (visualType === "url") {
    const stripped = rawLabel.replace(/^https?:\/\//i, "").replace(/^www\./i, "");
    return stripped.length <= maxLen ? stripped : `${stripped.slice(0, maxLen - 1)}…`;
  }
  if (visualType === "phone") {
    const m = rawLabel.match(/^\+1(\d{3})(\d{3})(\d{4})$/);
    if (m) return `+1 (${m[1]}) ${m[2]}-${m[3]}`;
    return rawLabel.length <= maxLen ? rawLabel : truncateMiddle(rawLabel, maxLen);
  }
  if (visualType === "email_address") {
    return rawLabel.length <= maxLen ? rawLabel : truncateMiddle(rawLabel, maxLen);
  }
  return rawLabel.length <= maxLen ? rawLabel : `${rawLabel.slice(0, maxLen - 1)}…`;
}

export function getGraphThemePalette(theme: "dark" | "light") {
  if (theme === "light") {
    return {
      canvasBg: "rgba(248, 250, 252, 0.92)",
      exportBg: "#F8FAFC",
      gridColor: "rgba(148, 163, 184, 0.22)",
      labelColor: "#17243A",
      labelBg: "#FFFFFF",
      labelBgOpacity: 0.96,
      labelBorder: "#DCE5F0",
      labelOutline: "#FFFFFF",
      nodeBorder: "#FFFFFF",
      selectedBorder: "#1D4ED8",
      edgeContains: "#64748B",
      edgeLabelColor: "#17243A",
      edgeLabelBg: "#FFFFFF",
    };
  }
  return {
    canvasBg: "rgba(8, 15, 31, 0.90)",
    exportBg: "#080F1F",
    gridColor: "rgba(30, 50, 82, 0.45)",
    labelColor: "#F8FAFC",
    labelBg: "#15243A",
    labelBgOpacity: 0.95,
    labelBorder: "#334155",
    labelOutline: "#080F1F",
    nodeBorder: "#0B1425",
    selectedBorder: "#FFFFFF",
    edgeContains: "#475569",
    edgeLabelColor: "#F8FAFC",
    edgeLabelBg: "#111D30",
  };
}

export function buildLayoutOptions(
  mode: GraphLayoutMode,
  cy?: cytoscape.Core | null
): cytoscape.LayoutOptions {
  if (mode === "hierarchical") {
    return {
      name: "breadthfirst",
      directed: true,
      padding: 45,
      spacingFactor: 1.45,
      animate: false,
      avoidOverlap: true,
    } as cytoscape.LayoutOptions;
  }
  if (mode === "circular") {
    return {
      name: "circle",
      padding: 45,
      avoidOverlap: true,
      animate: false,
    } as cytoscape.LayoutOptions;
  }
  if (mode === "cluster" && cy) {
    // Group nodes deterministically by cluster_uid / connected component into spaced cluster regions
    const groups = new Map<string, cytoscape.NodeSingular[]>();
    cy.nodes().forEach((n) => {
      const meta = (n.data("metadata") as Record<string, unknown>) || {};
      const key = String(meta.cluster_uid || "unclustered");
      const arr = groups.get(key) || [];
      arr.push(n);
      groups.set(key, arr);
    });
    const keys = Array.from(groups.keys()).sort();
    const cols = Math.max(1, Math.ceil(Math.sqrt(keys.length)));
    return {
      name: "preset",
      padding: 50,
      fit: true,
      positions: (node: cytoscape.NodeSingular) => {
        const meta = (node.data("metadata") as Record<string, unknown>) || {};
        const key = String(meta.cluster_uid || "unclustered");
        const gIdx = keys.indexOf(key);
        const gx = (gIdx % cols) * 420;
        const gy = Math.floor(gIdx / cols) * 380;
        const members = groups.get(key) || [node];
        const mIdx = members.findIndex((m) => m.id() === node.id());
        const angle = (Math.max(0, mIdx) / Math.max(1, members.length)) * Math.PI * 2;
        const radius = Math.min(155, 60 + members.length * 14);
        return {
          x: gx + Math.cos(angle) * radius,
          y: gy + Math.sin(angle) * radius,
        };
      },
    } as unknown as cytoscape.LayoutOptions;
  }
  return {
    name: "cose",
    animate: false,
    randomize: false,
    fit: true,
    padding: 50,
    nodeRepulsion: 20000,
    idealEdgeLength: 145,
    edgeElasticity: 95,
    nestingFactor: 1.2,
    gravity: 0.25,
    numIter: 1200,
    nodeOverlap: 36,
    componentSpacing: 115,
  } as cytoscape.LayoutOptions;
}
