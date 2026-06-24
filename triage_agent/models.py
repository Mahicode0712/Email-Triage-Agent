"""Email triage agent — shared data models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class UrgencyLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EmailMessage(BaseModel):
    id: str
    thread_id: Optional[str] = None
    subject: str
    sender: str
    sender_email: str
    recipients: list[str] = Field(default_factory=list)
    date: datetime
    body_text: str
    body_html: Optional[str] = None
    is_read: bool = False
    labels: list[str] = Field(default_factory=list)
    in_reply_to: Optional[str] = None
    references: list[str] = Field(default_factory=list)


class EmailCategory(str, Enum):
    MEETING = "meeting_request"
    QUESTION = "question"
    FYI = "fyi"
    ACTION_REQUIRED = "action_required"
    INTRODUCTION = "introduction"
    FOLLOW_UP = "follow_up"
    SUPPORT = "support"
    INVOICE = "invoice"
    NEWSLETTER = "newsletter"
    SPAM_LIKE = "spam_like"
    OTHER = "other"


class TriageResult(BaseModel):
    email: EmailMessage
    summary: str
    urgency: UrgencyLevel
    urgency_reason: str
    category: EmailCategory
    suggested_action: str
    draft_reply: Optional[str] = None
    memory_context: Optional[str] = None


class DraftApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"
    SENT = "sent"


class PendingDraft(BaseModel):
    triage: TriageResult
    final_body: str
    status: DraftApprovalStatus = DraftApprovalStatus.PENDING
