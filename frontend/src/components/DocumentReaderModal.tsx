"use client";

import { useEffect, useState } from "react";
import { Download, Loader2, X } from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import { FormattedMessage } from "@/components/FormattedMessage";
import { useToast } from "@/components/ui/Toast";
import type { DocumentContentResponse } from "@/types/portal";

interface DocumentReaderModalProps {
  documentId: string | null;
  onClose: () => void;
}

export function DocumentReaderModal({
  documentId,
  onClose,
}: DocumentReaderModalProps) {
  const { notify } = useToast();
  const [doc, setDoc] = useState<DocumentContentResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!documentId) {
      setDoc(null);
      return;
    }
    setLoading(true);
    setError(null);
    apiClient
      .getDocumentContent(documentId)
      .then(setDoc)
      .catch((err) => {
        setError(
          err instanceof ApiError ? err.detail : "Unable to load document."
        );
      })
      .finally(() => setLoading(false));
  }, [documentId]);

  useEffect(() => {
    if (!documentId) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [documentId, onClose]);

  if (!documentId) return null;

  async function handleDownload() {
    if (!documentId || !doc) return;
    try {
      const blob = await apiClient.downloadDocumentBlob(documentId);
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
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="reader-modal-title"
    >
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="min-w-0">
            <h2
              id="reader-modal-title"
              className="truncate text-base font-semibold text-slate-900"
            >
              {doc ? doc.title : "Document Viewer"}
            </h2>
            {doc ? (
              <p className="text-xs text-slate-600">
                {doc.original_filename} · v{doc.version} ·{" "}
                {doc.file_type.toUpperCase()}
              </p>
            ) : null}
          </div>
          <div className="flex items-center gap-2">
            {doc ? (
              <button
                type="button"
                onClick={handleDownload}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </button>
            ) : null}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close document viewer"
              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {loading ? (
            <div className="flex items-center justify-center py-12 text-sm text-slate-600">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-600" />
              Loading document...
            </div>
          ) : error ? (
            <p className="text-sm text-rose-700">{error}</p>
          ) : doc ? (
            <FormattedMessage content={doc.content} />
          ) : null}
        </div>
      </div>
    </div>
  );
}
