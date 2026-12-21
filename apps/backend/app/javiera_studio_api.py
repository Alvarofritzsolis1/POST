"""Guided native drafts. Existing files and operational identities are not modified."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .db import get_db
from .javiera_logic import DOCUMENT_BY_CODE, normalize_cargo
from .javiera_models import JavieraTemplate
from .javiera_studio import (
    Content, catalog, import_reference, reference_warnings, render_draft, required_fields,
    seed_content, status, studio_role,
)
from .javiera_studio_models import JavieraStudioDraft, JavieraStudioFormatRevision
from .javiera_studio_sources import reference_source
from .javiera_studio_catalog import catalog_reference, reference_row_provenance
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


def source_conflict(provenance, content):
    """A draft must never silently switch the source of its preventive content."""
    reference = provenance.get("reference") or {}
    design = provenance.get("format") or {}
    role = studio_role(content.values.get("role", ""))
    for source in (reference, design):
        if source.get("role") and studio_role(source["role"]) != role:
            return "El cargo difiere de las referencias o del diseño. Crea otro borrador con el cargo correcto."
    activity = content.values.get("extra.activity", "").strip().casefold()
    if design.get("activity") and design["activity"].strip().casefold() != activity:
        return "La actividad difiere del diseño. Crea otro PTS para esa actividad."
    return None


def serialize(row):
    content = Content.model_validate(row.content)
    result = status(row.code, content)
    result["errors"].extend(row.provenance.get("reference_warnings", []))
    conflict = source_conflict(row.provenance, content)
    if conflict:
        result["errors"].append(conflict)
    return {"id": row.id, "code": row.code, "revision": row.revision, "content": row.content,
            "provenance": row.provenance, "status": result}


class CreateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    activity: str = Field(default="", max_length=180)
    include_reference: bool = False


class UpdateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    content: Content


def scope(code, role, activity):
    if code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Tipo documental desconocido")
    role = normalize_cargo(role) if code in {"irl", "pts"} else ""
    activity = activity.strip().casefold() if code == "pts" else ""
    if activity and not role:
        raise HTTPException(422, "Indica el cargo para configurar una actividad")
    if len(role) > 160 or len(activity) > 180:
        raise HTTPException(422, "Cargo o actividad demasiado extensos")
    return role, activity


def latest_format(db, user, code, role, activity):
    return db.scalar(select(JavieraStudioFormatRevision).where(
        JavieraStudioFormatRevision.org_id == user.org_id,
        JavieraStudioFormatRevision.code == code,
        JavieraStudioFormatRevision.role_scope == role,
        JavieraStudioFormatRevision.activity_scope == activity,
    ).order_by(JavieraStudioFormatRevision.revision.desc()).limit(1))


def format_response(code, role, activity, row):
    if row:
        return {"code": code, "role": role, "activity": activity,
                "revision": row.revision, "content": row.layout, "requires_review": True}
    default = seed_content(code, {}).model_dump()
    default["values"] = {}
    return {"code": code, "role": role, "activity": activity,
            "revision": 0, "content": default, "requires_review": True}


class FormatUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(default="", max_length=160)
    activity: str = Field(default="", max_length=180)
    expected_revision: int = Field(ge=0)
    content: Content


@router.get("/formats/{code}")
def get_format(code: str, role: str = "", activity: str = "",
               user: User = Depends(administrator), db: Session = Depends(get_db)):
    role, activity = scope(code, role, activity)
    return format_response(code, role, activity, latest_format(db, user, code, role, activity))


@router.put("/formats/{code}")
def save_format(code: str, payload: FormatUpdate, user: User = Depends(administrator),
                db: Session = Depends(get_db)):
    role, activity = scope(code, payload.role, payload.activity)
    if code == "induction":
        raise HTTPException(409, "La inducción de contratistas conserva el formato original. Su diseño nativo requiere validación visual.")
    if payload.content.values:
        raise HTTPException(422, "No se permiten datos de trabajadores o empresas en los formatos reutilizables")
    if not payload.content.title.strip() or any(not field.label.strip() for field in payload.content.extra_fields):
        raise HTTPException(422, "Completa el título y los nombres de los datos adicionales.")
    previous = latest_format(db, user, code, role, activity)
    revision = previous.revision if previous else 0
    if revision != payload.expected_revision:
        raise HTTPException(409, "El formato cambió. Recarga la última revisión.")
    row = JavieraStudioFormatRevision(org_id=user.org_id, code=code, role_scope=role,
        activity_scope=activity, revision=revision+1, layout=payload.content.model_dump(), created_by=user.id)
    db.add(row)
    try:
        db.flush()
        db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.format_revision", resource_id=row.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Otro usuario guardó una revisión del formato; recarga.") from exc
    return format_response(code, role, activity, row)


@router.get("/catalog")
def get_catalog(user: User = Depends(administrator)):
    return catalog()


@router.get("/dossiers/{ident}/drafts")
def get_drafts(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db),
               offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100)):
    owned(db, JavieraLocalDossier, ident, user)
    rows = db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == ident
    ).order_by(JavieraStudioDraft.updated_at.desc(), JavieraStudioDraft.id.desc())
      .offset(offset).limit(limit)).all()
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
    try:
        provenance = {"dossier_revision": dossier.revision, "format": None, "historical_template_revision":
                      None, "reference": None}
        base_role = str(data.get("role") or "")
        role, act = scope(payload.code, base_role, payload.activity if normalize_cargo(base_role) else "")
        format_row = None
        # Preserve existing format keys. Prefer an exact match before using a
        # canonical alias, and an activity-specific format before a generic one.
        alias = studio_role(role)
        if payload.code != "induction":
            for candidate_role, candidate_act in dict.fromkeys([
                (role, act), (alias, act), (role, ""), (alias, ""), ("", "")
            ]):
                format_row = latest_format(db, user, payload.code, candidate_role, candidate_act)
                if format_row:
                    break
        if format_row:
            # The design replaces the historical body, so do not read or
            # validate that unused body against native content limits.
            seeded = seed_content(payload.code, data, activity=payload.activity)
            layout = Content.model_validate(format_row.layout)
            content = Content.model_validate({**layout.model_dump(), "values": seeded.values})
            provenance["format"] = {"revision": format_row.revision, "role": format_row.role_scope,
                                    "activity": format_row.activity_scope}
        else:
            template = db.scalar(select(JavieraTemplate).where(
                JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == payload.code,
                JavieraTemplate.published_version > 0))
            source = template.body if template else ""
            content = seed_content(payload.code, data, source or "", activity=payload.activity)
            provenance["historical_template_revision"] = template.published_version if template else None
        if payload.include_reference and payload.code in {"irl", "pts"}:
            ref = reference_source(db, user.org_id, payload.code, catalog_reference())
            extra = import_reference(payload.code, base_role, ref)
            warnings = reference_warnings(payload.code, base_role, ref)
            if not extra and not warnings:
                warnings = ["No se encontraron referencias para este cargo. Verifica el cargo y prepara otro borrador."]
            provenance["reference_warnings"] = warnings
            if extra:
                content = Content.model_validate({**content.model_dump(), "blocks":
                    [b.model_dump() for b in [*content.blocks, *extra]]})
            evidence = reference_row_provenance(payload.code, base_role, ref)
            if extra or evidence:
                provenance["reference"] = {"role": studio_role(base_role), "revision": ref.get("revision"),
                    "sha256": ref.get("source_sha256"), "status": "REFERENCE_PENDING_REVIEW",
                    "imported_sections": len(extra), "source_rows": evidence,
                    "catalog_sha256": ref.get("catalog_sha256")}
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
    conflict = source_conflict(row.provenance, payload.content)
    if conflict:
        raise HTTPException(409, conflict)
    if any(not field.label.strip() for field in payload.content.extra_fields):
        raise HTTPException(422, "Completa los nombres de los datos adicionales.")
    allowed = set(required_fields(row.code)) | {field.key for field in payload.content.extra_fields}
    if payload.content.values.keys() - allowed:
        raise HTTPException(422, "Hay datos que no pertenecen a este documento. Recarga el borrador.")
    if row.code == "induction":
        before = Content.model_validate(row.content).model_dump(exclude={"values"})
        after = payload.content.model_dump(exclude={"values"})
        if before != after:
            raise HTTPException(409, "La diagramación de inducción está protegida hasta migrar el original fielmente.")
    row.content = payload.content.model_dump()
    row.revision += 1
    row.updated_by, row.updated_at = user.id, utcnow()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.saved", resource_id=row.id))
    db.commit()
    return serialize(row)


@router.get("/drafts/{ident}/pdf")
def pdf(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db),
        expected_revision: int | None = Query(None, ge=1)):
    row = owned(db, JavieraStudioDraft, ident, user)
    if expected_revision is not None and row.revision != expected_revision:
        raise HTTPException(409, "El borrador cambió antes de previsualizar. Recarga la última revisión.")
    if row.code == "induction":
        raise HTTPException(409, "La inducción permanece en el generador original hasta validar la fidelidad de impresión.")
    try:
        content = Content.model_validate(row.content)
        conflict = source_conflict(row.provenance, content)
        if conflict:
            raise HTTPException(409, conflict)
        raw = render_draft(row.code, content)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, "No se pudo paginar el borrador; revisa la extensión y las tablas.") from exc
    return Response(content=raw, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'inline; filename="JAVIERA-borrador.pdf"'})
