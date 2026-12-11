"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, FileUp, Loader2, X } from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import type { DocumentUploadResponse } from "@/types/portal";

interface IngestDocumentModalProps {
  open: boolean;
  isAdmin: boolean;
  onClose: () => void;
  onSuccess?: (result: DocumentUploadResponse) => void;
}

export function IngestDocumentModal({
  open,
  isAdmin,
  onClose,
  onSuccess,
}: IngestDocumentModalProps) {
  const [adminApiKey, setAdminApiKey] = useState("");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [progressPct, setProgressPct] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DocumentUploadResponse | null>(null);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !uploading) {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, uploading, onClose]);

  if (!open) return null;

  function resetAndClose() {
    if (uploading) return;
    setError(null);
    setResult(null);
    setProgressPct(0);
    onClose();
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Please select a PDF, TXT, Markdown, or DOCX file.");
      return;
    }

    setUploading(true);
    setError(null);
    setResult(null);
    setProgressPct(25);

    const timer = setInterval(() => {
      setProgressPct((prev) => (prev < 85 ? prev + 10 : prev));
    }, 350);

    try {
      const formData = new FormData();
      const docTitle =
        title.trim() || file.name.replace(/\.[^/.]+$/, "") || "Company IT Document";
      formData.append("file", file);
      formData.append("title", docTitle);
      formData.append("access_scope", "organization");

      const res = await apiClient.uploadDocument(formData, adminApiKey);
      setProgressPct(100);
      setResult(res);
      setFile(null);
      setTitle("");
      onSuccess?.(res);
    } catch (err) {
      setProgressPct(0);
      setError(
        err instanceof ApiError
          ? err.detail
          : "Document ingestion failed. Please check the file and permissions."
      );
    } finally {
      clearInterval(timer);
      setUploading(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ingest-modal-title"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 text-slate-900 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2
              id="ingest-modal-title"
              className="text-base font-semibold text-slate-900"
            >
              Ingest Company Document
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Upload PDF, TXT, Markdown, or DOCX. The document is chunked,
              embedded, and indexed into Pinecone.
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            aria-label="Close modal"
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="ingest-admin-key"
              className="block text-xs font-medium text-slate-700"
            >
              Admin API Key
            </label>
            <input
              id="ingest-admin-key"
              type="password"
              value={adminApiKey}
              onChange={(e) => setAdminApiKey(e.target.value)}
              disabled={uploading}
              placeholder={
                isAdmin
                  ? "Optional (signed in as Administrator)"
                  : "Enter Admin API Key"
              }
              className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:border-blue-600 focus:outline-none disabled:bg-slate-50"
            />
          </div>

          <div>
            <label
              htmlFor="ingest-doc-title"
              className="block text-xs font-medium text-slate-700"
            >
              Document Title (optional)
            </label>
            <input
              id="ingest-doc-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              disabled={uploading}
              placeholder="e.g. Corporate VPN Troubleshooting Guide"
              className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus:border-blue-600 focus:outline-none disabled:bg-slate-50"
            />
          </div>

          <div>
            <label
              htmlFor="ingest-file-input"
              className="block text-xs font-medium text-slate-700"
            >
              Document File
            </label>
            <label
              htmlFor="ingest-file-input"
              className="mt-1.5 flex cursor-pointer items-center justify-between gap-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-700 hover:border-blue-400 hover:bg-blue-50/40"
            >
              <span className="flex items-center gap-2.5 truncate">
                <FileUp className="h-4 w-4 shrink-0 text-blue-600" />
                <span className="truncate">
                  {file ? file.name : "Choose .pdf, .txt, .md, or .docx file"}
                </span>
              </span>
              {file ? (
                <span className="shrink-0 font-mono text-[11px] text-slate-600">
                  {(file.size / 1024).toFixed(1)} KB
                </span>
              ) : null}
            </label>
            <input
              id="ingest-file-input"
              type="file"
              accept=".pdf,.txt,.md,.docx"
              disabled={uploading}
              onChange={(e) => {
                const picked = e.target.files?.[0] ?? null;
                setFile(picked);
                setError(null);
                setResult(null);
              }}
              className="sr-only"
            />
          </div>

          {uploading ? (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span>Chunking, embedding, and indexing...</span>
                <span className="font-mono">{progressPct}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full bg-blue-600 transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>
          ) : null}

          {error ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          ) : null}

          {result ? (
            <div className="flex items-start gap-2 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <p className="font-semibold">
                  {result.deduplicated
                    ? "Document already indexed (deduplicated)"
                    : "Document indexed successfully"}
                </p>
                <p className="mt-0.5 text-emerald-800">
                  {result.document.title} · {result.document.chunk_count} chunks ·
                  Status: {result.document.status}
                </p>
              </div>
            </div>
          ) : null}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={resetAndClose}
              disabled={uploading}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={uploading || !file}
              className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : null}
              <span>Index Document</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
