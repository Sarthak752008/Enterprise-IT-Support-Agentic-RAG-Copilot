"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  ExternalLink,
  FileText,
  Loader2,
  X,
} from "lucide-react";
import type { ChatMessage } from "@/types/portal";

export interface LiveTraceEvent {
  stage: string;
  message: string;
  timestamp: string;
}

interface AgentTracePanelProps {
  open: boolean;
  onClose: () => void;
  isStreaming: boolean;
  liveEvents: LiveTraceEvent[];
  selectedMessage: ChatMessage | null;
}

type StageStatus = "pending" | "running" | "completed" | "skipped" | "failed";

interface PipelineStage {
  id: string;
  label: string;
  matches: string[];
}

const PIPELINE_STAGES: PipelineStage[] = [
  {
    id: "router",
    label: "Router",
    matches: ["validate_and_load_context", "route_intent", "classify_issue"],
  },
  {
    id: "retrieval",
    label: "KB Retrieval",
    matches: ["retrieve_private_kb"],
  },
  {
    id: "grading",
    label: "Evidence Grading",
    matches: ["grade_kb_evidence", "grade_web_evidence"],
  },
  {
    id: "rewrite_tavily",
    label: "Query Rewrite / Web Search",
    matches: ["rewrite_query", "decide_external_search", "search_public_web", "tavily_web_search"],
  },
  {
    id: "generation",
    label: "Answer Generation",
    matches: ["generate_answer", "verify_answer"],
  },
  {
    id: "final",
    label: "Final Response",
    matches: ["fallback_or_clarify", "complete"],
  },
];

