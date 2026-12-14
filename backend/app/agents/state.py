"""Typed LangGraph state schema for the Enterprise IT Support Agentic RAG Copilot."""

from typing import Any, TypedDict


class CopilotState(TypedDict, total=False):
    """Typed state persisted across LangGraph nodes and checkpoints (never stores secrets)."""

    organization_id: str
    user_id: str
    user_role: str
    conversation_id: str
    thread_id: str
    conversation_history: list[dict[str, str]]
    original_question: str
    previous_question: str
    resolved_question: str
    normalized_query: str
    retrieval_queries: list[str]
    intent: str
    issue_category: str
    issue_priority: str
    is_public_current_query: bool
    is_public_guidance_query: bool
    public_subject: str
    retrieval_attempts: int
    retrieved_chunks: list[dict[str, Any]]
    kb_evidence_grade: str
    kb_grade_reason: str
    kb_grader_unavailable: bool
    web_results: list[dict[str, Any]]
    web_evidence_grade: str
    web_grade_reason: str
    web_search_unavailable: bool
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
