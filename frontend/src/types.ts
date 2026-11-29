export type NavSection =
  | "overview"
  | "notifications"
  | "health"
  | "upload"
  | "analysis"
  | "detection"
  | "correlation"
  | "compare"
  | "entities"
  | "graph"
  | "campaigns"
  | "clusters"
  | "timeline"
  | "evidence"
  | "cases"
  | "workspace"
  | "assistant"
  | "views"
  | "analytics"
  | "intelligence"
  | "datasets"
  | "performance"
  | "rules"
  | "audit"
  | "exports"
  | "settings"
  | "search";

export interface UserAccount {
  id: number;
  email: string;
  full_name: string;
  role: "administrator" | "investigator" | "viewer" | string;
}

export interface HealthStatus {
  status: string;
  app: string;
  version: string;
  database: string;
  ml_model_available: boolean;
  ml_model_version: string | null;
  urlhaus_configured: boolean;
  subsystems?: Record<string, { status: string; detail: string }>;
  counts: {
    reports: number;
    entities: number;
    relationships: number;
    clusters: number;
    cases: number;
    evidence?: number;
    unread_notifications?: number;
  };
}

export interface DashboardOverview {
  metrics: {
    total_reports: number;
    suspicious_reports: number;
    non_suspicious_reports?: number;
    unscored_reports?: number;
    total_entities?: number;
    unique_urls_domains: number;
    extracted_phones: number;
    extracted_emails: number;
    candidate_relationships?: number;
    candidate_clusters: number;
    confirmed_relationships: number;
    pending_investigations: number;
    active_cases?: number;
  };
  reports_over_time: { period: string; count: number; suspicious?: number; relationships?: number }[];
  reports_by_channel: { channel: string; count: number }[];
  scam_categories: { category: string; count: number }[];
  suspicious_breakdown: { label: string; count: number }[];
  relationship_status_counts?: { status: string; count: number }[];
  case_status_counts?: { status: string; count: number }[];
  investigation_status_counts?: { status: string; count: number }[];
  investigation_priorities?: {
    key: string;
    title: string;
    count: number;
    severity: "critical" | "warning" | "info" | "normal" | string;
    detail: string;
    target_section: NavSection;
  }[];
  activity_timeline: {
    id: number;
    report_id?: number | null;
    cluster_id?: number | null;
    event_type: string;
    date_source: string;
    timestamp: string;
    title: string;
  }[];
  frequent_domains: {
    id: number;
    domain: string;
    frequency: number;
    is_common_indicator: boolean;
  }[];
  frequent_phones?: {
    id: number;
    value: string;
    frequency: number;
    is_common_indicator: boolean;
  }[];
  frequent_organisations?: {
    id: number;
    value: string;
    frequency: number;
    is_common_indicator: boolean;
  }[];
  cross_channel_stats: { channel_pair: string; count: number }[];
  recent_investigations: {
    id: number;
    case_uid: string;
    title: string;
    status: string;
    lead_analyst: string;
    updated_at: string;
  }[];
  priority_queue?: {
    id: number;
    report_a_uid: string;
    report_b_uid: string;
    channel_pair: string;
    overall_score: number;
    priority_tier: string;
    status: string;
  }[];
  recent_reports?: {
    id: number;
    report_uid: string;
    filename: string;
    channel: string;
    classification_label: string | null;
    upload_timestamp: string;
  }[];
  top_entities?: {
    id: number;
    entity_type: string;
    normalized_value: string;
    frequency: number;
    is_common_indicator: boolean;
  }[];
  filter_options: {
    channels: string[];
    categories: string[];
  };
}

export interface ExtractedEntity {
  id: number;
  entity_id: number;
  original_value: string;
  normalized_value: string;
  entity_type: string;
  start_offset: number;
  end_offset: number;
  extraction_method: string;
  confidence: number | null;
  supporting_excerpt: string;
  is_common_indicator: boolean;
}

export interface ReportSummary {
  id: number;
  report_uid: string;
  filename: string;
  channel: string;
  source_type: string;
  dataset_classification: string;
  processing_status: string;
  duplicate_of_report_id: number | null;
  scam_category: string;
  ground_truth_label: string | null;
  classification_label: string | null;
  classification_probability: number | null;
  classifier_model_version: string | null;
  report_timestamp: string | null;
  upload_timestamp: string;
  entity_count: number;
  excerpt: string;
}

export interface ReportDetail extends ReportSummary {
  original_content: string;
  preprocessed_text: string;
  metadata: Record<string, unknown>;
  classification_explanation: {
    top_features?: { feature: string; contribution: number; direction: string }[];
    explanation?: string;
  };
  entities: ExtractedEntity[];
}

export interface EntitySummary {
  id: number;
  entity_type: string;
  normalized_value: string;
  canonical_sample: string;
  frequency: number;
  is_common_indicator: boolean;
  first_observed: string;
  last_observed: string;
  report_count: number;
  channels: string[];
}