export function AgentTracePanel({
  open,
  onClose,
  isStreaming,
  liveEvents,
  selectedMessage,
}: AgentTracePanelProps) {
  if (!open) return null;

  const backendTrace = selectedMessage?.workflow_trace ?? null;
  const activeStages = new Set<string>();
  const stageDetails = new Map<string, string>();

  if (isStreaming || liveEvents.length > 0) {
    liveEvents.forEach((ev) => {
      activeStages.add(ev.stage);
      stageDetails.set(ev.stage, ev.message);
    });
  } else if (backendTrace) {
    backendTrace.forEach((step) => {
      activeStages.add(step.node);
      stageDetails.set(step.node, `${step.summary} (${step.duration_ms} ms)`);
    });
  }

  function getStageStatus(stage: PipelineStage, idx: number): StageStatus {
    const matched = stage.matches.some((m) => activeStages.has(m));
    if (isStreaming) {
      const lastEvent = liveEvents[liveEvents.length - 1];
      if (lastEvent && stage.matches.includes(lastEvent.stage)) {
        return "running";
      }
      if (matched) return "completed";
      return "pending";
    }

    if (selectedMessage) {
      if (
        selectedMessage.source_used === "degraded" ||
        selectedMessage.source_used === "insufficient_evidence"
      ) {
        if (stage.id === "final") return "completed";
        if (stage.id === "generation" && !matched) return "skipped";
      }
      if (matched) return "completed";
      if (selectedMessage.source_used === "direct_response") {
        return idx === 0 || idx === 5 ? "completed" : "skipped";
      }
      if (selectedMessage.source_used === "private_kb") {
        if (stage.id === "rewrite_tavily") return "skipped";
        return "completed";
      }
      if (selectedMessage.source_used === "public_web") {
        return "completed";
      }
    }
    return "pending";
  }

  function renderStatusIcon(status: StageStatus) {
    if (status === "running") {
      return <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />;
    }
    if (status === "completed") {
      return <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />;
    }
    if (status === "failed") {
      return <AlertTriangle className="h-3.5 w-3.5 text-rose-600" />;
    }
    return <Circle className="h-3.5 w-3.5 text-slate-400" />;
  }

  const hasFailures =
    selectedMessage?.source_used === "degraded" ||
    selectedMessage?.verification_status === "unverified" ||
    (selectedMessage?.verification_reasons?.length ?? 0) > 0;

  return (
    <aside
      aria-label="Agent Trace"
      className="rounded-lg border border-slate-200 bg-white text-slate-900 flex flex-col max-h-[680px] overflow-y-auto"
    >
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Agent Trace</h2>
          <p className="text-[11px] text-slate-600">
            LangGraph execution &amp; grounding telemetry
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close Agent Trace"
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-4 space-y-4">
        <div className="space-y-2">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
            LangGraph Workflow
          </p>
          <div className="space-y-1.5">
            {PIPELINE_STAGES.map((stage, idx) => {
              const status = getStageStatus(stage, idx);
              const detailKey = stage.matches.find((m) => stageDetails.has(m));
              const detailText = detailKey ? stageDetails.get(detailKey) : null;
              return (
                <div
                  key={stage.id}
                  className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {renderStatusIcon(status)}
                      <span className="text-xs font-medium text-slate-900">
                        {stage.label}
                      </span>
                    </div>
                    <span className="font-mono text-[10px] uppercase text-slate-600">
                      {status}
                    </span>
                  </div>
                  {detailText ? (
                    <p className="mt-1 pl-5 text-[11px] text-slate-600">
                      {detailText}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        </div>

        {selectedMessage ? (
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Retrieval &amp; Grounding
            </p>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <span className="text-slate-600">Retrieval Source</span>
                <span className="font-mono text-slate-900">
                  {selectedMessage.source_used ?? "—"}
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-slate-600">Verification</span>
                <span className="font-mono text-slate-900">
                  {selectedMessage.verification_status ?? "—"}
                </span>
              </div>
              {selectedMessage.model_name ? (
                <div className="flex justify-between gap-2">
                  <span className="text-slate-600">Model</span>
                  <span className="font-mono text-slate-900 truncate max-w-[170px]">
                    {selectedMessage.model_name}
                  </span>
                </div>
              ) : null}
              {selectedMessage.latency_ms !== null ? (
                <div className="flex justify-between gap-2">
                  <span className="text-slate-600">Latency</span>
                  <span className="font-mono text-slate-900">
                    {selectedMessage.latency_ms} ms
                  </span>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        {selectedMessage && selectedMessage.citations.length > 0 ? (
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Citations ({selectedMessage.citations.length})
            </p>
            <div className="space-y-1.5">
              {selectedMessage.citations.map((cit, i) => (
                <div
                  key={i}
                  className="rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs"
                >
                  <div className="flex items-start gap-2">
                    {cit.source_type === "public_web" ? (
                      <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
                    ) : (
                      <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                    )}
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900 truncate">
                        {cit.title}
                      </p>
                      <p className="text-[11px] text-slate-600">
                        {cit.source_type === "public_web"
                          ? cit.url
                          : `${cit.section_title ?? "General"} · v${cit.version ?? 1} · p.${cit.page_number ?? 1}`}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {liveEvents.length > 0 || (backendTrace && backendTrace.length > 0) ? (
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              Execution Steps
            </p>
            <div className="space-y-1 rounded-md border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px]">
              {backendTrace && !isStreaming
                ? backendTrace.map((step, i) => (
                    <div key={i} className="text-slate-700">
                      <span className="font-semibold text-emerald-700">
                        {step.node}
                      </span>
                      : {step.summary}{" "}
                      <span className="text-slate-600">
                        ({step.duration_ms}ms)
                      </span>
                    </div>
                  ))
                : liveEvents.map((ev, i) => (
                    <div key={i} className="text-slate-700">
                      <span className="font-semibold text-blue-700">
                        {ev.stage}
                      </span>
                      : {ev.message}
                    </div>
                  ))}
            </div>
          </div>
        ) : null}

        {hasFailures ? (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 space-y-1">
            <p className="font-semibold">Verification &amp; Fallback Notes</p>
            {selectedMessage?.verification_reasons?.length ? (
              <ul className="list-disc pl-4 space-y-0.5">
                {selectedMessage.verification_reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            ) : (
              <p>
                {selectedMessage?.source_used === "degraded"
                  ? "LLM provider is unconfigured; safe degraded response returned."
                  : "Answer verification flagged unverified details."}
              </p>
            )}
          </div>
        ) : null}
      </div>
    </aside>
  );
}
