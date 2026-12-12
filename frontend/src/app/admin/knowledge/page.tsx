"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  Download,
  Eye,
  FileEdit,
  FilePlus2,
  FileUp,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import { AdminShell } from "@/components/portals/AdminShell";
import { DocsEditorModal } from "@/components/DocsEditorModal";
import { DocumentReaderModal } from "@/components/DocumentReaderModal";
import { PageHeader } from "@/components/ui/PageHeader";
import { DataTable, type Column } from "@/components/ui/DataTable";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { ErrorState } from "@/components/ui/ErrorState";
import { LoadingState } from "@/components/ui/LoadingState";
import { FormField } from "@/components/ui/FormField";
import { useToast } from "@/components/ui/Toast";
import { ApiError, apiClient } from "@/lib/api-client";
import type { AccessScope, KnowledgeDocument } from "@/types/portal";

const ALLOWED_EXTS = [".pdf", ".docx", ".txt", ".md"];

function formatStatusLabel(status: KnowledgeDocument["status"]): string {
  if (status === "awaiting_indexing") return "Stored / Awaiting Indexing";
  return status.replace("_", " ");
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function AdminKnowledgePage() {
  const { notify } = useToast();

  const [docs, setDocs] = useState<KnowledgeDocument[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const [editorDocId, setEditorDocId] = useState<string | null>(null);
  const [readerDocId, setReaderDocId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");

  // Upload dialog state
  const [uploadOpen, setUploadOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [accessScope, setAccessScope] = useState<AccessScope>("organization");
  const [dragActive, setDragActive] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  // Drawer & confirm state
  const [detailDoc, setDetailDoc] = useState<KnowledgeDocument | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    type: "reprocess" | "archive";
    doc: KnowledgeDocument;
  } | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  function loadDocuments(q = searchQuery, status = statusFilter) {
    setLoading(true);
    setError(null);
    apiClient
      .listDocuments({
        q: q.trim() || undefined,
        status: status || undefined,
        limit: 50,
      })
      .then((res) => {
        setDocs(res.items);
        setTotal(res.total);
      })
      .catch((err) => {
        setError(
          err instanceof ApiError ? err.detail : "Failed to load documents."
        );
      })
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadDocuments();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleFilePicked(file: File | null) {
    setUploadError(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTS.some((ext) => lower.endsWith(ext))) {
      setUploadError("Unsupported file type. Allowed: .pdf, .docx, .txt, .md");
      return;
    }
    setSelectedFile(file);
    if (!docTitle.trim()) {
      setDocTitle(file.name.replace(/\.[^.]+$/, ""));
    }
  }

  async function handleUploadSubmit(e: React.FormEvent) {
    e.preventDefault();
    setUploadError(null);
    if (!selectedFile) {
      setUploadError("Please select a file to upload.");
      return;
    }
    if (!docTitle.trim()) {
      setUploadError("Document title is required.");
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("title", docTitle.trim());
    formData.append("access_scope", accessScope);

    setUploading(true);
    try {
      const res = await apiClient.uploadDocument(formData);
      if (res.deduplicated) {
        notify("Identical file already exists (deduplicated).", "info");
      } else if (res.document.status === "failed") {
        notify(
          res.document.error_message || "Document failed to parse.",
          "error"
        );
      } else {
        notify(`Uploaded "${res.document.title}"`, "success");
      }
      setUploadOpen(false);
      setSelectedFile(null);
      setDocTitle("");
      loadDocuments();
    } catch (err) {
      setUploadError(
        err instanceof ApiError ? err.detail : "Upload failed."
      );
    } finally {
      setUploading(false);
    }
  }

  async function executeConfirm() {
    if (!confirmAction) return;
    setActionLoading(true);
    try {
      if (confirmAction.type === "reprocess") {
        const res = await apiClient.reprocessDocument(confirmAction.doc.id);
        notify(
          `Reprocessed "${res.document.title}" (v${res.document.version})`,
          "success"
        );
      } else {
        const archived = await apiClient.archiveDocument(confirmAction.doc.id);
        notify(`Archived "${archived.title}"`, "info");
      }
      setConfirmAction(null);
      setDetailDoc(null);
      loadDocuments();
    } catch (err) {
      notify(
        err instanceof ApiError ? err.detail : "Operation failed.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  }

  const columns: Column<KnowledgeDocument>[] = [
    {
      key: "title",
      header: "Document",
      render: (row) => (
        <button
          type="button"
          onClick={() => setDetailDoc(row)}
          className="text-left hover:underline"
        >
          <p className="font-medium text-slate-900">{row.title}</p>
          <p className="text-xs text-slate-500">
            {row.original_filename} · {formatBytes(row.file_size)}
          </p>
        </button>
      ),
    },
    {
      key: "type",
      header: "Type",
      render: (row) => (
        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-mono uppercase text-slate-700">
          {row.file_type}
        </span>
      ),
    },
    {
      key: "version",
      header: "Version",
      render: (row) => <span className="font-mono text-xs">v{row.version}</span>,
    },
    {
      key: "chunks",
      header: "Chunks",
      render: (row) => <span className="text-xs">{row.chunk_count}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <StatusBadge
          label={formatStatusLabel(row.status)}
          variant={row.status}
        />
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <button
            type="button"
            onClick={() => setReaderDocId(row.id)}
            className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-blue-600 hover:underline"
          >
            <Eye className="h-3 w-3" />
            View
          </button>
          <button
            type="button"
            onClick={() => setDetailDoc(row)}
            className="font-medium text-slate-700 hover:underline"
          >
            Details
          </button>
          {row.status !== "archived" && (row.file_type === "md" || row.file_type === "txt") ? (
            <button
              type="button"
              onClick={() => {
                setEditorDocId(row.id);
                setEditorOpen(true);
              }}
              className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline"
            >
              <FileEdit className="h-3 w-3" />
              Edit in Docs
            </button>
          ) : null}
          <button
            type="button"
            onClick={async () => {
              try {
                const blob = await apiClient.downloadDocumentBlob(row.id);
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = row.original_filename;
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
            className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-blue-600 hover:underline"
          >
            <Download className="h-3 w-3" />
            Download
          </button>
          {row.status !== "archived" ? (
            <>
              <button
                type="button"
                onClick={() => setConfirmAction({ type: "reprocess", doc: row })}
                className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline"
              >
                <RefreshCw className="h-3 w-3" />
                Reprocess
              </button>
              <button
                type="button"
                onClick={() => setConfirmAction({ type: "archive", doc: row })}
                className="inline-flex items-center gap-1 font-medium text-rose-600 hover:underline"
              >
                <Archive className="h-3 w-3" />
                Archive
              </button>
            </>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <AdminShell section="Knowledge Base">
      <PageHeader
        title="Knowledge Base"
        description={`Upload, index, and manage the IT guides that power AI Support answers (${total} total).`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setEditorDocId(null);
                setEditorOpen(true);
              }}
              className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <FilePlus2 className="h-4 w-4" />
              New Doc (Editor)
            </button>
            <button
              type="button"
              onClick={() => {
                setUploadError(null);
                setUploadOpen(true);
              }}
              className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
            >
              <Upload className="h-4 w-4" />
              Upload Document
            </button>
          </div>
        }
      />

      <div className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            aria-label="Filter documents"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              loadDocuments(e.target.value, statusFilter);
            }}
            placeholder="Filter by title or filename..."
            className="w-full rounded-md border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            loadDocuments(searchQuery, e.target.value);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
        >
          <option value="">All statuses</option>
          <option value="awaiting_indexing">Stored / Awaiting Indexing</option>
          <option value="indexed">Indexed</option>
          <option value="failed">Failed</option>
          <option value="archived">Archived</option>
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading knowledge base documents..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => loadDocuments()} />
      ) : (
        <DataTable
          columns={columns}
          rows={docs}
          rowKey={(row) => row.id}
          emptyTitle="No documents uploaded yet"
          emptyDescription="Upload PDF, DOCX, TXT, or Markdown IT guides to populate the knowledge base."
        />
      )}

      {/* Upload Modal */}
      {uploadOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="upload-modal-title"
        >
          <div className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-6 shadow-lg">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2
                id="upload-modal-title"
                className="text-base font-semibold text-slate-900"
              >
                Upload Knowledge Document
              </h2>
              <button
                type="button"
                aria-label="Close upload modal"
                onClick={() => setUploadOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleUploadSubmit} className="mt-4 space-y-4">
              {uploadError ? (
                <div
                  role="alert"
                  className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800"
                >
                  {uploadError}
                </div>
              ) : null}

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  handleFilePicked(e.dataTransfer.files?.[0] ?? null);
                }}
                className={`rounded-lg border-2 border-dashed p-6 text-center transition ${
                  dragActive
                    ? "border-blue-500 bg-blue-50"
                    : "border-slate-300 bg-slate-50"
                }`}
              >
                <FileUp className="mx-auto h-7 w-7 text-slate-400" />
                <p className="mt-2 text-sm text-slate-700">
                  {selectedFile ? (
                    <span className="font-medium text-slate-900">
                      {selectedFile.name} ({formatBytes(selectedFile.size)})
                    </span>
                  ) : (
                    "Drag and drop a .pdf, .docx, .txt, or .md file here"
                  )}
                </p>
                <label className="mt-3 inline-block cursor-pointer rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100">
                  Browse file
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    className="sr-only"
                    onChange={(e) =>
                      handleFilePicked(e.target.files?.[0] ?? null)
                    }
                  />
                </label>
              </div>

              <FormField id="docTitle" label="Document Title">
                <input
                  id="docTitle"
                  type="text"
                  value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="e.g. Corporate VPN Troubleshooting Guide"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
                />
              </FormField>

              <FormField id="accessScope" label="Access Scope">
                <select
                  id="accessScope"
                  value={accessScope}
                  onChange={(e) =>
                    setAccessScope(e.target.value as AccessScope)
                  }
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  <option value="organization">
                    Organization-wide (all authenticated roles)
                  </option>
                  <option value="role_restricted">
                    Admin-only restricted
                  </option>
                </select>
              </FormField>

              <div className="flex justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => setUploadOpen(false)}
                  className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploading}
                  className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
                >
                  {uploading ? "Ingesting..." : "Upload & Ingest"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Detail Drawer */}
      {detailDoc ? (
        <div
          className="fixed inset-0 z-40 flex justify-end bg-slate-900/30"
          role="dialog"
          aria-modal="true"
          aria-labelledby="drawer-title"
        >
          <div className="h-full w-full max-w-md overflow-y-auto border-l border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <h2
                  id="drawer-title"
                  className="text-base font-semibold text-slate-900"
                >
                  {detailDoc.title}
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {detailDoc.original_filename}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close document details"
                onClick={() => setDetailDoc(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <dl className="mt-4 divide-y divide-slate-100 text-sm">
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Status</dt>
                <dd>
                  <StatusBadge
                    label={formatStatusLabel(detailDoc.status)}
                    variant={detailDoc.status}
                  />
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Version</dt>
                <dd className="font-mono">v{detailDoc.version}</dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Pages / Chunks</dt>
                <dd>
                  {detailDoc.page_count} pages · {detailDoc.chunk_count} chunks
                </dd>
              </div>
              <div className="flex justify-between py-2.5">
                <dt className="text-slate-500">Allowed Roles</dt>
                <dd className="font-mono text-xs">
                  {detailDoc.allowed_roles.join(", ")}
                </dd>
              </div>
              <div className="py-2.5">
                <dt className="text-slate-500">SHA-256 Checksum</dt>
                <dd className="mt-1 break-all font-mono text-xs text-slate-700">
                  {detailDoc.checksum}
                </dd>
              </div>
              {detailDoc.error_message ? (
                <div className="py-2.5">
                  <dt className="text-rose-600 font-medium">Processing Error</dt>
                  <dd className="mt-1 rounded-md border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-800">
                    {detailDoc.error_message}
                  </dd>
                </div>
              ) : null}
            </dl>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction?.type === "archive"
            ? "Archive document"
            : "Reprocess document"
        }
        description={
          confirmAction?.type === "archive"
            ? `Archive "${confirmAction.doc.title}"? It will no longer appear in employee or support searches.`
            : `Reprocess "${confirmAction?.doc.title}"? This increments the document version and regenerates chunks.`
        }
        destructive={confirmAction?.type === "archive"}
        isSubmitting={actionLoading}
        onConfirm={executeConfirm}
        onCancel={() => setConfirmAction(null)}
      />

      <DocsEditorModal
        open={editorOpen}
        documentId={editorDocId}
        onClose={() => setEditorOpen(false)}
        onSaved={(res) => {
          notify(
            `Saved "${res.document.title}" (v${res.document.version}, ${res.document.chunk_count} chunks).`,
            "success"
          );
          loadDocuments();
        }}
      />

      <DocumentReaderModal
        documentId={readerDocId}
        onClose={() => setReaderDocId(null)}
      />
    </AdminShell>
  );
}
