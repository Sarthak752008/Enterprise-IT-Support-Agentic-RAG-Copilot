"""Typed LangGraph state schema for the Enterprise IT Support Agentic RAG Copilot."""

from typing import Any, TypedDict


class CopilotState(TypedDict, total=False):
    """Typed state persisted across LangGraph nodes and checkpoints (never stores secrets)."""

    organization_id: str
    user_id: str
    user_role: str
    conversation_id: str
    thread_id: str
    original_question: str
    normalized_query: str
    intent: str
    issue_category: str
    issue_priority: str
    is_public_current_query: bool
    retrieval_attempts: int
    retrieved_chunks: list[dict[str, Any]]
    kb_evidence_grade: str
    kb_grade_reason: str
    web_results: list[dict[str, Any]]
    web_evidence_grade: str
    web_grade_reason: str
    answer: str
    citations: list[dict[str, Any]]
    verification_status: str
    verification_reasons: list[str]
    source_used: str
    workflow_trace: list[dict[str, Any]]
    needs_clarification: bool
    suggested_next_step: str
    ticket_draft: dict[str, Any] | None
    error_code: str | None
    model_name: str | None
    prompt_tokens: int
    completion_tokens: int
