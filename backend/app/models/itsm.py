"""Enterprise ITSM & M365 integration configuration model."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ITSMIntegration(Base):
    """Per-organization ITSM connector (ServiceNow, Jira, Microsoft 365)."""

    __tablename__ = "itsm_integrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # servicenow | jira | microsoft_365
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    webhook_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    project_or_queue: Mapped[str] = mapped_column(String(120), nullable=False, default="IT-DESK")
    last_sync_status: Mapped[str] = mapped_column(String(64), nullable=False, default="never")
    last_sync_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    synced_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
