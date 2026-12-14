"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  ImagePlus,
  Loader2,
  MessageSquarePlus,
  Paperclip,
  Search,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import { EmployeeShell } from "@/components/portals/EmployeeShell";
import { ApprovalGateCard } from "@/components/ApprovalGateCard";
import { FormattedMessage } from "@/components/FormattedMessage";
import { TicketDraftCard } from "@/components/TicketDraftCard";
import { IngestDocumentModal } from "@/components/IngestDocumentModal";
import {
  AgentTracePanel,
  type LiveTraceEvent,
} from "@/components/AgentTracePanel";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { PageHeader } from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type {
  ChatMessage,
  ChatStatus,
  Conversation,
  KnowledgeDocument,
  ModelPreference,
} from "@/types/portal";

const SUGGESTED_STARTERS = [
  "My VPN remains stuck on Connecting for vpn.northstar.example on laptop-042.",
  "How do I fix AcmeVPN error ERR_VPN_401?",
  "My laptop camera is not detected in Teams on laptop-042.",
  "Can I share my MFA one-time code with IT support?",
  "What is the latest Microsoft Teams public service outage status?",
];

const SOURCE_LABELS: Record<string, string> = {
  private_kb: "Company IT Guides",
  public_web: "External Web Search",
  direct_response: "Direct Response",
  insufficient_evidence: "Needs IT Ticket",
  degraded: "Service Unavailable",
};

const VERIFICATION_LABELS: Record<string, string> = {
  verified: "Verified Answer",
  partially_supported: "Partially Supported",
  insufficient: "Insufficient Evidence",
  unverified: "Needs Review",
  not_applicable: "General Reply",
};

function redactSensitivePreview(text: string): string {
  let out = text.replace(
    /\b(password|passwd|pwd|passcode|pin|otp|mfa\s*code|secret|token|api[\s_-]*key)\b(\s+(?:is|was|:|=)\s+|\s*[:=]\s*)(\S+)/gi,
    "$1$2[REDACTED]"
  );
  out = out.replace(/\b(gsk_[A-Za-z0-9]{12,}|sk-[A-Za-z0-9_-]{16,})\b/g, "[REDACTED_KEY]");
  out = out.replace(/\bBearer\s+[A-Za-z0-9._-]{16,}\b/gi, "Bearer [REDACTED]");
  out = out.replace(/\b(?:\d{4}[ -]?){3}\d{1,4}\b/g, "[REDACTED_CARD]");
  out = out.replace(/\b\d{3}-\d{2}-\d{4}\b/g, "[REDACTED_SSN]");
  return out;
}

