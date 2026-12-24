"""Isolated draft documents; legacy dossiers and issued PDFs are read-only here."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import uid, utcnow


class JavieraStudioDraft(Base):
    __tablename__ = "javiera_studio_drafts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    dossier_id: Mapped[str] = mapped_column(ForeignKey("javiera_local_dossiers.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(70), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JavieraStudioFormatRevision(Base):
    """Reusable, unapproved design revisions; no per-worker data."""
    __tablename__ = "javiera_studio_format_revisions"
    __table_args__ = (UniqueConstraint("org_id", "code", "role_scope", "activity_scope", "revision",
                                       name="uq_javiera_studio_format_revision"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(70), nullable=False)
    role_scope: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    activity_scope: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    layout: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class JavieraWorksiteSettings(Base):
    """Reusable explicitly confirmed metadata for one operational worksite."""
    __tablename__ = "javiera_worksite_settings"
    site_id: Mapped[str] = mapped_column(ForeignKey("worksites.id"), primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    principal_company: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    principal_rut: Mapped[str] = mapped_column(String(14), nullable=False, default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

