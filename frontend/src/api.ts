import type {
  AssistantResponse,
  CampaignCandidate,
  ClassificationPrediction,
  DashboardOverview,
  DetectionRuleItem,
  EntityOccurrence,
  EntitySummary,
  EvidenceIntegrityItem,
  GlobalSearchResults,
  GraphResponse,
  HealthStatus,
  IncidentCluster,
  InvestigationCase,
  NotificationItem,
  RelationshipRecord,
  ReportComparisonData,
  ReportDetail,
  ReportLineageData,
  ReportSummary,
  SavedViewItem,
  ScoringConfig,
  ThreatIntelItem,
  TimelineItem,
  UserAccount,
} from "./types";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const TOKEN_KEY = "crosssignal_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (Array.isArray(body.detail)) {
        msg = body.detail
          .map((item: { msg?: string; loc?: unknown[] }) => item.msg || JSON.stringify(item))
          .join("; ");
      } else {
        msg = body.detail || JSON.stringify(body);
      }
    } catch {
      msg = (await res.text()) || msg;
    }
    if (res.status === 401) {
      window.dispatchEvent(new CustomEvent("crosssignal:unauthorized"));
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function downloadAuthenticatedFile(path: string, fallbackName: string): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fallbackName;
  a.click();
  URL.revokeObjectURL(url);
}

