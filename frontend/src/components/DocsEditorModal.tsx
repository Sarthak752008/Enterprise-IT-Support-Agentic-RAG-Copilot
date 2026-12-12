"use client";

import { useEffect, useRef, useState } from "react";
import {
  Bold,
  Code,
  Columns,
  Eye,
  Heading2,
  List,
  ListOrdered,
  Loader2,
  PenLine,
  Save,
  X,
} from "lucide-react";
import { ApiError, apiClient } from "@/lib/api-client";
import { FormattedMessage } from "@/components/FormattedMessage";
import type { DocumentUploadResponse } from "@/types/portal";

interface DocsEditorModalProps {
  open: boolean;
  documentId?: string | null;
  onClose: () => void;
  onSaved: (res: DocumentUploadResponse) => void;
}

type ViewMode = "split" | "write" | "preview";

export function DocsEditorModal({
  open,
  documentId,
  onClose,
  onSaved,
}: DocsEditorModalProps) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [version, setVersion] = useState<number>(1);
  const [accessScope, setAccessScope] = useState<"organization" | "role_restricted">("organization");
  const [viewMode, setViewMode] = useState<ViewMode>("split");
  const [loadingDoc, setLoadingDoc] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const isEditMode = Boolean(documentId);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (documentId) {
      setLoadingDoc(true);
      apiClient
        .getDocumentContent(documentId)
        .then((doc) => {
          setTitle(doc.title);
          setContent(doc.content);
          setVersion(doc.version);
        })
        .catch((err) => {
          setError(
            err instanceof ApiError ? err.detail : "Unable to load document."
          );
        })
        .finally(() => setLoadingDoc(false));
    } else {
      setTitle("");
      setContent(
        "# New IT Support Guide\n\n## Overview\nDescribe the policy or troubleshooting procedure here.\n\n## Step-by-Step Resolution\n1. Check...\n2. Verify...\n"
      );
      setVersion(1);
      setAccessScope("organization");
    }
  }, [open, documentId]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !saving) {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, saving, onClose]);

  if (!open) return null;

  function insertSnippet(prefix: string, suffix = "") {
    const el = textareaRef.current;
    if (!el) {
      setContent((prev) => `${prev}\n${prefix}${suffix}`);
      return;
    }
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const selected = content.slice(start, end) || "text";
    const next =
      content.slice(0, start) + prefix + selected + suffix + content.slice(end);
    setContent(next);
    setTimeout(() => {
      el.focus();
      el.setSelectionRange(start + prefix.length, start + prefix.length + selected.length);
    }, 0);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim() || !content.trim()) {
      setError("Both document title and content are required.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const res = documentId
        ? await apiClient.updateDocInEditor(documentId, {
            title: title.trim(),
            content,
          })
        : await apiClient.createDocInEditor({
            title: title.trim(),
            content,
            access_scope: accessScope,
          });
      onSaved(res);
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Failed to save and index document."
      );
    } finally {
      setSaving(false);
    }
  }

  const wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="docs-editor-title"
    >
      <div className="flex h-[88vh] w-full max-w-5xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <h2
              id="docs-editor-title"
              className="text-base font-semibold text-slate-900"
            >
              {isEditMode ? `Docs Editor · Editing (v${version})` : "Docs Editor · New IT Guide"}
            </h2>
            <p className="text-xs text-slate-600">
              Author or update Markdown IT knowledge documents and index them directly for Hybrid RAG.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            aria-label="Close Docs Editor"
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="flex min-h-0 flex-1 flex-col">
          {/* Title & Controls */}
          <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-slate-50 px-5 py-3">
            <div className="flex-1 min-w-[220px]">
              <label htmlFor="docs-editor-name" className="sr-only">
                Document Title
              </label>
              <input
                id="docs-editor-name"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={saving || loadingDoc}
                placeholder="Enter IT guide title..."
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-900 placeholder:text-slate-500 focus:border-blue-600 focus:outline-none"
              />
            </div>

            {!isEditMode ? (
              <select
                aria-label="Document visibility"
                value={accessScope}
                onChange={(e) =>
                  setAccessScope(
                    e.target.value as "organization" | "role_restricted"
                  )
                }
                disabled={saving}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                <option value="organization">Organization-wide</option>
                <option value="role_restricted">Admin &amp; Support only</option>
              </select>
            ) : null}

            <div className="inline-flex rounded-md border border-slate-300 bg-white p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setViewMode("write")}
                className={`inline-flex items-center gap-1 rounded px-2.5 py-1 ${
                  viewMode === "write"
                    ? "bg-blue-50 font-semibold text-blue-700"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <PenLine className="h-3.5 w-3.5" />
                Write
              </button>
              <button
                type="button"
                onClick={() => setViewMode("split")}
                className={`hidden sm:inline-flex items-center gap-1 rounded px-2.5 py-1 ${
                  viewMode === "split"
                    ? "bg-blue-50 font-semibold text-blue-700"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Columns className="h-3.5 w-3.5" />
                Split
              </button>
              <button
                type="button"
                onClick={() => setViewMode("preview")}
                className={`inline-flex items-center gap-1 rounded px-2.5 py-1 ${
                  viewMode === "preview"
                    ? "bg-blue-50 font-semibold text-blue-700"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                <Eye className="h-3.5 w-3.5" />
                Preview
              </button>
            </div>
          </div>

          {/* Markdown Formatting Toolbar */}
          {viewMode !== "preview" ? (
            <div className="flex flex-wrap items-center gap-1 border-b border-slate-200 px-5 py-1.5 text-slate-600">
              <button
                type="button"
                onClick={() => insertSnippet("## ")}
                aria-label="Insert heading"
                title="Heading"
                className="rounded p-1.5 hover:bg-slate-100 hover:text-slate-900"
              >
                <Heading2 className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => insertSnippet("**", "**")}
                aria-label="Bold"
                title="Bold"
                className="rounded p-1.5 hover:bg-slate-100 hover:text-slate-900"
              >
                <Bold className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => insertSnippet("`", "`")}
                aria-label="Inline code"
                title="Inline Code"
                className="rounded p-1.5 hover:bg-slate-100 hover:text-slate-900"
              >
                <Code className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => insertSnippet("- ")}
                aria-label="Bullet list"
                title="Bullet List"
                className="rounded p-1.5 hover:bg-slate-100 hover:text-slate-900"
              >
                <List className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => insertSnippet("1. ")}
                aria-label="Numbered list"
                title="Numbered List"
                className="rounded p-1.5 hover:bg-slate-100 hover:text-slate-900"
              >
                <ListOrdered className="h-4 w-4" />
              </button>
              <span className="ml-auto text-xs text-slate-600">
                {wordCount} words · {content.length} chars
              </span>
            </div>
          ) : null}

          {error ? (
            <div
              role="alert"
              className="mx-5 mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
            >
              {error}
            </div>
          ) : null}

          {/* Editor / Preview Body */}
          <div className="min-h-0 flex-1 grid grid-cols-1 sm:grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-slate-200">
            {loadingDoc ? (
              <div className="col-span-2 flex items-center justify-center p-8 text-sm text-slate-600">
                <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-600" />
                Loading document content...
              </div>
            ) : (
              <>
                {viewMode !== "preview" ? (
                  <div
                    className={`min-h-0 flex flex-col ${
                      viewMode === "write" ? "col-span-2" : ""
                    }`}
                  >
                    <textarea
                      ref={textareaRef}
                      aria-label="Markdown document content"
                      value={content}
                      onChange={(e) => setContent(e.target.value)}
                      disabled={saving}
                      className="h-full w-full flex-1 resize-none p-5 font-mono text-xs leading-relaxed text-slate-900 focus:outline-none"
                    />
                  </div>
                ) : null}

                {viewMode !== "write" ? (
                  <div
                    className={`min-h-0 overflow-y-auto bg-slate-50/50 p-5 ${
                      viewMode === "preview" ? "col-span-2" : ""
                    }`}
                  >
                    <p className="mb-3 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                      Live Preview
                    </p>
                    <FormattedMessage content={content} />
                  </div>
                ) : null}
              </>
            )}
          </div>

          {/* Footer */}
          <div className="flex items-center justify-end gap-2.5 border-t border-slate-200 px-5 py-3">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || loadingDoc}
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {saving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Save className="h-3.5 w-3.5" />
              )}
              <span>{isEditMode ? "Save New Version & Index" : "Create & Index Doc"}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
