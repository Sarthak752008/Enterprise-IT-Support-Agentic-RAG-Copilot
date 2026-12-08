"""Pydantic schemas for Tickets, Events, Comments, Approvals, and SLA Policies."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.ticket import TicketPriority, TicketStatus, VisibilityScope


class TicketCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5, max_length=4000)
    category: str = Field(default="General IT", max_length=80)
    priority: TicketPriority = TicketPriority.P3


class TicketDraftConfirmRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)
    decision: Literal["confirmed", "rejected"]
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=4000)
    category: str = Field(default="General IT", max_length=80)
    priority: TicketPriority = TicketPriority.P3
    conversation_id: str | None = None
    message_id: str | None = None
    source_used: str | None = None


class TicketUpdateRequest(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    assignee_id: str | None = None


class TicketResolveRequest(BaseModel):
    resolution_notes: str = Field(min_length=3, max_length=4000)


class TicketCommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    visibility: VisibilityScope = VisibilityScope.PUBLIC


class TicketEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    actor_id: str | None
    event_type: str
    old_value: str | None
    new_value: str | None
    visibility: VisibilityScope
    created_at: datetime


class TicketCommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    author_id: str
    body: str
    visibility: VisibilityScope
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_number: str
    organization_id: str
    requester_id: str
    assignee_id: str | None
    title: str
    description: str
    category: str
    priority: TicketPriority
    status: TicketStatus
    source_conversation_id: str | None
    source_used: str | None
    resolution_notes: str | None
    first_response_due_at: datetime | None
    resolution_due_at: datetime | None
    escalation_at: datetime | None
    first_response_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    sla_status: str = "ON_TRACK"


class TicketDetailOut(TicketOut):
    events: list[TicketEventOut] = []
    comments: list[TicketCommentOut] = []


class PaginatedTicketsResponse(BaseModel):
    items: list[TicketOut]
    total: int
    limit: int
    offset: int


class DraftConfirmResponse(BaseModel):
    decision: str
    idempotency_key: str
    ticket: TicketOut | None = None


class TicketSummaryOut(BaseModel):
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    at_risk_or_breached_sla: int


class SLAPolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    priority: TicketPriority
    first_response_minutes: int
    resolution_minutes: int
    business_hours_only: bool
    business_start_hour: int
    business_end_hour: int
    timezone_name: str
    enabled: bool


class SLAPolicyUpdateRequest(BaseModel):
    first_response_minutes: int = Field(ge=5, le=10080)
    resolution_minutes: int = Field(ge=15, le=43200)
    business_hours_only: bool = True
    business_start_hour: int = Field(default=9, ge=0, le=23)
    business_end_hour: int = Field(default=18, ge=1, le=23)
    timezone_name: str = Field(default="UTC", max_length=64)
    enabled: bool = True
