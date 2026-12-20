"""Guided native drafts. Existing files and operational identities are not modified."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .javiera_logic import DOCUMENT_BY_CODE, normalize_cargo
from .javiera_models import JavieraTemplate
from .javiera_studio import Content, catalog, import_reference, seed_content, status, render_draft
from .javiera_studio_models import JavieraStudioDraft
from .javiera_v166_models import JavieraLocalCompany, JavieraLocalDossier, JavieraLocalPerson
from .models import AuditEvent, User, utcnow
from .ops_models import Worksite
from .security import administrator

router = APIRouter(prefix="/api/v1/javiera/studio", tags=["Javiera centro nativo"])


def owned(db, cls, ident, user):
    row = db.scalar(select(cls).where(cls.id == ident, cls.org_id == user.org_id))
    if row is None:
        raise HTTPException(404, "Registro no encontrado")
    return row


def snapshot(db, user, dossier, code):
    company = owned(db, JavieraLocalCompany, dossier.company_id, user)
    person = owned(db, JavieraLocalPerson, dossier.person_id, user) if dossier.person_id else None
    site = owned(db, Worksite, dossier.site_id, user)
    data = dict(dossier.shared or {})
    specific = (dossier.document_data or {}).get(code) or {}
    for key, value in specific.items():
        if key in {"contract", "extra", "event"} and isinstance(value, dict):
            old = data.get(key)
            data[key] = {**(old if isinstance(old, dict) else {}), **value}
        elif key in {"role", "employment_type"}:
            data[key] = value
    data["employer"] = {"name": company.name, "rut": company.rut or ""}
    data["worker"] = {"name": person.name, "rut": person.rut or ""} if person else {}
    data["site"] = {"name": site.name}
    data["extra"] = {**(company.details or {}), **(person.details or {} if person else {}),
                     **(data.get("extra") if isinstance(data.get("extra"), dict) else {})}
    if dossier.parent_name:
        data["extra"]["principal_company"] = dossier.parent_name
    return data


def serialize(row):
    content = Content.model_validate(row.content)
    return {"id": row.id, "code": row.code, "revision": row.revision, "content": row.content,
            "provenance": row.provenance, "status": status(row.code, content)}


class CreateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    activity: str = Field(default="", max_length=180)
    include_reference: bool = False


class UpdateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    content: Content


@router.get("/catalog")
def get_catalog(user: User = Depends(administrator)):
    return catalog()


@router.get("/dossiers/{ident}/drafts")
def get_drafts(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    owned(db, JavieraLocalDossier, ident, user)
    rows = db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == ident
    ).order_by(JavieraStudioDraft.updated_at.desc()).limit(100)).all()
    return [serialize(row) for row in rows]


@router.post("/dossiers/{ident}/drafts")
def create(ident: str, payload: CreateDraft, user: User = Depends(administrator), db: Session = Depends(get_db)):
    if payload.code not in DOCUMENT_BY_CODE:
        raise HTTPException(422, "Tipo documental desconocido")
    dossier = owned(db, JavieraLocalDossier, ident, user)
    if payload.code == "sworn_declaration" and dossier.person_id:
        raise HTTPException(422, "La declaración de empresa sin trabajador exige un expediente de empresa separado")
    if payload.code != "sworn_declaration" and not dossier.person_id:
        raise HTTPException(422, "Selecciona un expediente individual para este documento")
    data = snapshot(db, user, dossier, payload.code)
    template = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == payload.code,
        JavieraTemplate.published_version > 0))
    source = template.body if template else ""
    try:
        content = seed_content(payload.code, data, source or "", activity=payload.activity)
        provenance = {"dossier_revision": dossier.revision, "historical_template_revision":
                      template.published_version if template else None, "reference": None}
        if payload.include_reference and payload.code in {"irl", "pts"}:
            path = Path(__file__).parent/"data"/"javiera_25_cargos_related_matrices.json"
            ref = json.loads(path.read_text(encoding="utf-8"))
            extra = import_reference(payload.code, str(data.get("role") or ""), ref)
            if extra:
                content = Content.model_validate({**content.model_dump(), "blocks":
                    [b.model_dump() for b in [*content.blocks, *extra]]})
                provenance["reference"] = {"role": normalize_cargo(str(data.get("role") or "")),
                    "sha256": ref.get("source_sha256"), "status": "REFERENCE_PENDING_REVIEW",
                    "imported_sections": len(extra)}
    except (ValueError, OSError) as exc:
        raise HTTPException(422, "No se pudo preparar el contenido de origen; revisa la extensión y fuente.") from exc
    row = JavieraStudioDraft(org_id=user.org_id, dossier_id=dossier.id, code=payload.code,
                            content=content.model_dump(), provenance=provenance, updated_by=user.id)
    db.add(row)
    db.flush()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.created", resource_id=row.id))
    db.commit()
    return serialize(row)


@router.put("/drafts/{ident}")
def save(ident: str, payload: UpdateDraft, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.id == ident, JavieraStudioDraft.org_id == user.org_id
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Borrador no encontrado")
    if row.revision != payload.expected_revision:
        raise HTTPException(409, "El borrador cambió. Recarga antes de guardar.")
    row.content = payload.content.model_dump()
    row.revision += 1
    row.updated_by, row.updated_at = user.id, utcnow()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.saved", resource_id=row.id))
    db.commit()
    return serialize(row)


@router.get("/drafts/{ident}/pdf")
def pdf(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = owned(db, JavieraStudioDraft, ident, user)
    try:
        raw = render_draft(row.code, Content.model_validate(row.content))
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, "No se pudo paginar el borrador; revisa la extensión y las tablas.") from exc
    return Response(content=raw, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'inline; filename="JAVIERA-borrador.pdf"'})