export default function EmployeeSupportPage() {
  const { user } = useAuth();
  const { notify } = useToast();

  const [statusInfo, setStatusInfo] = useState<ChatStatus | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [failedTurn, setFailedTurn] = useState<{
    text: string;
    id: string;
    conversationId: string | null;
  } | null>(null);
  const [progressText, setProgressText] = useState<string | null>(null);
  const [liveTraceEvents, setLiveTraceEvents] = useState<LiveTraceEvent[]>([]);
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [traceOpen, setTraceOpen] = useState(false);
  const [ingestOpen, setIngestOpen] = useState(false);
  const [selectedTraceMsgId, setSelectedTraceMsgId] = useState<string | null>(
    null
  );

  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null);
  const [deleteAllOpen, setDeleteAllOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedCitKey, setExpandedCitKey] = useState<string | null>(null);
  const [chatFilter, setChatFilter] = useState("");
  const [attachedDocs, setAttachedDocs] = useState<KnowledgeDocument[]>([]);
  const [attaching, setAttaching] = useState(false);
  const [analyzingImage, setAnalyzingImage] = useState(false);
  const [modelPreference, setModelPreference] = useState<ModelPreference>("auto");
  const attachInputRef = useRef<HTMLInputElement | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  async function initWorkspace(preferredConvId?: string | null) {
    setLoading(true);
    setError(null);
    try {
      const [cfg, convs] = await Promise.all([
        apiClient.getChatStatus(),
        apiClient.listConversations(),
      ]);
      setStatusInfo(cfg);
      setConversations(convs);
      const targetId =
        preferredConvId && convs.some((c) => c.id === preferredConvId)
          ? preferredConvId
          : convs[0]?.id ?? null;
      if (targetId) {
        setActiveConvId(targetId);
        const [msgs, atts] = await Promise.all([
          apiClient.listConversationMessages(targetId),
          apiClient.listConversationDocuments(targetId),
        ]);
        setMessages(msgs);
        setAttachedDocs(atts);
      } else {
        setActiveConvId(null);
        setMessages([]);
        setAttachedDocs([]);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Unable to load AI support workspace."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const convParam =
      typeof window !== "undefined"
        ? new URLSearchParams(window.location.search).get("conv")
        : null;
    initWorkspace(convParam);
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, progressText]);

  async function selectConversation(convId: string) {
    if (sending) return;
    setActiveConvId(convId);
    setLiveTraceEvents([]);
    setSelectedTraceMsgId(null);
    setError(null);
    setFailedTurn(null);
    try {
      const [msgs, atts] = await Promise.all([
        apiClient.listConversationMessages(convId),
        apiClient.listConversationDocuments(convId),
      ]);
      setMessages(msgs);
      setAttachedDocs(atts);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Failed to load messages.",
        "error"
      );
    }
  }

  async function handleNewConversation() {
    if (sending) return;
    try {
      const created = await apiClient.createConversation("New IT Support Chat");
      setConversations((prev) => [created, ...prev]);
      setActiveConvId(created.id);
      setMessages([]);
      setAttachedDocs([]);
      setLiveTraceEvents([]);
      setSelectedTraceMsgId(null);
      setError(null);
      setFailedTurn(null);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to create conversation.",
        "error"
      );
    }
  }

  async function confirmDeleteConversation() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await apiClient.deleteConversation(deleteTarget.id);
      const remaining = conversations.filter((c) => c.id !== deleteTarget.id);
      setConversations(remaining);
      if (activeConvId === deleteTarget.id) {
        const nextId = remaining[0]?.id ?? null;
        setActiveConvId(nextId);
        if (nextId) {
          const msgs = await apiClient.listConversationMessages(nextId);
          setMessages(msgs);
        } else {
          setMessages([]);
        }
      }
      notify("Conversation deleted.", "success");
      setDeleteTarget(null);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to delete conversation.",
        "error"
      );
    } finally {
      setDeleting(false);
    }
  }

  async function confirmDeleteAllConversations() {
    setDeleting(true);
    try {
      await apiClient.deleteAllConversations();
      setConversations([]);
      setActiveConvId(null);
      setMessages([]);
      setAttachedDocs([]);
      setLiveTraceEvents([]);
      setSelectedTraceMsgId(null);
      notify("All chats deleted.", "success");
      setDeleteAllOpen(false);
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to delete all chats.",
        "error"
      );
    } finally {
      setDeleting(false);
    }
  }

  async function handleSend(textOverride?: string, retryId?: string) {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;

    setSending(true);
    setProgressText("Routing query...");
    setLiveTraceEvents([
      {
        stage: "route_intent",
        message: "Routing query and validating organization context...",
        timestamp: new Date().toISOString(),
      },
    ]);
    setError(null);
    setFailedTurn(null);

    const turnId = retryId ?? (failedTurn?.text === text && failedTurn.conversationId === activeConvId
      ? failedTurn.id
      : crypto.randomUUID());
    const tempId = `temp-${turnId}`;
    let convId = activeConvId;
    try {
      if (!convId) {
        const created = await apiClient.createConversation("New IT Support Chat");
        convId = created.id;
        setConversations((prev) => [created, ...prev]);
        setActiveConvId(convId);
      }

      const safePreview = redactSensitivePreview(text);
      const optimisticUserMsg: ChatMessage = {
        id: tempId,
        conversation_id: convId,
        role: "user",
        content: safePreview,
        source_used: null,
        citations: [],
        verification_status: null,
        verification_reasons: [],
        issue_category: null,
        suggested_priority: null,
        needs_clarification: false,
        suggested_next_step: null,
        ticket_draft: null,
        workflow_trace: null,
        model_name: null,
        prompt_tokens: null,
        completion_tokens: null,
        latency_ms: null,
        feedback_rating: null,
        feedback_comment: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);
      if (!textOverride || retryId) setInput("");

      const assistantMsg = await apiClient.streamChatMessage(
        convId,
        text,
        (stage, msg) => {
          setProgressText(msg);
          setLiveTraceEvents((prev) => [
            ...prev,
            { stage, message: msg, timestamp: new Date().toISOString() },
          ]);
        },
        modelPreference,
        turnId
      );

      setMessages((prev) => prev.some((message) => message.id === assistantMsg.id)
        ? prev.filter((message) => message.id !== tempId)
        : [...prev, assistantMsg]);
      setSelectedTraceMsgId(assistantMsg.id);
      const [savedMessages, updatedConvs] = await Promise.allSettled([
        apiClient.listConversationMessages(convId),
        apiClient.listConversations(),
      ]);
      if (savedMessages.status === "fulfilled") setMessages(savedMessages.value);
      if (updatedConvs.status === "fulfilled") setConversations(updatedConvs.value);
    } catch (err) {
      // Reconcile unsaved optimistic user message so user can retry safely without duplicate/phantom turns.
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      if (!textOverride || retryId) setInput(text);
      setFailedTurn({ text, id: turnId, conversationId: convId });
      const msg =
        err instanceof ApiError ? err.detail : "Failed to get AI response. Please retry.";
      setError(msg);
      notify(msg, "error");
      if (convId) {
        const [saved] = await Promise.allSettled([apiClient.listConversationMessages(convId)]);
        if (saved.status === "fulfilled") setMessages(saved.value);
      }
    } finally {
      setSending(false);
      setProgressText(null);
    }
  }

  async function handleAnalyzeScreenshot(file: File | undefined) {
    if (!file || sending || analyzingImage) return;
    setAnalyzingImage(true);
    setSending(true);
    setError(null);
    setProgressText(`Analyzing screenshot "${file.name}" with multimodal vision...`);
    try {
      let convId = activeConvId;
      if (!convId) {
        const created = await apiClient.createConversation(
          (input.trim() || `Screenshot: ${file.name}`).slice(0, 60)
        );
        convId = created.id;
        setConversations((prev) => [created, ...prev]);
        setActiveConvId(convId);
      }
      const promptText = input.trim();
      const optimisticUserMsg: ChatMessage = {
        id: `temp-img-${Date.now()}`,
        conversation_id: convId,
        role: "user",
        content: promptText
          ? `${promptText}\n[Attached screenshot: ${file.name}]`
          : `Please diagnose this IT error screenshot (${file.name}).`,
        source_used: null,
        citations: [],
        verification_status: null,
        verification_reasons: [],
        issue_category: null,
        suggested_priority: null,
        needs_clarification: false,
        suggested_next_step: null,
        ticket_draft: null,
        workflow_trace: null,
        model_name: null,
        prompt_tokens: null,
        completion_tokens: null,
        latency_ms: null,
        feedback_rating: null,
        feedback_comment: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimisticUserMsg]);
      setInput("");

      const assistantMsg = await apiClient.analyzeChatImage(
        convId,
        file,
        promptText,
        modelPreference
      );
      setMessages((prev) => [...prev, assistantMsg]);
      setSelectedTraceMsgId(assistantMsg.id);
      const updatedConvs = await apiClient.listConversations();
      setConversations(updatedConvs);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : "Unable to analyze error screenshot.";
      setError(msg);
      notify(msg, "error");
    } finally {
      setAnalyzingImage(false);
      setSending(false);
      setProgressText(null);
      if (imageInputRef.current) imageInputRef.current.value = "";
    }
  }

  async function handleFeedback(messageId: string, rating: "up" | "down") {
    try {
      const updated = await apiClient.submitMessageFeedback(messageId, rating);
      setMessages((prev) =>
        prev.map((m) => (m.id === updated.id ? updated : m))
      );
      notify("Feedback recorded.", "success");
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Failed to save feedback.",
        "error"
      );
    }
  }

  async function handleCopyAnswer(messageId: string, content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedId(messageId);
      setTimeout(
        () => setCopiedId((prev) => (prev === messageId ? null : prev)),
        2000
      );
    } catch {
      notify("Unable to copy to clipboard.", "error");
    }
  }

  async function handleAttachFile(file: File | undefined) {
    if (!file) return;
    setAttaching(true);
    try {
      let convId = activeConvId;
      if (!convId) {
        const created = await apiClient.createConversation(
          `Attachment: ${file.name}`.slice(0, 60)
        );
        convId = created.id;
        setConversations((prev) => [created, ...prev]);
        setActiveConvId(convId);
      }
      const res = await apiClient.uploadConversationDocument(convId, file);
      setAttachedDocs((prev) =>
        prev.some((d) => d.id === res.document.id) ? prev : [res.document, ...prev]
      );
      notify(`Attached "${res.document.original_filename}" to this chat.`, "success");
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to attach file.",
        "error"
      );
    } finally {
      setAttaching(false);
      if (attachInputRef.current) attachInputRef.current.value = "";
    }
  }

  async function handleExportActiveChat() {
    if (!activeConvId) return;
    try {
      const md = await apiClient.exportConversationMarkdown(activeConvId);
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `chat-${activeConvId.slice(0, 8)}.md`;
      a.click();
      URL.revokeObjectURL(url);
      notify("Chat exported as Markdown.", "success");
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Unable to export chat.",
        "error"
      );
    }
  }

  const filteredConversations = chatFilter.trim()
    ? conversations.filter((c) =>
        c.title.toLowerCase().includes(chatFilter.trim().toLowerCase())
      )
    : conversations;

  const assistantMessages = messages.filter((m) => m.role === "assistant");
  const activeTraceMessage =
    (selectedTraceMsgId
      ? assistantMessages.find((m) => m.id === selectedTraceMsgId)
      : null) ??
    assistantMessages[assistantMessages.length - 1] ??
    null;

  return (
    <EmployeeShell section="AI Support">
      <PageHeader
        title="AI Support"
        description="Ask IT questions in plain English. Answers come from your company's IT guides first, and you can create a ticket anytime."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={conversations.length === 0}
              onClick={() => setDeleteAllOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-white px-3 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" />
              Delete All Chats
            </button>
            <button
              type="button"
              onClick={handleNewConversation}
              className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
            >
              <MessageSquarePlus className="h-4 w-4" />
              New Chat
            </button>
          </div>
        }
      />

      {statusInfo && !statusInfo.llm_configured ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">
              Live LLM synthesis is currently disabled (GROQ_API_KEY not configured)
            </p>
            <p className="mt-0.5 text-xs text-amber-800">
              Requests will run in safe degraded mode without fabricating AI
              answers. Public web search{" "}
              {statusInfo.public_web_configured ? "is configured" : "is disabled"}.
            </p>
          </div>
        </div>
      ) : null}

      {loading ? (
        <LoadingState label="Loading support workspace..." />
      ) : error && messages.length === 0 ? (
        <ErrorState message={error} onRetry={() => initWorkspace()} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Conversation history + Ingest button */}
          <div className="lg:col-span-3 flex flex-col rounded-lg border border-slate-200 bg-white p-3 space-y-3 max-h-[680px]">
            <button
              type="button"
              onClick={() => setIngestOpen(true)}
              className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 transition"
            >
              <FileUp className="h-3.5 w-3.5" />
              <span>Ingest Company Document</span>
            </button>

            <div className="flex-1 overflow-y-auto space-y-1.5">
              <p className="px-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
                Chat History
              </p>
              {conversations.length > 0 ? (
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                  <input
                    type="search"
                    aria-label="Filter chat history"
                    value={chatFilter}
                    onChange={(e) => setChatFilter(e.target.value)}
                    placeholder="Filter chats..."
                    className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-8 pr-2.5 text-xs text-slate-900 placeholder:text-slate-500 focus:border-blue-600 focus:outline-none"
                  />
                </div>
              ) : null}
              {filteredConversations.length === 0 ? (
                <p className="px-2 py-4 text-xs text-slate-600">
                  {chatFilter.trim()
                    ? "No matching chats."
                    : "No conversations yet. Ask a question to start."}
                </p>
              ) : (
                filteredConversations.map((c) => (
                  <div
                    key={c.id}
                    className={`group flex items-center justify-between gap-1 rounded-md px-2 py-1.5 text-xs transition ${
                      activeConvId === c.id
                        ? "bg-blue-50 font-semibold text-blue-700"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => selectConversation(c.id)}
                      className="min-w-0 flex-1 truncate text-left py-0.5"
                    >
                      {c.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(c)}
                      aria-label={`Delete ${c.title}`}
                      className="shrink-0 rounded p-1 text-slate-500 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Main chat workspace */}
          <div
            className={`${
              traceOpen ? "lg:col-span-6" : "lg:col-span-9"
            } flex flex-col rounded-lg border border-slate-200 bg-white min-h-[560px] max-h-[680px]`}
          >
            {/* Chat Toolbar (Model + Agent Trace toggle) */}
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
              <div className="flex items-center gap-2 text-xs text-slate-600">
                <span className="font-medium text-slate-800">
                  IT Support Assistant
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Model provider"
                  value={modelPreference}
                  onChange={(e) =>
                    setModelPreference(e.target.value as ModelPreference)
                  }
                  className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 focus:border-blue-600 focus:outline-none"
                >
                  <option value="auto">Auto (Groq → Gemini → Ollama)</option>
                  <option value="groq">Groq Cloud</option>
                  <option value="gemini">Gemini 3.5 Flash Lite</option>
                  <option value="ollama">Local Ollama (Private)</option>
                </select>
                {activeConvId && messages.length > 0 ? (
                  <button
                    type="button"
                    onClick={handleExportActiveChat}
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 transition"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Export (.md)</span>
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setTraceOpen((prev) => !prev)}
                  aria-expanded={traceOpen}
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                  traceOpen
                    ? "border-blue-300 bg-blue-50 text-blue-700"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Activity className="h-3.5 w-3.5" />
                <span>Agent Trace</span>
              </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
              {messages.length === 0 ? (
                <div className="space-y-4 py-6">
                  <div className="rounded-lg border border-blue-100 bg-blue-50/50 p-4 space-y-1.5">
                    <h2 className="text-sm font-semibold text-slate-900">
                      How can IT Support help you today?
                    </h2>
                    <p className="text-xs text-slate-600">
                      Welcome{user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""}! Ask any IT question, attach an error log with the paperclip icon, or pick a common request below. Never share passwords, PINs, or MFA codes.
                    </p>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {SUGGESTED_STARTERS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        onClick={() => handleSend(prompt)}
                        className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs text-slate-700 hover:border-blue-300 hover:bg-blue-50 transition"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${
                      msg.role === "user" ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`max-w-[88%] rounded-lg px-4 py-3 text-sm ${
                        msg.role === "user"
                          ? "bg-blue-600 text-white"
                          : "border border-slate-200 bg-slate-50 text-slate-900"
                      }`}
                    >
                      {msg.role === "assistant" && msg.source_used ? (
                        <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px]">
                          <span
                            className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-medium ${
                              msg.source_used === "insufficient_evidence" ||
                              msg.source_used === "degraded"
                                ? "border-amber-200 bg-amber-50 text-amber-800"
                                : "border-blue-200 bg-blue-50 text-blue-700"
                            }`}
                          >
                            <Sparkles className="h-3 w-3" />
                            {SOURCE_LABELS[msg.source_used] ?? msg.source_used}
                          </span>
                          {msg.verification_status ? (
                            <span
                              className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-medium ${
                                msg.verification_status === "verified"
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                                  : "border-slate-200 bg-white text-slate-700"
                              }`}
                            >
                              {msg.verification_status === "verified" ? (
                                <CheckCircle2 className="h-3 w-3" />
                              ) : null}
                              {VERIFICATION_LABELS[msg.verification_status] ??
                                msg.verification_status}
                            </span>
                          ) : null}
                          {msg.issue_category ? (
                            <span className="rounded border border-slate-200 bg-white px-2 py-0.5 text-slate-700">
                              Category: {msg.issue_category}
                            </span>
                          ) : null}
                          {msg.latency_ms ? (
                            <span className="font-mono text-slate-600">
                              {(msg.latency_ms / 1000).toFixed(1)}s
                            </span>
                          ) : null}
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedTraceMsgId(msg.id);
                              setTraceOpen(true);
                            }}
                            className="ml-auto inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:underline"
                          >
                            <Activity className="h-3 w-3" />
                            <span>View Trace</span>
                          </button>
                        </div>
                      ) : null}

                      {msg.role === "assistant" ? (
                        <FormattedMessage content={msg.content} />
                      ) : (
                        <p className="whitespace-pre-line">{msg.content}</p>
                      )}

                      {msg.citations && msg.citations.length > 0 ? (
                        <div className="mt-3 border-t border-slate-200 pt-2.5 space-y-2">
                          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                            {msg.source_used === "public_web" ? "Web Sources" : "Verified Sources (click to inspect)"}
                          </p>
                          <div className="flex flex-wrap gap-1.5">
                            {msg.citations.map((cit, idx) => {
                              const citKey = `${msg.id}-cit-${idx}`;
                              const isExpanded = expandedCitKey === citKey;
                              return cit.source_type === "public_web" &&
                                cit.url ? (
                                <a
                                  key={citKey}
                                  href={cit.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-xs text-blue-700 hover:underline"
                                >
                                  <ExternalLink className="h-3 w-3" />
                                  <span>{cit.title}</span>
                                </a>
                              ) : (
                                <button
                                  key={citKey}
                                  type="button"
                                  onClick={() =>
                                    setExpandedCitKey(isExpanded ? null : citKey)
                                  }
                                  className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-xs transition ${
                                    isExpanded
                                      ? "border-blue-400 bg-blue-50 text-blue-800"
                                      : "border-slate-200 bg-white text-slate-700 hover:border-blue-300"
                                  }`}
                                >
                                  <FileText className="h-3 w-3 text-blue-600" />
                                  <span>
                                    {cit.title} (v{cit.version ?? 1}, p.
                                    {cit.page_number ?? 1})
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                          {msg.citations.map((cit, idx) => {
                            const citKey = `${msg.id}-cit-${idx}`;
                            if (
                              expandedCitKey !== citKey ||
                              cit.source_type === "public_web"
                            ) {
                              return null;
                            }
                            return (
                              <div
                                key={`${citKey}-detail`}
                                className="rounded-md border border-blue-200 bg-white p-2.5 text-xs text-slate-700 space-y-1"
                              >
                                <p className="font-semibold text-slate-900">
                                  {cit.title}
                                </p>
                                <p className="text-slate-600">
                                  Section: {cit.section_title || "General"} ·
                                  Version {cit.version ?? 1} · Page{" "}
                                  {cit.page_number ?? 1}
                                </p>
                                <Link
                                  href="/employee/knowledge"
                                  className="inline-block font-medium text-blue-600 hover:underline"
                                >
                                  Open in Knowledge Base →
                                </Link>
                              </div>
                            );
                          })}
                        </div>
                      ) : null}

                      {msg.role === "assistant" && msg.approval_request ? (
                        <ApprovalGateCard
                          approval={msg.approval_request}
                          onUpdated={(updated) => {
                            setMessages((prev) =>
                              prev.map((m) =>
                                m.id === msg.id
                                  ? { ...m, approval_request: updated }
                                  : m
                              )
                            );
                          }}
                        />
                      ) : null}

                      {msg.ticket_draft ? (
                        <TicketDraftCard
                          messageId={msg.id}
                          conversationId={msg.conversation_id}
                          sourceUsed={msg.source_used}
                          draft={msg.ticket_draft}
                        />
                      ) : null}

                      {msg.role === "assistant" && !msg.id.startsWith("temp-") ? (
                        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                          <div className="flex items-center gap-2">
                            <span>Helpful?</span>
                            <button
                              type="button"
                              aria-label="Helpful"
                              onClick={() => handleFeedback(msg.id, "up")}
                              className={`rounded p-1 hover:bg-slate-200 ${
                                msg.feedback_rating === "up"
                                  ? "text-emerald-700 bg-emerald-50"
                                  : ""
                              }`}
                            >
                              <ThumbsUp className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label="Not helpful"
                              onClick={() => handleFeedback(msg.id, "down")}
                              className={`rounded p-1 hover:bg-slate-200 ${
                                msg.feedback_rating === "down"
                                  ? "text-rose-700 bg-rose-50"
                                  : ""
                              }`}
                            >
                              <ThumbsDown className="h-3.5 w-3.5" />
                            </button>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleCopyAnswer(msg.id, msg.content)}
                            className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-200"
                          >
                            {copiedId === msg.id ? (
                              <>
                                <Check className="h-3.5 w-3.5 text-emerald-700" />
                                <span>Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="h-3.5 w-3.5" />
                                <span>Copy</span>
                              </>
                            )}
                          </button>
                        </div>
                      ) : null}
                    </div>
                  </div>
                ))
              )}

              {progressText ? (
                <div className="rounded-lg border border-blue-100 bg-blue-50/70 px-3.5 py-2.5 text-xs text-blue-900 flex items-center gap-2.5">
                  <Loader2 className="h-4 w-4 animate-spin text-blue-600 shrink-0" />
                  <div>
                    <p className="font-medium">AI Copilot is working...</p>
                    <p className="text-blue-700">{progressText}</p>
                  </div>
                </div>
              ) : null}
              {error ? (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-900 flex items-center justify-between gap-3"
                >
                  <div>
                    <p className="font-semibold">Request failed</p>
                    <p className="text-red-700">{error}</p>
                  </div>
                  {failedTurn ? (
                    <button
                      type="button"
                      onClick={() => handleSend(failedTurn.text, failedTurn.id)}
                      disabled={sending}
                      className="shrink-0 rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-800 hover:bg-red-100 disabled:opacity-50"
                    >
                      Retry
                    </button>
                  ) : null}
                </div>
              ) : null}
              <div ref={messagesEndRef} />
            </div>

            {attachedDocs.length > 0 ? (
              <div className="border-t border-slate-200 bg-slate-50 px-3 py-2 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-medium text-slate-600">
                  Private chat files:
                </span>
                {attachedDocs.map((doc) => (
                  <span
                    key={doc.id}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700"
                  >
                    <FileText className="h-3 w-3 text-blue-600" />
                    <span className="max-w-[160px] truncate">
                      {doc.original_filename}
                    </span>
                  </span>
                ))}
              </div>
            ) : null}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="border-t border-slate-200 p-3 flex items-center gap-2"
            >
              <input
                ref={attachInputRef}
                type="file"
                accept=".pdf,.txt,.md,.docx"
                aria-label="Attach private file to chat"
                className="sr-only"
                onChange={(e) => handleAttachFile(e.target.files?.[0])}
              />
              <button
                type="button"
                disabled={sending || attaching}
                onClick={() => attachInputRef.current?.click()}
                aria-label="Attach private file"
                title="Attach private file (.pdf, .txt, .md, .docx) to this chat"
                className="rounded-md border border-slate-300 bg-white p-2 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {attaching ? (
                  <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                ) : (
                  <Paperclip className="h-4 w-4" />
                )}
              </button>
              <input
                ref={imageInputRef}
                type="file"
                accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
                aria-label="Upload error screenshot"
                className="sr-only"
                onChange={(e) => handleAnalyzeScreenshot(e.target.files?.[0])}
              />
              <button
                type="button"
                disabled={sending || analyzingImage}
                onClick={() => imageInputRef.current?.click()}
                aria-label="Analyze error screenshot"
                title="Upload error screenshot (.png, .jpg, .webp) for multimodal vision diagnosis"
                className="rounded-md border border-slate-300 bg-white p-2 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {analyzingImage ? (
                  <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                ) : (
                  <ImagePlus className="h-4 w-4" />
                )}
              </button>
              <input
                type="text"
                aria-label="Describe your IT issue"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={sending}
                placeholder="Describe your IT issue, error code, or policy question..."
                className="flex-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:border-blue-600 focus:outline-none disabled:bg-slate-50"
              />
              <button
                type="submit"
                disabled={sending || !input.trim()}
                className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                <span>Send</span>
              </button>
            </form>
          </div>

          {/* Collapsible Agent Trace Panel */}
          {traceOpen ? (
            <div className="lg:col-span-3">
              <AgentTracePanel
                open={traceOpen}
                onClose={() => setTraceOpen(false)}
                isStreaming={sending}
                liveEvents={liveTraceEvents}
                selectedMessage={activeTraceMessage}
              />
            </div>
          ) : null}
        </div>
      )}

      <IngestDocumentModal
        open={ingestOpen}
        isAdmin={user?.role === "admin"}
        onClose={() => setIngestOpen(false)}
        onSuccess={(res) => {
          notify(`Indexed "${res.document.title}"`, "success");
        }}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Conversation?"
        description={
          deleteTarget
            ? `This will permanently delete "${deleteTarget.title}" and all its messages. Any tickets already submitted will remain in My Tickets.`
            : ""
        }
        confirmLabel="Delete Chat"
        destructive
        isSubmitting={deleting}
        onConfirm={confirmDeleteConversation}
        onCancel={() => setDeleteTarget(null)}
      />

      <ConfirmDialog
        open={deleteAllOpen}
        title="Delete All Chats?"
        description="This will permanently delete all your saved AI support conversations. Any tickets already submitted will remain in My Tickets."
        confirmLabel="Delete All Chats"
        destructive
        isSubmitting={deleting}
        onConfirm={confirmDeleteAllConversations}
        onCancel={() => setDeleteAllOpen(false)}
      />
    </EmployeeShell>
  );
}