export interface EntityOccurrence {
  report_id: number;
  report_uid: string;
  channel: string;
  filename: string;
  dataset_classification: string;
  original_value: string;
  start_offset: number;
  end_offset: number;
  extraction_method: string;
  confidence: number | null;
  supporting_excerpt: string;
  upload_timestamp: string;
}

export interface ClassificationPrediction {
  available: boolean;
  predicted_label: string | null;
  suspicious_probability: number | null;
  model_version: string | null;
  top_features: { feature: string; contribution: number; direction: string }[];
  explanation: string;
}

export interface RelationshipEvidence {
  id: number;
  evidence_type: string;
  indicator_value: string;
  entity_id: number | null;
  weight_contribution: number;
  rarity_weight: number;
  details: Record<string, unknown>;
}

export interface AnalystDecision {
  id: number;
  analyst_name: string;
  decision: string;
  previous_decision: string;
  reason: string;
  notes: string;
  decided_at: string;
}

export interface RelationshipRecord {
  id: number;
  report_a_id: number;
  report_b_id: number;
  report_a_uid: string;
  report_b_uid: string;
  report_a_channel: string;
  report_b_channel: string;
  report_a_excerpt: string;
  report_b_excerpt: string;
  channel_pair: string;
  overall_score: number;
  priority_tier: string;
  exact_entity_score: number;
  rarity_score: number;
  semantic_score: number;
  temporal_score: number;
  threat_intel_score: number;
  status: string;
  explanation_text: string;
  missing_evidence: string[];
  counter_evidence: string[];
  temporal_details: Record<string, unknown>;
  semantic_model_version: string;
  evidence_items: RelationshipEvidence[];
  decisions: AnalystDecision[];
  created_at: string;
  updated_at: string;
}

export interface GraphResponse {
  nodes: {
    id: string;
    label: string;
    node_type: string;
    visual_type?: string;
    status: string;
    channel: string;
    degree: number;
    metadata: Record<string, unknown>;
  }[];
  edges: {
    id: string;
    source: string;
    target: string;
    edge_type: string;
    label: string;
    weight: number;
    relationship_id: number | null;
    metadata: Record<string, unknown>;
  }[];
  stats: {
    node_count: number;
    edge_count: number;
    connected_components: number;
    density: number;
  };
}

export interface IncidentCluster {
  id: number;
  cluster_uid: string;
  name: string;
  cluster_type: string;
  analyst_status: string;
  channel_diversity: number;
  report_ids: number[];
  shared_entities: { entity_type: string; normalized_value: string; report_count: number }[];
  summary: string;
  created_at: string;
  updated_at: string;
}

