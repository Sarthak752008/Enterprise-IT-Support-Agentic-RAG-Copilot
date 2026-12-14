"""Pydantic schemas for Agentic RAG conversations, messages, citations, and feedback."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatStatusOut(BaseModel):
    """Availability of external and local AI providers."""

    llm_configured: bool
    llm_model: str
    tavily_configured: bool
    public_web_configured: bool = False
    multimodal_ready: bool = False
    providers: dict[str, Any] = {}


class ConversationCreateRequest(BaseModel):
    """Create a new support conversation."""

    title: str = Field(default="New IT Support Chat", min_length=1, max_length=255)


class ConversationUpdateRequest(BaseModel):
    """Rename an existing support conversation."""

    title: str = Field(min_length=1, max_length=255)


class ConversationOut(BaseModel):
    """Conversation summary."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ChatMessageRequest(BaseModel):
    """User message sent to the Agentic RAG Copilot."""

    message: str = Field(min_length=1, max_length=4000)
    model_preference: Literal["auto", "groq", "gemini", "ollama"] = "auto"
    turn_id: UUID | None = None

    @field_validator("message")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be empty or whitespace only.")
        return value


class ChatMessageOut(BaseModel):
    """Persisted user or assistant message."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    source_used: str | None = None
    citations: list[dict[str, Any]] = []
    verification_status: str | None = None
    verification_reasons: list[str] = []
    issue_category: str | None = None
    suggested_priority: str | None = None
    needs_clarification: bool = False
    suggested_next_step: str | None = None
    ticket_draft: dict[str, Any] | None = None
    approval_request: dict[str, Any] | None = None
    workflow_trace: list[dict[str, Any]] | None = None
    model_name: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: int | None = None
    feedback_rating: str | None = None
    feedback_comment: str | None = None
    created_at: datetime


class FeedbackRequest(BaseModel):
    """Employee feedback on an assistant message."""

    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=500)
