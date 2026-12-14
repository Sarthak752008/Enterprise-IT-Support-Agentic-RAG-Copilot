import type {
  ActionApproval,
  AuthConfig,
  AuthTokenResponse,
  BenchmarkResult,
  ChatMessage,
  ChatStatus,
  Conversation,
  DocumentContentResponse,
  DocumentUploadResponse,
  DraftConfirmResponse,
  HealthStatus,
  ITSMIntegration,
  KnowledgeDocument,
  ModelPreference,
  ObservabilityMetrics,
  PaginatedAuditLogsResponse,
  PaginatedDocumentsResponse,
  PaginatedTicketsResponse,
  PaginatedUsersResponse,
  ProactiveInsights,
  RetrievalDiagnosticsResponse,
  RetrievalResponse,
  RolePortalSummary,
  SearchPreviewResponse,
  SLAPolicy,
  SystemStatus,
  Ticket,
  TicketComment,
  TicketDetail,
  TicketPriority,
  TicketStatus,
  TicketSummary,
  User,
  UserRole,
} from "@/types/portal";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<AuthTokenResponse | null> | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string };
      if (first?.msg) return first.msg;
    }
  } catch {
    // Gateway errors can contain an HTML page instead of an API error.
  }
  if ([502, 503, 504].includes(response.status)) {
    return "The demo server is temporarily unavailable. Wait a moment, then try again.";
  }
  return response.statusText || "Request failed";
}