export interface InvestigationCase {
  id: number;
  case_uid: string;
  title: string;
  description: string;
  status: string;
  lead_analyst: string;
  report_ids: number[];
  linked_cluster_ids: number[];
  notes: { author: string; note: string; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface TimelineItem {
  id: number;
  report_id: number | null;
  cluster_id: number | null;
  entity_value: string | null;
  event_type: string;
  date_source: string;
  event_timestamp: string;
  title: string;
  details: string;
}

export interface ThreatIntelItem {
  id: number;
  indicator_value: string;
  indicator_type: string;
  source: string;
  lookup_status: "confirmed_match" | "no_match" | "unavailable" | "not_configured" | string;
  threat_level: string | null;
  tags: string[];
  raw_summary: string;
  retrieved_at: string;
  cached?: boolean;
}

export interface ScoringConfig {
  weight_exact_entity: number;
  weight_rarity: number;
  weight_semantic: number;
  weight_temporal: number;
  weight_threat_intel: number;
  high_priority_threshold: number;
  medium_priority_threshold: number;
  low_priority_threshold: number;
  temporal_window_hours: number;
}

export interface EvidenceIntegrityItem {
  id: number;
  evidence_uid: string;
  report_id: number;
  report_uid: string;
  channel: string;
  sha256_hash: string;
  original_filename: string;
  stored_filename: string;
  file_size_bytes: number;
  content_type: string;
  uploader_identity: string;
  custody_events: { action: string; actor: string; timestamp: string; details: string }[];
  verification_status: string;
  last_verified_at: string | null;
  acquired_at: string;
  disclaimer: string;
}

export interface NotificationItem {
  id: number;
  category: string;
  severity: string;
  title: string;
  message: string;
  target_type: string | null;
  target_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface SavedViewItem {
  id: number;
  name: string;
  target_section: string;
  filters: Record<string, unknown>;
  owner_email: string;
}

export interface GlobalSearchResults {
  query: string;
  total: number;
  reports: { id: number; report_uid: string; channel: string; filename: string; excerpt: string; classification_label: string | null }[];
  entities: { id: number; entity_type: string; normalized_value: string; frequency: number }[];
  cases: { id: number; case_uid: string; title: string; status: string }[];
  clusters: { id: number; cluster_uid: string; name: string; cluster_type: string }[];
  evidence: { id: number; evidence_uid: string; report_id: number; original_filename: string; sha256_hash: string; verification_status: string }[];
}

export interface CampaignCandidate {
  id: number;
  campaign_uid: string;
  name: string;
  analyst_status: "machine_suggested" | "confirmed" | "rejected" | "needs_review" | string;
  strength_score: number;
  channel_diversity: number;
  channels: string[];
  report_ids: number[];
  shared_indicators: {
    entity_id: number;
    entity_type: string;
    value: string;
    report_count: number;
    is_common_indicator: boolean;
  }[];
  impersonated_brands: string[];
  requested_actions: string[];
  monetary_patterns: string[];
  language_patterns: string[];
  temporal_pattern: {
    first_seen?: string;
    last_seen?: string;
    span_hours?: number;
    source_dates_present?: number;
  };
  supporting_evidence: string[];
  counter_evidence: string[];
  missing_evidence: string[];
  analyst_note: string;
  reports?: {
    id: number;
    report_uid: string;
    channel: string;
    filename: string;
    scam_category: string;
    classification_label: string | null;
    classification_probability: number | null;
    dataset_classification: string;
    excerpt: string;
  }[];
}

export interface ReportLineageData {
  disclaimer: string;
  stage_1_original_file: {
    evidence_uid: string;
    original_filename: string;
    sha256_hash: string;
    file_size_bytes: number;
    content_type: string;
    uploader_identity: string;
    verification_status: string;
    acquired_at: string;
  } | null;
  stage_2_report: {
    id: number;
    report_uid: string;
    channel: string;
    source_type: string;
    dataset_classification: string;
    processing_status: string;
    upload_timestamp: string;
    report_timestamp: string | null;
    original_excerpt: string;
  };
  stage_3_entities: {
    entity_id: number;
    entity_type: string;
    original_value: string;
    normalized_value: string;
    start_offset: number;
    end_offset: number;
    extraction_method: string;
    confidence: number | null;
    supporting_excerpt: string;
  }[];
  stage_4_classification: {
    classification_label: string | null;
    classification_probability: number | null;
    classifier_model_version: string | null;
  };
  stage_5_relationships: {
    relationship_id: number;
    peer_report_id: number;
    peer_report_uid: string;
    channel_pair: string;
    overall_score: number;
    priority_tier: string;
    status: string;
  }[];
  stage_6_decisions: {
    id: number;
    relationship_id: number;
    analyst_name: string;
    decision: string;
    previous_decision: string;
    reason: string;
    decided_at: string;
  }[];
  stage_7_cases: {
    case_id: number;
    case_uid: string;
    title: string;
    status: string;
    lead_analyst: string;
  }[];
}

export interface ReportComparisonData {
  reports: {
    id: number;
    report_uid: string;
    channel: string;
    filename: string;
    dataset_classification: string;
    classification_label: string | null;
    classification_probability: number | null;
    report_timestamp: string | null;
    upload_timestamp: string;
    original_content: string;
    entities: {
      entity_id: number;
      entity_type: string;
      normalized_value: string;
      original_value: string;
      start_offset: number;
      end_offset: number;
      is_common_indicator: boolean;
    }[];
  }[];
  shared_indicators: {
    entity_id: number;
    entity_type: string;
    normalized_value: string;
    is_common_indicator: boolean;
  }[];
  unique_indicators: Record<string, { entity_type: string; normalized_value: string }[]>;
  primary_pair_analysis: {
    report_a_uid: string;
    report_b_uid: string;
    semantic_similarity: number;
    semantic_model_version: string;
    semantic_method: string;
    temporal_distance_hours: number | null;
    stored_relationship: {
      id: number;
      overall_score: number;
      priority_tier: string;
      status: string;
      exact_entity_score: number;
      rarity_score: number;
      semantic_score: number;
      temporal_score: number;
      threat_intel_score: number;
    } | null;
    counter_evidence: string[];
    missing_evidence: string[];
    explanation: string;
  };
}

export interface DetectionRuleItem {
  id: number;
  rule_uid: string;
  name: string;
  description: string;
  rule_type: string;
  severity: string;
  enabled: boolean;
  version: number;
  conditions: Record<string, unknown>;
  explanation_template: string;
  created_by: string;
  last_match_count: number | null;
  last_run_at: string | null;
  runs?: {
    id: number;
    rule_version: number;
    dataset_scope: string;
    reports_scanned: number;
    match_count: number;
    false_positive_notes_count: number;
    matches: {
      indicator: string;
      entity_type: string;
      report_uids: string[];
      report_count: number;
      possible_false_positive: boolean;
      note: string;
    }[];
    executed_by: string;
    executed_at: string;
  }[];
}

export interface AssistantResponse {
  query: string;
  grounded: boolean;
  facts: string[];
  analytical_interpretation: string[];
  missing_information: string[];
  citations: { type: string; id: number; ref: string; detail: string }[];
  safety_note: string;
}