export const api = {
  health: () => req<HealthStatus>("/health"),

  login: (email: string, password: string) =>
    req<{ access_token: string; token_type: string; user: UserAccount }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  signup: (payload: {
    full_name: string;
    email: string;
    password: string;
    confirm_password?: string;
  }) =>
    req<{ access_token: string; token_type: string; user: UserAccount }>("/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => req<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
  me: () => req<UserAccount>("/auth/me"),
  listUsers: () =>
    req<{
      items: {
        id: number;
        email: string;
        full_name: string;
        role: "administrator" | "investigator" | "viewer";
        is_active: boolean;
        last_login?: string | null;
      }[];
    }>("/auth/users"),
  createUser: (payload: {
    email: string;
    full_name: string;
    role: "administrator" | "investigator" | "viewer";
    password: string;
  }) => req<UserAccount>("/auth/users", { method: "POST", body: JSON.stringify(payload) }),

  overview: (params?: {
    channel?: string;
    scam_category?: string;
    dataset_classification?: string;
    investigation_status?: string;
    date_from?: string;
    date_to?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.channel && params.channel !== "all") qs.set("channel", params.channel);
    if (params?.scam_category && params.scam_category !== "all") qs.set("scam_category", params.scam_category);
    if (params?.dataset_classification && params.dataset_classification !== "all")
      qs.set("dataset_classification", params.dataset_classification);
    if (params?.investigation_status && params.investigation_status !== "all")
      qs.set("investigation_status", params.investigation_status);
    if (params?.date_from) qs.set("date_from", params.date_from);
    if (params?.date_to) qs.set("date_to", params.date_to);
    return req<DashboardOverview>(`/dashboard/overview?${qs.toString()}`);
  },

  uploadFilesWithProgress: (
    files: File[],
    channel: string,
    datasetClassification: string,
    onProgress: (pct: number) => void
  ): Promise<{
    job_uid?: string;
    uploaded_count: number;
    duplicates_detected: number;
    errors?: { filename: string; error: string }[];
    reports: ReportSummary[];
  }> =>
    new Promise((resolve, reject) => {
      const formData = new FormData();
      const isBatch = files.length > 1;
      if (isBatch) {
        files.forEach((f) => formData.append("files", f));
      } else {
        formData.append("file", files[0]);
      }
      formData.append("channel", channel);
      formData.append("dataset_classification", datasetClassification);

      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}${isBatch ? "/reports/batch-upload" : "/reports/upload"}`);
      const token = getStoredToken();
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) onProgress(Math.round((ev.loaded / ev.total) * 100));
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText));
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || xhr.statusText));
          } catch {
            reject(new Error(xhr.responseText || `Upload failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error("Network error during upload"));
      xhr.send(formData);
    }),

  submitTextReport: (payload: {
    content: string;
    channel: string;
    filename?: string;
    dataset_classification: string;
    scam_category?: string;
  }) => req<ReportSummary>("/reports/text", { method: "POST", body: JSON.stringify(payload) }),

  listReports: (params?: {
    channel?: string;
    dataset_classification?: string;
    classification_label?: string;
    search?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.channel && params.channel !== "all") qs.set("channel", params.channel);
    if (params?.dataset_classification && params.dataset_classification !== "all")
      qs.set("dataset_classification", params.dataset_classification);
    if (params?.classification_label && params.classification_label !== "all")
      qs.set("classification_label", params.classification_label);
    if (params?.search) qs.set("search", params.search);
    qs.set("limit", String(params?.limit ?? 50));
    qs.set("offset", String(params?.offset ?? 0));
    return req<{ total: number; items: ReportSummary[] }>(`/reports?${qs.toString()}`);
  },

  getReport: (id: number) => req<ReportDetail>(`/reports/${id}`),
  reanalyzeReport: (id: number) => req<ReportDetail>(`/analysis/${id}`, { method: "POST" }),
  deleteReport: (id: number) => req<{ deleted: boolean }>(`/reports/${id}`, { method: "DELETE" }),

  listEntities: (params?: { entity_type?: string; search?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.entity_type && params.entity_type !== "all") qs.set("entity_type", params.entity_type);
    if (params?.search) qs.set("search", params.search);
    qs.set("limit", String(params?.limit ?? 80));
    return req<{ total: number; items: EntitySummary[] }>(`/entities?${qs.toString()}`);
  },
  getEntityDetail: (id: number) =>
    req<{ entity: EntitySummary; occurrences: EntityOccurrence[] }>(`/entities/${id}`),

  predictMessage: (text: string) =>
    req<ClassificationPrediction>("/classification/predict", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  trainClassifier: () => req<Record<string, unknown>>("/classification/train", { method: "POST" }),
  classificationMetrics: () =>
    req<{ latest: Record<string, unknown>; versions: Record<string, unknown>[] }>("/classification/metrics"),

  runCorrelation: (payload: {
    dataset_classification?: string;
    min_score?: number;
    include_threat_intel?: boolean;
    limit_reports?: number;
  }) =>
    req<{ pairs_evaluated: number; relationships_saved: number }>("/correlation/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCorrelations: (params?: { status?: string; priority_tier?: string; channel_pair?: string; min_score?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status && params.status !== "all") qs.set("status", params.status);
    if (params?.priority_tier && params.priority_tier !== "all") qs.set("priority_tier", params.priority_tier);
    if (params?.channel_pair && params.channel_pair !== "all") qs.set("channel_pair", params.channel_pair);
    if (params?.min_score) qs.set("min_score", String(params.min_score));
    return req<{ total: number; items: RelationshipRecord[] }>(`/correlation/results?${qs.toString()}`);
  },

  getRelationship: (id: number) => req<RelationshipRecord>(`/correlation/${id}`),

  decideRelationship: (
    id: number,
    payload: { decision: string; analyst_name: string; reason: string; notes: string }
  ) => req<RelationshipRecord>(`/correlation/${id}/decision`, { method: "POST", body: JSON.stringify(payload) }),

  getScoringSettings: () => req<ScoringConfig>("/correlation/settings"),
  updateScoringSettings: (cfg: ScoringConfig) =>
    req<ScoringConfig>("/correlation/settings", { method: "PUT", body: JSON.stringify(cfg) }),

  getGraph: (params?: {
    cluster_id?: number;
    node_types?: string[];
    relationship_status?: string;
    min_score?: number;
    limit_reports?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.node_types?.length) qs.set("node_types", params.node_types.join(","));
    if (params?.relationship_status) qs.set("relationship_status", params.relationship_status);
    if (params?.min_score !== undefined) qs.set("min_score", String(params.min_score));
    if (params?.limit_reports !== undefined) qs.set("limit_reports", String(params.limit_reports));
    const path = params?.cluster_id ? `/graph/${params.cluster_id}` : "/graph";
    return req<GraphResponse>(`${path}?${qs.toString()}`);
  },
  expandGraphNode: (nodeId: string) => req<GraphResponse>(`/graph/expand/${encodeURIComponent(nodeId)}`),

  listClusters: () => req<{ total: number; items: IncidentCluster[] }>("/clusters"),
  generateClusters: (minScore = 0.42) =>
    req<{ generated_count: number; items: IncidentCluster[] }>(`/clusters/generate?min_score=${minScore}`, { method: "POST" }),
  createCluster: (payload: { name: string; report_ids: number[]; summary: string }) =>
    req<IncidentCluster>("/clusters", { method: "POST", body: JSON.stringify(payload) }),
  updateCluster: (id: number, payload: Record<string, unknown>) =>
    req<IncidentCluster>(`/clusters/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),

  listCases: () => req<{ total: number; items: InvestigationCase[] }>("/cases"),
  createCase: (payload: {
    title: string;
    description: string;
    lead_analyst: string;
    report_ids: number[];
    cluster_ids: number[];
  }) => req<InvestigationCase>("/cases", { method: "POST", body: JSON.stringify(payload) }),
  updateCaseStatus: (id: number, status: string) =>
    req<InvestigationCase>(`/cases/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }),
  addCaseReports: (id: number, report_ids: number[]) =>
    req<InvestigationCase>(`/cases/${id}/reports`, { method: "POST", body: JSON.stringify({ report_ids }) }),
  addCaseNote: (id: number, author: string, note: string) =>
    req<InvestigationCase>(`/cases/${id}/notes`, { method: "POST", body: JSON.stringify({ author, note }) }),

  timeline: (params?: { entity?: string; report_id?: number; cluster_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.entity) qs.set("entity", params.entity);
    if (params?.report_id) qs.set("report_id", String(params.report_id));
    if (params?.cluster_id) qs.set("cluster_id", String(params.cluster_id));
    return req<{ total: number; items: TimelineItem[] }>(`/timeline?${qs.toString()}`);
  },

  lookupThreatIntel: (indicator: string, indicator_type: "url" | "domain") =>
    req<ThreatIntelItem>("/intelligence/lookup", {
      method: "POST",
      body: JSON.stringify({ indicator, indicator_type }),
    }),
  listThreatIntel: () =>
    req<{ urlhaus_configured: boolean; total: number; items: ThreatIntelItem[] }>("/intelligence/results"),

  listEvidence: (params?: { status?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status && params.status !== "all") qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    return req<{ total: number; items: EvidenceIntegrityItem[] }>(`/evidence?${qs.toString()}`);
  },
  verifyEvidence: (evidenceId: number) =>
    req<EvidenceIntegrityItem>(`/evidence/${evidenceId}/verify`, { method: "POST" }),

  listNotifications: () => req<{ unread_count: number; items: NotificationItem[] }>("/notifications"),
  markNotificationRead: (id: number) => req<{ id: number; is_read: boolean }>(`/notifications/${id}`, { method: "PATCH" }),
  markAllNotificationsRead: () => req<{ marked_all_read: boolean }>("/notifications/read-all", { method: "POST" }),

  globalSearch: (q: string) => req<GlobalSearchResults>(`/search?q=${encodeURIComponent(q)}`),

  listSavedViews: () => req<{ items: SavedViewItem[] }>("/views"),
  createSavedView: (payload: { name: string; target_section: string; filters: Record<string, unknown> }) =>
    req<SavedViewItem>("/views", { method: "POST", body: JSON.stringify(payload) }),
  renameSavedView: (id: number, name: string) =>
    req<SavedViewItem>(`/views/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
  deleteSavedView: (id: number) => req<{ deleted: boolean }>(`/views/${id}`, { method: "DELETE" }),

  listJobs: () => req<{ items: Record<string, unknown>[] }>("/jobs"),
  createBackup: () => req<Record<string, unknown>>("/system/backup", { method: "POST" }),
  listBackups: () => req<{ items: Record<string, unknown>[] }>("/system/backups"),

  datasetSummary: () =>
    req<{ public_reports: number; synthetic_reports: number; duplicate_reports: number; total_reports: number }>(
      "/datasets/summary"
    ),
  loadPublicDataset: (limit = 60) =>
    req<Record<string, unknown>>(`/datasets/load-public?limit=${limit}`, { method: "POST" }),
  loadSyntheticDataset: () => req<Record<string, unknown>>("/datasets/load-synthetic", { method: "POST" }),

  runEvaluation: () => req<Record<string, unknown>>("/evaluation/run", { method: "POST" }),
  getEvaluationResults: () => req<Record<string, unknown>>("/evaluation/results"),
  auditLogs: () => req<{ total: number; items: Record<string, unknown>[] }>("/audit"),
  verifyAuditChain: () =>
    req<{
      total_records: number;
      verified_hashed_records: number;
      legacy_unhashed_records: number;
      broken_links: unknown[];
      status: string;
      note: string;
    }>("/audit/verify"),

  // V2 Endpoints: Campaign DNA, Comparison, Lineage, Detection Rules, Investigation Assistant
  listCampaigns: () => req<{ total: number; items: CampaignCandidate[] }>("/campaigns"),
  analyzeCampaigns: (minScore = 0.25) =>
    req<{ generated_count: number; items: CampaignCandidate[] }>(`/campaigns/analyse?min_score=${minScore}`, {
      method: "POST",
    }),
  getCampaign: (id: number) => req<CampaignCandidate>(`/campaigns/${id}`),
  decideCampaign: (id: number, decision: string, note: string) =>
    req<CampaignCandidate>(`/campaigns/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    }),

  compareReports: (reportIds: number[]) =>
    req<ReportComparisonData>(`/correlation/compare?report_ids=${reportIds.join(",")}`),

  getReportLineage: (reportId: number) => req<ReportLineageData>(`/evidence/lineage/${reportId}`),

  listRules: () => req<{ total: number; items: DetectionRuleItem[] }>("/rules"),
  createRule: (payload: {
    name: string;
    description: string;
    rule_type: string;
    severity: string;
    conditions: Record<string, unknown>;
    explanation_template: string;
  }) => req<DetectionRuleItem>("/rules", { method: "POST", body: JSON.stringify(payload) }),
  updateRule: (id: number, payload: Record<string, unknown>) =>
    req<DetectionRuleItem>(`/rules/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  testRule: (id: number, datasetScope = "all") =>
    req<{ rule: DetectionRuleItem; latest_run: NonNullable<DetectionRuleItem["runs"]>[number] }>(
      `/rules/${id}/test?dataset_scope=${encodeURIComponent(datasetScope)}`,
      { method: "POST" }
    ),

  askAssistant: (payload: { query: string; case_id?: number; campaign_id?: number }) =>
    req<AssistantResponse>("/assistant/query", { method: "POST", body: JSON.stringify(payload) }),

  analyticsReports: (params?: {
    channel?: string;
    classification_label?: string;
    dataset_classification?: string;
    date_from?: string;
    date_to?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.channel && params.channel !== "all") qs.set("channel", params.channel);
    if (params?.classification_label && params.classification_label !== "all")
      qs.set("classification_label", params.classification_label);
    if (params?.dataset_classification && params.dataset_classification !== "all")
      qs.set("dataset_classification", params.dataset_classification);
    if (params?.date_from) qs.set("date_from", params.date_from);
    if (params?.date_to) qs.set("date_to", params.date_to);
    return req<Record<string, unknown>>(`/analytics/reports?${qs.toString()}`);
  },

  analyticsCorrelation: (params?: {
    channel_pair?: string;
    status?: string;
    min_score?: number;
    max_score?: number;
    entity_type?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.channel_pair && params.channel_pair !== "all") qs.set("channel_pair", params.channel_pair);
    if (params?.status && params.status !== "all") qs.set("status", params.status);
    if (params?.min_score !== undefined) qs.set("min_score", String(params.min_score));
    if (params?.max_score !== undefined) qs.set("max_score", String(params.max_score));
    if (params?.entity_type && params.entity_type !== "all") qs.set("entity_type", params.entity_type);
    return req<Record<string, unknown>>(`/analytics/correlation?${qs.toString()}`);
  },

  analyticsEntities: (params?: { entity_type?: string; dataset_classification?: string }) => {
    const qs = new URLSearchParams();
    if (params?.entity_type && params.entity_type !== "all") qs.set("entity_type", params.entity_type);
    if (params?.dataset_classification && params.dataset_classification !== "all")
      qs.set("dataset_classification", params.dataset_classification);
    return req<Record<string, unknown>>(`/analytics/entities?${qs.toString()}`);
  },

  analyticsModels: () => req<Record<string, unknown>>("/analytics/models"),
};
