"""Isolated draft documents; legacy dossiers and issued PDFs are read-only here."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String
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
