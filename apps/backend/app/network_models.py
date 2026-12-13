"""Red de Obras: additive records referencing GALANT's existing identities."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.ext.hybrid import hybrid_method
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import uid, utcnow


class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class NetworkMember(Base):
    __tablename__ = "network_members"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(180), default="")
    title: Mapped[str] = mapped_column(String(180), default="")
    session_version: Mapped[int] = mapped_column(Integer, default=0)
    can_award: Mapped[bool] = mapped_column(Boolean, default=False)
    can_review_network: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    permissions: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class NetworkMembership(Base):
    __tablename__ = "network_memberships"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id"), primary_key=True)
    assigned_by: Mapped[str] = mapped_column(ForeignKey("users.id"))


class NetworkToken(Base):
    __tablename__ = "network_tokens"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NetworkRequirement(Record, Base):
    __tablename__ = "network_requirements"
    __table_args__ = (
        UniqueConstraint("org_id", "client_key", name="uq_network_request_key"),
        Index("ix_network_request_site_state", "org_id", "site_id", "state"),
    )
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    specialty: Mapped[str] = mapped_column(String(100))
    specialty_key: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(16), default="normal")
    workers: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    deadline: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(16), default="published")
    publish_to_facebook: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    search_outcome: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    review_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    return_reason: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    # Public metadata is distinct from the private worksite and internal requirement.
    public_location: Mapped[str] = mapped_column(String(120), nullable=False, default="", server_default="")
    poster_path: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    # User-reviewed public summary is independent from private technical description.
    public_summary: Mapped[str] = mapped_column(String(400), nullable=False, default="", server_default="")
    # Dates remain populated for existing matching/aggregation schemas, but are unconfirmed.
    start_date_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    client_key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    @hybrid_method
    def open_for_recruitment(self, on: date):
        return self.state == "published" and self.search_outcome is None and self.end_date >= on

    @open_for_recruitment.expression
    def open_for_recruitment(cls, on: date):
        return (cls.state == "published") & cls.search_outcome.is_(None) & (cls.end_date >= on)


class NetworkBneConnection(Record, Base):
    """Encrypted connection, scoped to organization and environment."""
    __tablename__ = "network_bne_connections"
    __table_args__ = (UniqueConstraint("org_id", "environment", name="uq_network_bne_connection"),
                      CheckConstraint("environment IN ('TEST','PRODUCTION')", name="ck_network_bne_environment"))
    environment: Mapped[str] = mapped_column(String(16))
    company_id: Mapped[int] = mapped_column(Integer)
    rut: Mapped[str] = mapped_column(String(16))
    company_name: Mapped[str] = mapped_column(String(200))
    encrypted_key: Mapped[str] = mapped_column(Text)
    encrypted_secret: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class NetworkBneWorksiteDefaults(Record, Base):
    """Explicitly confirmed public location and reusable employment suggestions."""
    __tablename__ = "network_bne_worksite_defaults"
    __table_args__ = (UniqueConstraint("org_id","site_id",name="uq_network_bne_worksite_defaults"),)
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id"),index=True)
    location: Mapped[dict] = mapped_column(JSON,default=dict,nullable=False)
    specialties: Mapped[dict] = mapped_column(JSON,default=dict,nullable=False)
    revision: Mapped[int] = mapped_column(Integer,default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=utcnow)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class NetworkBnePublication(Record, Base):
    """One BNE offer per requirement; TEST state never implies production."""
    __tablename__ = "network_bne_publications"
    __table_args__ = (UniqueConstraint("org_id", "requirement_id", name="uq_network_bne_requirement"),)
    requirement_id: Mapped[str] = mapped_column(ForeignKey("network_requirements.id"), index=True)
    state: Mapped[str] = mapped_column(String(24), default="draft")
    offer_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    offer_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    draft_data: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    draft_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    draft_requirement_version: Mapped[int | None] = mapped_column(Integer, nullable=True)


class NetworkBneTracking(Record, Base):
    """Minimal internal ATS history. No CV or BNE contact information is copied."""
    __tablename__ = "network_bne_tracking"
    __table_args__ = (
        UniqueConstraint("org_id", "requirement_id", "environment", "offer_id", "person_id", "revision", name="uq_bne_tracking_revision"),
        Index("ix_bne_tracking_scope", "org_id", "requirement_id", "environment", "offer_id", "person_id"),
    )
    requirement_id: Mapped[str] = mapped_column(ForeignKey("network_requirements.id"))
    environment: Mapped[str] = mapped_column(String(16))
    offer_id: Mapped[str] = mapped_column(String(40))
    person_id: Mapped[str] = mapped_column(String(40))
    revision: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(24))
    note: Mapped[str] = mapped_column(String(1000), default="")
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class NetworkBneSyncState(Record, Base):
    """Explicit per-offer polling policy and durable cursor, no candidate PII."""
    __tablename__ = "network_bne_sync_state"
    __table_args__ = (UniqueConstraint("org_id","requirement_id",name="uq_network_bne_sync_requirement"),)
    requirement_id: Mapped[str] = mapped_column(ForeignKey("network_requirements.id"),index=True)
    environment: Mapped[str] = mapped_column(String(16))
    offer_id: Mapped[str] = mapped_column(String(40))
    enabled: Mapped[bool] = mapped_column(Boolean,default=False)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    page: Mapped[int] = mapped_column(Integer,default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=utcnow,index=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
    status: Mapped[str] = mapped_column(String(32),default="idle")
    failures: Mapped[int] = mapped_column(Integer,default=0)
    lease: Mapped[str | None] = mapped_column(String(36),nullable=True)


class NetworkItem(Record, Base):
    __tablename__ = "network_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_network_item_positive"),)
    requirement_id: Mapped[str] = mapped_column(
        ForeignKey("network_requirements.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(24))
    position: Mapped[int] = mapped_column(Integer, default=0)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")


class NetworkCapacity(Record, Base):
    __tablename__ = "network_capacities"
    __table_args__ = (
        UniqueConstraint("org_id", "client_key", name="uq_network_capacity_key"),
    )
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id"), index=True)
    contractor_id: Mapped[str] = mapped_column(ForeignKey("contractors.id"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    specialty: Mapped[str] = mapped_column(String(100))
    specialty_key: Mapped[str] = mapped_column(String(100), index=True)
    situation: Mapped[str] = mapped_column(String(30))
    available_date: Mapped[date] = mapped_column(Date)
    workers: Mapped[int] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String(16))
    availability: Mapped[str] = mapped_column(String(16), default="estimated")
    notes: Mapped[str] = mapped_column(Text, default="")
    can_transfer: Mapped[bool] = mapped_column(Boolean, default=True)
    state: Mapped[str] = mapped_column(String(16), default="published")
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_on: Mapped[date] = mapped_column(Date)
    client_key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class NetworkPendingItem(Record, Base):
    __tablename__ = "network_pending_items"
    capacity_id: Mapped[str] = mapped_column(
        ForeignKey("network_capacities.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(180))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(24))
    end_date: Mapped[date] = mapped_column(Date)


class NetworkMatch(Record, Base):
    __tablename__ = "network_matches"
    __table_args__ = (
        UniqueConstraint("requirement_id", "capacity_id", name="uq_network_match"),
    )
    requirement_id: Mapped[str] = mapped_column(
        ForeignKey("network_requirements.id"), index=True
    )
    capacity_id: Mapped[str] = mapped_column(
        ForeignKey("network_capacities.id"), index=True
    )
    score: Mapped[int] = mapped_column(Integer)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class NetworkCoordination(Record, Base):
    __tablename__ = "network_coordinations"
    match_id: Mapped[str] = mapped_column(ForeignKey("network_matches.id"), unique=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    state: Mapped[str] = mapped_column(String(30), default="interested")
    reason: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class NetworkConversation(Record, Base):
    __tablename__ = "network_conversations"
    coordination_id: Mapped[str] = mapped_column(
        ForeignKey("network_coordinations.id"), unique=True
    )


class NetworkParticipant(Base):
    __tablename__ = "network_participants"
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("network_conversations.id"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NetworkMessage(Record, Base):
    __tablename__ = "network_messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "sender_id", "client_key", name="uq_network_message_key"
        ),
        Index("ix_network_message_time", "conversation_id", "created_at", "id"),
    )
    conversation_id: Mapped[str] = mapped_column(ForeignKey("network_conversations.id"))
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    client_key: Mapped[str] = mapped_column(String(80))


class NetworkAward(Record, Base):
    __tablename__ = "network_awards"
    __table_args__ = (
        UniqueConstraint("org_id", "client_key", name="uq_network_award_key"),
        CheckConstraint(
            "quantity > 0 AND executed >= 0 AND executed <= quantity",
            name="ck_network_award_quantity",
        ),
    )
    item_id: Mapped[str] = mapped_column(ForeignKey("network_items.id"), index=True)
    contractor_id: Mapped[str] = mapped_column(ForeignKey("contractors.id"), index=True)
    capacity_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_capacities.id"), nullable=True, index=True
    )
    coordination_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_coordinations.id"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    executed: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    workers: Mapped[int] = mapped_column(Integer, default=0)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(24), default="assigned")
    notes: Mapped[str] = mapped_column(Text, default="")
    awarded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    client_key: Mapped[str] = mapped_column(String(80))
    payload_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=1)


class NetworkNotification(Record, Base):
    __tablename__ = "network_notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key", name="uq_network_notice"),
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    event_key: Mapped[str] = mapped_column(String(180))
    title: Mapped[str] = mapped_column(String(240))
    resource_type: Mapped[str] = mapped_column(String(30))
    resource_id: Mapped[str] = mapped_column(String(36))
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NetworkAttachment(Record, Base):
    __tablename__ = "network_attachments"
    __table_args__ = (
        CheckConstraint(
            "(requirement_id IS NULL) <> (conversation_id IS NULL)",
            name="ck_network_attachment_target",
        ),
    )
    requirement_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_requirements.id"), nullable=True, index=True
    )
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("network_conversations.id"), nullable=True, index=True
    )
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(240))
    path: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))


class NetworkFacebookPost(Record, Base):
    """Un envío remoto por requerimiento y página, con estado duradero."""
    __tablename__ = "network_facebook_posts"
    __table_args__ = (
        UniqueConstraint("org_id", "requirement_id", "page_id", name="uq_network_fb_req_page"),
        Index("ix_network_fb_pending", "page_id", "state"),
    )
    requirement_id: Mapped[str] = mapped_column(ForeignKey("network_requirements.id"), index=True)
    page_id: Mapped[str] = mapped_column(String(40))
    post_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_version: Mapped[int] = mapped_column(Integer, default=1)
    action: Mapped[str] = mapped_column(String(16), default="publish")
    state: Mapped[str] = mapped_column(String(20), default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NetworkFacebookManual(Record, Base):
    """Auditoría de pruebas manuales; nunca confundir con requerimientos internos."""
    __tablename__ = "network_facebook_manual"
    __table_args__ = (
        UniqueConstraint("org_id", "client_key", name="uq_network_fb_manual_client"),
        Index("ix_network_fb_manual_queue", "page_id", "state"),
    )
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    page_id: Mapped[str] = mapped_column(String(40))
    client_key: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(16))  # verify, publish, delete
    state: Mapped[str] = mapped_column(String(20), default="pending")
    title: Mapped[str] = mapped_column(String(180), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    post_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    page_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(250), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NetworkCandidateFollowUp(Record, Base):
    """Per-requirement human tracking; never changes the Facebook lead globally."""
    __tablename__ = "network_candidate_followups"
    __table_args__ = (
        UniqueConstraint("org_id", "requirement_id", "lead_id", name="uq_network_candidate_need_lead"),
        Index("ix_network_candidate_need", "org_id", "requirement_id", "stage"),
    )
    requirement_id: Mapped[str] = mapped_column(
        ForeignKey("network_requirements.id"), nullable=False, index=True
    )
    lead_id: Mapped[str] = mapped_column(
        ForeignKey("facebook_leads.id"), nullable=False, index=True
    )
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="suggested")
    review_stage: Mapped[str] = mapped_column(String(20), nullable=False, default="incomplete", server_default="incomplete")
    review: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    follow_up_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class NetworkCandidateChatNote(Record, Base):
    """Private team message, isolated from Meta delivery and AI processing."""
    __tablename__ = "network_candidate_chat_notes"
    __table_args__ = (
        Index("ix_network_candidate_chat_scope", "org_id", "requirement_id", "lead_id", "created_at"),
    )
    requirement_id: Mapped[str] = mapped_column(ForeignKey("network_requirements.id"), nullable=False)
    lead_id: Mapped[str] = mapped_column(ForeignKey("facebook_leads.id"), nullable=False)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    author_name: Mapped[str] = mapped_column(String(255), nullable=False)
    author_role: Mapped[str] = mapped_column(String(16), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


class NetworkZone(Record, Base):
    __tablename__ = "network_zones"
    __table_args__ = (UniqueConstraint("org_id", "name_key", name="uq_network_zone_name"),)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class NetworkWorksiteZone(Base):
    __tablename__ = "network_worksite_zones"
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id", ondelete="CASCADE"), primary_key=True)
    zone_id: Mapped[str | None] = mapped_column(ForeignKey("network_zones.id", ondelete="SET NULL"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