export async function refreshAccessSession(): Promise<AuthTokenResponse | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    const csrfToken = readCookie("copilot_csrf_token");
    if (!csrfToken) {
      inMemoryAccessToken = null;
      return null;
    }

    const res = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: {
        "X-CSRF-Token": csrfToken,
      },
    });
    if (!res.ok) {
      inMemoryAccessToken = null;
      return null;
    }
    const data = (await res.json()) as AuthTokenResponse;
    inMemoryAccessToken = data.access_token;
    return data;
  })().finally(() => {
    refreshPromise = null;
  });

  return refreshPromise;
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOnUnauthorized = true
): Promise<T> {
  const headers = new Headers(options.headers);
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (response.status === 401 && retryOnUnauthorized) {
    const refreshed = await refreshAccessSession();
    if (refreshed) {
      return apiRequest<T>(path, options, false);
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorDetail(response));
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthStatus> {
    return apiRequest<HealthStatus>("/api/v1/health", {}, false);
  },

  getAuthConfig(): Promise<AuthConfig> {
    return apiRequest<AuthConfig>("/api/v1/auth/config", {}, false);
  },

  async login(email: string, password: string): Promise<AuthTokenResponse> {
    const data = await apiRequest<AuthTokenResponse>(
      "/api/v1/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false
    );
    inMemoryAccessToken = data.access_token;
    return data;
  },

  listDevAccounts(): Promise<
    Array<{ email: string; full_name: string; role: string }>
  > {
    return apiRequest<
      Array<{ email: string; full_name: string; role: string }>
    >("/api/v1/auth/dev-accounts", {}, false);
  },

  revealDevPassword(
    email: string,
    pin: string
  ): Promise<{ email: string; password: string }> {
    return apiRequest<{ email: string; password: string }>(
      "/api/v1/auth/dev-accounts/reveal",
      {
        method: "POST",
        body: JSON.stringify({ email, pin }),
      },
      false
    );
  },

  async register(
    full_name: string,
    email: string,
    password: string
  ): Promise<AuthTokenResponse> {
    const data = await apiRequest<AuthTokenResponse>(
      "/api/v1/auth/register",
      {
        method: "POST",
        body: JSON.stringify({ full_name, email, password }),
      },
      false
    );
    inMemoryAccessToken = data.access_token;
    return data;
  },

  async logout(): Promise<void> {
    const csrfToken = readCookie("copilot_csrf_token");
    try {
      await apiRequest<{ detail: string }>(
        "/api/v1/auth/logout",
        {
          method: "POST",
          headers: csrfToken ? { "X-CSRF-Token": csrfToken } : {},
        },
        false
      );
    } finally {
      inMemoryAccessToken = null;
    }
  },

  getMe(): Promise<User> {
    return apiRequest<User>("/api/v1/auth/me");
  },

  listUsers(limit = 25, offset = 0): Promise<PaginatedUsersResponse> {
    return apiRequest<PaginatedUsersResponse>(
      `/api/v1/users?limit=${limit}&offset=${offset}`
    );
  },

  updateUser(
    userId: string,
    payload: { role?: UserRole; is_active?: boolean }
  ): Promise<User> {
    return apiRequest<User>(`/api/v1/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  getPortalSummary(rolePath: "employee-summary" | "support-summary" | "admin-summary"): Promise<RolePortalSummary> {
    return apiRequest<RolePortalSummary>(`/api/v1/portal/${rolePath}`);
  },

  listDocuments(params?: {
    q?: string;
    status?: string;
    file_type?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedDocumentsResponse> {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.status) qs.set("status", params.status);
    if (params?.file_type) qs.set("file_type", params.file_type);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const query = qs.toString();
    return apiRequest<PaginatedDocumentsResponse>(
      `/api/v1/knowledge/documents${query ? `?${query}` : ""}`
    );
  },

  uploadDocument(
    formData: FormData,
    adminApiKey?: string
  ): Promise<DocumentUploadResponse> {
    const headers: Record<string, string> = {};
    if (adminApiKey && adminApiKey.trim()) {
      headers["X-Admin-API-Key"] = adminApiKey.trim();
    }
    return apiRequest<DocumentUploadResponse>("/api/v1/knowledge/documents", {
      method: "POST",
      headers,
      body: formData,
    });
  },

  reprocessDocument(documentId: string): Promise<DocumentUploadResponse> {
    return apiRequest<DocumentUploadResponse>(
      `/api/v1/knowledge/documents/${documentId}/reprocess`,
      { method: "POST" }
    );
  },

  archiveDocument(documentId: string): Promise<KnowledgeDocument> {
    return apiRequest<KnowledgeDocument>(
      `/api/v1/knowledge/documents/${documentId}`,
      { method: "DELETE" }
    );
  },

  createDocInEditor(payload: {
    title: string;
    content: string;
    access_scope?: "organization" | "role_restricted";
    allowed_roles?: string[];
  }): Promise<DocumentUploadResponse> {
    return apiRequest<DocumentUploadResponse>(
      "/api/v1/knowledge/documents/create-doc",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getDocumentContent(documentId: string): Promise<DocumentContentResponse> {
    return apiRequest<DocumentContentResponse>(
      `/api/v1/knowledge/documents/${documentId}/content`
    );
  },

  updateDocInEditor(
    documentId: string,
    payload: { title: string; content: string }
  ): Promise<DocumentUploadResponse> {
    return apiRequest<DocumentUploadResponse>(
      `/api/v1/knowledge/documents/${documentId}/content`,
      {
        method: "PUT",
        body: JSON.stringify(payload),
      }
    );
  },

  async downloadDocumentBlob(documentId: string): Promise<Blob> {
    const headers = new Headers();
    if (inMemoryAccessToken) {
      headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
    }
    const res = await fetch(
      `${API_BASE_URL}/api/v1/knowledge/documents/${documentId}/download`,
      { headers, credentials: "include" }
    );
    if (!res.ok) {
      throw new ApiError(res.status, "Unable to download document.");
    }
    return res.blob();
  },

  searchKnowledgePreview(
    q: string,
    fileType?: string
  ): Promise<SearchPreviewResponse> {
    const qs = new URLSearchParams({ q });
    if (fileType) qs.set("file_type", fileType);
    return apiRequest<SearchPreviewResponse>(
      `/api/v1/knowledge/search-preview?${qs.toString()}`
    );
  },

  retrieveKnowledge(
    query: string,
    topK = 5,
    mode: "hybrid" | "bm25" | "dense" = "hybrid"
  ): Promise<RetrievalResponse> {
    return apiRequest<RetrievalResponse>("/api/v1/knowledge/retrieve", {
      method: "POST",
      body: JSON.stringify({ query, top_k: topK, mode }),
    });
  },

  retrieveDiagnostics(
    query: string,
    topK = 5
  ): Promise<RetrievalDiagnosticsResponse> {
    return apiRequest<RetrievalDiagnosticsResponse>(
      "/api/v1/knowledge/diagnostics",
      {
        method: "POST",
        body: JSON.stringify({ query, top_k: topK }),
      }
    );
  },

  getChatStatus(): Promise<ChatStatus> {
    return apiRequest<ChatStatus>("/api/v1/chat/status");
  },

  listConversations(): Promise<Conversation[]> {
    return apiRequest<Conversation[]>("/api/v1/chat/conversations");
  },

  createConversation(title = "New IT Support Chat"): Promise<Conversation> {
    return apiRequest<Conversation>("/api/v1/chat/conversations", {
      method: "POST",
      body: JSON.stringify({ title }),
    });
  },

  renameConversation(
    conversationId: string,
    title: string
  ): Promise<Conversation> {
    return apiRequest<Conversation>(
      `/api/v1/chat/conversations/${conversationId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }
    );
  },

  async exportConversationMarkdown(conversationId: string): Promise<string> {
    const headers = new Headers();
    if (inMemoryAccessToken) {
      headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
    }
    const res = await fetch(
      `${API_BASE_URL}/api/v1/chat/conversations/${conversationId}/export`,
      { headers, credentials: "include" }
    );
    if (!res.ok) {
      throw new ApiError(res.status, "Unable to export conversation.");
    }
    return res.text();
  },

  deleteConversation(conversationId: string): Promise<{ detail: string }> {
    return apiRequest<{ detail: string }>(
      `/api/v1/chat/conversations/${conversationId}`,
      { method: "DELETE" }
    );
  },

  deleteAllConversations(): Promise<{ detail: string }> {
    return apiRequest<{ detail: string }>("/api/v1/chat/conversations", {
      method: "DELETE",
    });
  },

  listConversationDocuments(
    conversationId: string
  ): Promise<KnowledgeDocument[]> {
    return apiRequest<KnowledgeDocument[]>(
      `/api/v1/chat/conversations/${conversationId}/documents`
    );
  },

  uploadConversationDocument(
    conversationId: string,
    file: File
  ): Promise<DocumentUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return apiRequest<DocumentUploadResponse>(
      `/api/v1/chat/conversations/${conversationId}/documents`,
      {
        method: "POST",
        body: formData,
      }
    );
  },

  listConversationMessages(conversationId: string): Promise<ChatMessage[]> {
    return apiRequest<ChatMessage[]>(
      `/api/v1/chat/conversations/${conversationId}/messages`
    );
  },

  sendChatMessage(
    conversationId: string,
    message: string,
    modelPreference: ModelPreference = "auto",
    turnId?: string
  ): Promise<ChatMessage> {
    return apiRequest<ChatMessage>(
      `/api/v1/chat/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({ message, model_preference: modelPreference, turn_id: turnId }),
      }
    );
  },

  analyzeChatImage(
    conversationId: string,
    file: File,
    question = "",
    modelPreference: ModelPreference = "auto"
  ): Promise<ChatMessage> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("question", question);
    formData.append("model_preference", modelPreference);
    return apiRequest<ChatMessage>(
      `/api/v1/chat/conversations/${conversationId}/analyze-image`,
      {
        method: "POST",
        body: formData,
      }
    );
  },

  async streamChatMessage(
    conversationId: string,
    message: string,
    onProgress: (stage: string, text: string) => void,
    modelPreference: ModelPreference = "auto",
    turnId?: string
  ): Promise<ChatMessage> {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (inMemoryAccessToken) {
      headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
    }
    const response = await fetch(
      `${API_BASE_URL}/api/v1/chat/conversations/${conversationId}/stream`,
      {
        method: "POST",
        headers,
        credentials: "include",
        body: JSON.stringify({ message, model_preference: modelPreference, turn_id: turnId }),
      }
    );
    if (!response.ok || !response.body) {
      return apiClient.sendChatMessage(conversationId, message, modelPreference, turnId);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalMessage: ChatMessage | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const lines = block.split("\n");
        let eventName = "";
        let dataLine = "";
        for (const line of lines) {
          if (line.startsWith("event:")) eventName = line.slice(6).trim();
          if (line.startsWith("data:")) dataLine = line.slice(5).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine) as Record<string, unknown>;
        if (eventName === "progress") {
          onProgress(String(parsed.stage ?? ""), String(parsed.message ?? ""));
        } else if (eventName === "complete") {
          finalMessage = parsed as unknown as ChatMessage;
        } else if (eventName === "error") {
          throw new ApiError(500, String(parsed.detail ?? "Streaming failed"));
        }
      }
    }

    if (!finalMessage) {
      throw new ApiError(500, "Stream ended without a final response");
    }
    return finalMessage;
  },

  submitMessageFeedback(
    messageId: string,
    rating: "up" | "down",
    comment?: string
  ): Promise<ChatMessage> {
    return apiRequest<ChatMessage>(`/api/v1/chat/messages/${messageId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ rating, comment }),
    });
  },

  getTicketsSummary(): Promise<TicketSummary> {
    return apiRequest<TicketSummary>("/api/v1/tickets/summary");
  },

  listTickets(params?: {
    q?: string;
    status?: string;
    priority?: string;
    assigned_to_me?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedTicketsResponse> {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.status) qs.set("status", params.status);
    if (params?.priority) qs.set("priority", params.priority);
    if (params?.assigned_to_me) qs.set("assigned_to_me", "true");
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const q = qs.toString();
    return apiRequest<PaginatedTicketsResponse>(
      `/api/v1/tickets${q ? `?${q}` : ""}`
    );
  },

  createTicket(payload: {
    title: string;
    description: string;
    category: string;
    priority: TicketPriority;
  }): Promise<Ticket> {
    return apiRequest<Ticket>("/api/v1/tickets", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  confirmTicketDraft(payload: {
    idempotency_key: string;
    decision: "confirmed" | "rejected";
    title: string;
    description: string;
    category: string;
    priority: TicketPriority;
    conversation_id?: string;
    message_id?: string;
    source_used?: string;
  }): Promise<DraftConfirmResponse> {
    return apiRequest<DraftConfirmResponse>("/api/v1/tickets/confirm-draft", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getTicketDetail(ticketId: string): Promise<TicketDetail> {
    return apiRequest<TicketDetail>(`/api/v1/tickets/${ticketId}`);
  },

  updateTicket(
    ticketId: string,
    payload: {
      status?: TicketStatus;
      priority?: TicketPriority;
      assignee_id?: string;
    }
  ): Promise<Ticket> {
    return apiRequest<Ticket>(`/api/v1/tickets/${ticketId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  claimTicket(ticketId: string): Promise<Ticket> {
    return apiRequest<Ticket>(`/api/v1/tickets/${ticketId}/claim`, {
      method: "POST",
    });
  },

  resolveTicket(ticketId: string, resolutionNotes: string): Promise<Ticket> {
    return apiRequest<Ticket>(`/api/v1/tickets/${ticketId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution_notes: resolutionNotes }),
    });
  },

  reopenTicket(ticketId: string): Promise<Ticket> {
    return apiRequest<Ticket>(`/api/v1/tickets/${ticketId}/reopen`, {
      method: "POST",
    });
  },

  addTicketComment(
    ticketId: string,
    body: string,
    visibility: "public" | "internal" = "public"
  ): Promise<TicketComment> {
    return apiRequest<TicketComment>(`/api/v1/tickets/${ticketId}/comments`, {
      method: "POST",
      body: JSON.stringify({ body, visibility }),
    });
  },

  listSlaPolicies(): Promise<SLAPolicy[]> {
    return apiRequest<SLAPolicy[]>("/api/v1/tickets/sla-policies");
  },

  updateSlaPolicy(
    priority: TicketPriority,
    payload: {
      first_response_minutes: number;
      resolution_minutes: number;
      business_hours_only: boolean;
      business_start_hour: number;
      business_end_hour: number;
      timezone_name: string;
      enabled: boolean;
    }
  ): Promise<SLAPolicy> {
    return apiRequest<SLAPolicy>(`/api/v1/tickets/sla-policies/${priority}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  getObservabilityMetrics(): Promise<ObservabilityMetrics> {
    return apiRequest<ObservabilityMetrics>("/api/v1/observability/metrics");
  },

  getSystemStatus(): Promise<SystemStatus> {
    return apiRequest<SystemStatus>("/api/v1/observability/system-status");
  },

  decideApproval(
    approvalId: string,
    decision: "approve" | "reject"
  ): Promise<ActionApproval> {
    return apiRequest<ActionApproval>(`/api/v1/approvals/${approvalId}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
  },

  listAuditLogs(params?: {
    action?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedAuditLogsResponse> {
    const qs = new URLSearchParams();
    if (params?.action) qs.set("action", params.action);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const q = qs.toString();
    return apiRequest<PaginatedAuditLogsResponse>(
      `/api/v1/observability/audit-logs${q ? `?${q}` : ""}`
    );
  },

  markDocumentReviewed(documentId: string): Promise<KnowledgeDocument> {
    return apiRequest<KnowledgeDocument>(
      `/api/v1/knowledge/documents/${documentId}/mark-reviewed`,
      { method: "POST" }
    );
  },

  listItsmIntegrations(): Promise<ITSMIntegration[]> {
    return apiRequest<ITSMIntegration[]>("/api/v1/observability/itsm");
  },

  updateItsmIntegration(
    provider: "servicenow" | "jira" | "microsoft_365",
    payload: { enabled: boolean; webhook_url: string; project_or_queue: string }
  ): Promise<ITSMIntegration> {
    return apiRequest<ITSMIntegration>(`/api/v1/observability/itsm/${provider}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  testItsmIntegration(
    provider: "servicenow" | "jira" | "microsoft_365"
  ): Promise<ITSMIntegration> {
    return apiRequest<ITSMIntegration>(
      `/api/v1/observability/itsm/${provider}/test`,
      { method: "POST" }
    );
  },

  getProactiveInsights(): Promise<ProactiveInsights> {
    return apiRequest<ProactiveInsights>(
      "/api/v1/observability/proactive-insights"
    );
  },

  runRagBenchmark(): Promise<BenchmarkResult> {
    return apiRequest<BenchmarkResult>("/api/v1/observability/benchmark", {
      method: "POST",
    });
  },
};
