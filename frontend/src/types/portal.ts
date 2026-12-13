export type UserRole = "employee" | "support_agent" | "admin";

export interface Organization {
  id: string;
  name: string;
  slug: string;
}

export interface User {
  id: string;
  organization_id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  organization: Organization;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface AuthConfig {
  allow_employee_registration: boolean;
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
  milestone: string;
  timestamp: string;
}

export interface PaginatedUsersResponse {
  items: User[];
  total: number;
  limit: number;
  offset: number;
}

export interface RolePortalSummary {
  role: UserRole;
  organization_id: string;
  organization_name: string;
  active_users_in_org: number | null;
}

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "awaiting_indexing"
  | "indexed"
  | "failed"
  | "archived";

export type AccessScope = "organization" | "role_restricted";

export interface KnowledgeDocument {
  id: string;
  organization_id: string;
  title: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  checksum: string;
  uploaded_by: string | null;
  access_scope: AccessScope;
  allowed_roles: string[];
  department?: string;
  version: number;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number;
  chunk_count: number;
  created_at: string;
  indexed_at: string | null;
  last_reviewed_at?: string | null;
  updated_at: string;
}

export interface IngestionJob {
  id: string;
  document_id: string;
  organization_id: string;
  status: "pending" | "running" | "completed" | "failed";
  error_message: string | null;
  chunks_created: number;
  created_at: string;
  completed_at: string | null;
}

export interface DocumentUploadResponse {
  document: KnowledgeDocument;
  job: IngestionJob;
  deduplicated: boolean;
}

export interface DocumentContentResponse {
  id: string;
  title: string;
  original_filename: string;
  file_type: string;
  version: number;
  editable: boolean;
  content: string;
}

export interface PaginatedDocumentsResponse {
  items: KnowledgeDocument[];
  total: number;
  limit: number;
  offset: number;
}

export interface SearchPreviewItem {
  chunk_id: string;
  document_id: string;
  document_title: string;
  file_type: string;
  version: number;
  page_number: number;
  section_title: string;
  snippet: string;
  status: DocumentStatus;
}

export interface SearchPreviewResponse {
  query: string;
  items: SearchPreviewItem[];
  total: number;
}

export interface RetrievedChunk {
  chunk_id: string;
  document_id: string;
  document_title: string;
  file_type: string;
  version: number;
  page_number: number;
  section_title: string;
  content: string;
  bm25_rank: number | null;
  dense_rank: number | null;
  rrf_rank: number;
  rrf_score: number;
}

export interface RetrievalResponse {
  question: string;
  normalized_query: string;
  chunks: RetrievedChunk[];
  retrieval_route: string;
  reranker_used: boolean;
  rerank_fallback_reason: string | null;
  timings_ms: Record<string, number>;
}

export interface DiagnosticCandidate {
  chunk_id: string;
  document_id: string;
  document_title: string;
  section_title: string;
  page_number: number;
  rank: number;
  score: number;
  excerpt: string;
}

export interface RetrievalDiagnosticsResponse extends RetrievalResponse {
  bm25_candidates: DiagnosticCandidate[];
  dense_candidates: DiagnosticCandidate[];
  rrf_candidates: RetrievedChunk[];
}

export type ModelPreference = "auto" | "groq" | "gemini" | "ollama";

export interface MultiModelProvidersStatus {
  routing_mode: ModelPreference;
  groq: { status: string; model: string };
  gemini: { status: string; model: string };
  ollama: {
    status: string;
    model: string;
    vision_model: string;
    available_models: string[];
  };
}

export interface ChatStatus {
  llm_configured: boolean;
  llm_model: string;
  tavily_configured: boolean;
  public_web_configured: boolean;
  multimodal_ready?: boolean;
  providers?: MultiModelProvidersStatus;
}

export interface Conversation {
  id: string;
  organization_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatCitation {
  source_type: "private_kb" | "public_web";
  title: string;
  document_id?: string;
  chunk_id?: string;
  version?: number;
  page_number?: number;
  section_title?: string;
  url?: string;
  published_date?: string | null;
}

export interface TicketDraft {
  title: string;
  description: string;
  category: string;
  suggested_priority: "P1" | "P2" | "P3" | "P4";
  attempted_sources: string[];
  requires_confirmation: boolean;
}

export interface ActionApprovalVerification {
  status: string;
  checked_at: string;
  summary: string;
  checks: string[];
}

export interface ActionApproval {
  id: string;
  conversation_id: string;
  action_name: string;
  reason: string;
  impact_summary: string;
  parameters: Record<string, unknown>;
  status: "pending" | "executed" | "rejected" | "expired";
  verification: ActionApprovalVerification | null;
  expires_at: string;
  decided_at: string | null;
  created_at: string;
}

export interface SystemStatus {
  primary_database: string;
  mongodb_status: "connected" | "not_configured" | "unreachable";
  llm_mode: string;
  llm_providers?: MultiModelProvidersStatus;
  vector_store: string;
  users: number;
  conversations: number;
  tickets: number;
  shared_docs: number;
  private_uploads: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  source_used: string | null;
  citations: ChatCitation[];
  verification_status: string | null;
  verification_reasons: string[];
  issue_category: string | null;
  suggested_priority: string | null;
  needs_clarification: boolean;
  suggested_next_step: string | null;
  ticket_draft: TicketDraft | null;
  approval_request?: ActionApproval | null;
  workflow_trace: Array<{ node: string; duration_ms: number; summary: string }> | null;
  model_name: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  latency_ms: number | null;
  feedback_rating: "up" | "down" | null;
  feedback_comment: string | null;
  created_at: string;
}

export type TicketPriority = "P1" | "P2" | "P3" | "P4";
export type TicketStatus =
  | "OPEN"
  | "ASSIGNED"
  | "IN_PROGRESS"
  | "WAITING_FOR_USER"
  | "RESOLVED"
  | "CLOSED";

export interface Ticket {
  id: string;
  ticket_number: string;
  organization_id: string;
  requester_id: string;
  assignee_id: string | null;
  title: string;
  description: string;
  category: string;
  priority: TicketPriority;
  status: TicketStatus;
  source_conversation_id: string | null;
  source_used: string | null;
  resolution_notes: string | null;
  first_response_due_at: string | null;
  resolution_due_at: string | null;
  escalation_at: string | null;
  first_response_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  sla_status: string;
}

export interface TicketEvent {
  id: string;
  ticket_id: string;
  actor_id: string | null;
  event_type: string;
  old_value: string | null;
  new_value: string | null;
  visibility: "public" | "internal";
  created_at: string;
}

export interface TicketComment {
  id: string;
  ticket_id: string;
  author_id: string;
  body: string;
  visibility: "public" | "internal";
  created_at: string;
}

export interface TicketDetail extends Ticket {
  events: TicketEvent[];
  comments: TicketComment[];
}

export interface PaginatedTicketsResponse {
  items: Ticket[];
  total: number;
  limit: number;
  offset: number;
}

export interface DraftConfirmResponse {
  decision: string;
  idempotency_key: string;
  ticket: Ticket | null;
}

export interface TicketSummary {
  total_tickets: number;
  open_tickets: number;
  in_progress_tickets: number;
  resolved_tickets: number;
  at_risk_or_breached_sla: number;
}

export interface SLAPolicy {
  id: string;
  organization_id: string;
  priority: TicketPriority;
  first_response_minutes: number;
  resolution_minutes: number;
  business_hours_only: boolean;
  business_start_hour: number;
  business_end_hour: number;
  timezone_name: string;
  enabled: boolean;
}

export interface ObservabilityMetrics {
  total_ai_requests: number;
  source_counts: Record<string, number>;
  verification_counts: Record<string, number>;
  average_latency_ms: number | null;
  p95_latency_ms: number | null;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  indexed_documents: number;
  failed_documents: number;
  total_tickets: number;
  unresolved_tickets: number;
  at_risk_or_breached_sla: number;
}

export interface AuditLogItem {
  id: string;
  organization_id: string | null;
  actor_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  details: Record<string, unknown>;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}

export interface PaginatedAuditLogsResponse {
  items: AuditLogItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface ITSMIntegration {
  id: string;
  provider: "servicenow" | "jira" | "microsoft_365";
  enabled: boolean;
  webhook_url: string;
  project_or_queue: string;
  last_sync_status: string;
  last_sync_detail: string | null;
  synced_count: number;
  last_synced_at: string | null;
}

export interface ProactiveInsights {
  incident_alerts: Array<{
    severity: string;
    category: string;
    title: string;
    recommendation: string;
  }>;
  stale_documents: Array<{
    id: string;
    title: string;
    last_reviewed_at: string;
  }>;
  cache_stats: {
    entries: number;
    hits: number;
    misses: number;
    hit_rate_pct: number;
  };
  self_service_resolution_rate_pct: number;
}

export interface BenchmarkResult {
  queries_evaluated: number;
  recall_at_5: number;
  avg_retrieval_ms: number;
  faithfulness_rate_pct: number;
  cache_hit_rate_pct: number;
  estimated_cost_savings_pct: number;
  details: Array<{
    query: string;
    hits: number;
    matched: boolean;
    latency_ms: number;
  }>;
}
