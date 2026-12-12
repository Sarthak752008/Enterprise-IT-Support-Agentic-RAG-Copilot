"use client";

import { useEffect, useState } from "react";
import { BookOpen, Download, Eye, FileText, Search } from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import { DocumentReaderModal } from "@/components/DocumentReaderModal";
import { useToast } from "@/components/ui/Toast";
import { PageHeader } from "@/components/ui/PageHeader";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import type {
  KnowledgeDocument,
  RetrievalDiagnosticsResponse,
  RetrievalResponse,
} from "@/types/portal";

function formatStatusLabel(status: KnowledgeDocument["status"]): string {
  if (status === "awaiting_indexing") return "Stored / Awaiting Indexing";
  return status.replace("_", " ");
}

export function KnowledgeSearchView({
  enableDiagnostics = false,
}: {
  enableDiagnostics?: boolean;
}) {
  const { notify } = useToast();
  const [query, setQuery] = useState("");
  const [fileType, setFileType] = useState("");
  const [docs, setDocs] = useState<KnowledgeDocument[]>([]);
  const [readerDocId, setReaderDocId] = useState<string | null>(null);
  const [retrieval, setRetrieval] = useState<RetrievalResponse | null>(null);
  const [diagnostics, setDiagnostics] =
    useState<RetrievalDiagnosticsResponse | null>(null);
  const [showDiagPanel, setShowDiagPanel] = useState(false);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function loadAuthorizedDocuments(selectedType = fileType) {
    setLoadingDocs(true);
    setError(null);
    apiClient
      .listDocuments({ file_type: selectedType || undefined, limit: 50 })
      .then((res) => setDocs(res.items))
      .catch((err) => {
        setError(
          err instanceof ApiError
            ? err.detail
            : "Unable to load authorized documents."
        );
      })
      .finally(() => setLoadingDocs(false));
  }

  useEffect(() => {
    loadAuthorizedDocuments();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      setRetrieval(null);
      setDiagnostics(null);
      return;
    }
    setSearching(true);
    setError(null);
    try {
      if (enableDiagnostics && showDiagPanel) {
        const diagRes = await apiClient.retrieveDiagnostics(trimmed, 5);
        setDiagnostics(diagRes);
        setRetrieval(diagRes);
      } else {
        const res = await apiClient.retrieveKnowledge(trimmed, 5, "hybrid");
        setRetrieval(res);
        setDiagnostics(null);
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Hybrid knowledge retrieval failed."
      );
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Base"
        description="Search company IT policies and guides using Hybrid Retrieval (BM25 + Dense + RRF)."
        actions={
          enableDiagnostics ? (
            <label className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={showDiagPanel}
                onChange={(e) => setShowDiagPanel(e.target.checked)}
                className="rounded border-slate-300"
              />
              Retrieval Diagnostics
            </label>
          ) : null
        }
      />

      <form
        onSubmit={handleSearch}
        className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-center"
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            aria-label="Search knowledge base"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              if (!e.target.value.trim()) {
                setRetrieval(null);
                setDiagnostics(null);
              }
            }}
            placeholder="Search VPN error codes, Wi-Fi setup, MFA rules..."
            className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by file type"
          value={fileType}
          onChange={(e) => {
            const next = e.target.value;
            setFileType(next);
            loadAuthorizedDocuments(next);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
        >
          <option value="">All formats</option>
          <option value="md">Markdown (.md)</option>
          <option value="pdf">PDF (.pdf)</option>
          <option value="docx">Word (.docx)</option>
          <option value="txt">Text (.txt)</option>
        </select>

        <button
          type="submit"
          disabled={searching}
          className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {searching ? "Retrieving..." : "Search"}
        </button>
      </form>

      {error ? (
        <ErrorState message={error} onRetry={() => loadAuthorizedDocuments()} />
      ) : null}

      {searching ? (
        <LoadingState label="Running hybrid BM25 + Dense retrieval..." />
      ) : retrieval !== null ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            {enableDiagnostics ? (
              <span>
                Retrieved {retrieval.chunks.length} source(s) · Route:{" "}
                <span className="font-mono">{retrieval.retrieval_route}</span> ·
                Reranker:{" "}
                <span className="font-mono">
                  {retrieval.reranker_used ? "CrossEncoder" : "RRF order"}
                </span>
              </span>
            ) : (
              <span>
                Retrieved {retrieval.chunks.length} source(s) from your company IT guides
              </span>
            )}
            {enableDiagnostics && retrieval.timings_ms.total_ms !== undefined ? (
              <span className="font-mono">
                {retrieval.timings_ms.total_ms} ms
              </span>
            ) : null}
          </div>

          {retrieval.chunks.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No matching snippets found"
              description={`No authorized knowledge chunks matched "${query.trim()}".`}
            />
          ) : (
            <div className="space-y-3">
              {retrieval.chunks.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded-lg border border-slate-200 bg-white p-4 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FileText className="h-4 w-4 text-blue-600" />
                      <span className="text-sm font-semibold text-slate-900">
                        {chunk.document_title}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-mono text-slate-600">
                        v{chunk.version} · {chunk.file_type.toUpperCase()}
                      </span>
                    </div>
                    {enableDiagnostics ? (
                      <span className="text-[11px] font-mono text-slate-600">
                        RRF #{chunk.rrf_rank}
                        {chunk.bm25_rank ? ` · BM25 #${chunk.bm25_rank}` : ""}
                        {chunk.dense_rank ? ` · Dense #${chunk.dense_rank}` : ""}
                      </span>
                    ) : (
                      <span className="rounded bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700">
                        Match #{chunk.rrf_rank}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500">
                    Section: {chunk.section_title} · Page {chunk.page_number}
                  </p>
                  <p className="text-sm text-slate-700 whitespace-pre-line">
                    {chunk.content}
                  </p>
                  <div className="pt-1">
                    <button
                      type="button"
                      onClick={() => setReaderDocId(chunk.document_id)}
                      className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Open Full Document
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {enableDiagnostics && diagnostics ? (
            <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  Retrieval Diagnostics (Support / Admin)
                </h2>
                <span className="text-xs font-mono text-slate-500">
                  BM25: {diagnostics.timings_ms.bm25_ms ?? 0}ms · Dense:{" "}
                  {diagnostics.timings_ms.dense_ms ?? 0}ms · RRF:{" "}
                  {diagnostics.timings_ms.rrf_ms ?? 0}ms
                </span>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                    BM25 Candidates ({diagnostics.bm25_candidates.length})
                  </h3>
                  <div className="space-y-1.5 text-xs">
                    {diagnostics.bm25_candidates.map((c) => (
                      <div
                        key={`bm25-${c.chunk_id}`}
                        className="rounded border border-slate-200 p-2"
                      >
                        <div className="flex justify-between font-medium text-slate-800">
                          <span>
                            #{c.rank} {c.document_title}
                          </span>
                          <span className="font-mono">{c.score}</span>
                        </div>
                        <p className="mt-0.5 text-slate-500 truncate">
                          {c.section_title} (p.{c.page_number})
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">
                    Dense Candidates ({diagnostics.dense_candidates.length})
                  </h3>
                  <div className="space-y-1.5 text-xs">
                    {diagnostics.dense_candidates.map((c) => (
                      <div
                        key={`dense-${c.chunk_id}`}
                        className="rounded border border-slate-200 p-2"
                      >
                        <div className="flex justify-between font-medium text-slate-800">
                          <span>
                            #{c.rank} {c.document_title}
                          </span>
                          <span className="font-mono">{c.score}</span>
                        </div>
                        <p className="mt-0.5 text-slate-500 truncate">
                          {c.section_title} (p.{c.page_number})
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : loadingDocs ? (
        <LoadingState label="Loading authorized guides..." />
      ) : docs.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="No knowledge documents available"
          description="Your organization has not published any knowledge documents for your role yet."
        />
      ) : (
        <div className="space-y-3">
          <p className="text-xs font-medium text-slate-500">
            Authorized Guides ({docs.length})
          </p>
          <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {docs.map((doc) => (
              <div
                key={doc.id}
                className="flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <p className="text-sm font-medium text-slate-900">
                    {doc.title}
                  </p>
                  <p className="text-xs text-slate-600">
                    {doc.original_filename} · v{doc.version} · {doc.chunk_count}{" "}
                    chunks
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <StatusBadge
                    label={formatStatusLabel(doc.status)}
                    variant={doc.status}
                  />
                  <button
                    type="button"
                    onClick={() => setReaderDocId(doc.id)}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    View
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        const blob = await apiClient.downloadDocumentBlob(doc.id);
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement("a");
                        a.href = url;
                        a.download = doc.original_filename;
                        a.click();
                        URL.revokeObjectURL(url);
                        notify("Document downloaded.", "success");
                      } catch (err) {
                        notify(
                          err instanceof ApiError ? err.detail : "Download failed.",
                          "error"
                        );
                      }
                    }}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      <DocumentReaderModal
        documentId={readerDocId}
        onClose={() => setReaderDocId(null)}
      />
    </div>
  );
}
