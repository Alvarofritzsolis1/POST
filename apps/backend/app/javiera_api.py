"""Proyecto JAVIERA v16 — APIs privadas para expedientes, editor y PDF.

No existe publicación automática de cláusulas, matrices, acuses o firmas.
Toda salida definitiva requiere plantilla y matriz aprobadas por otro admin.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

import fitz
from openpyxl import load_workbook
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .javiera_layout_api import latest_layout, make_pdf
from .javiera_models import JavieraExcelLayout
from .javiera_review import require_signoff, specialty_for_code
from .javiera_logic import (DOCUMENTS, DOCUMENT_BY_CODE, LAYOUT_REQUIRED,
                            check_template_fields, eligibility, normalize_cargo, render_tokens)
from .javiera_models import (JavieraDossier, JavieraHistory, JavieraIssue,
                             JavieraMatrix, JavieraRevision, JavieraTemplate)
from .javiera_matrices import latest_approved_matrix, next_matrix_revision
from .models import AuditEvent, User, utcnow
from .ops_models import Contractor, ContractorWorksite, Worker, WorkerAssignment, Worksite
from .security import administrator
from .javiera_workbook_api import active_workbook, unarchived, raw_for, root_for, head_for, original_for
from .javiera_workbook import cached_pdf, roles as workbook_roles, resolve_workbook_role, audit_preventive_master, IRL_PDF_ENGINE_REVISION
from .javiera_excel import LayoutError
from .javiera_workbook_models import JavieraArchive
from .rut_format import format_rut

router = APIRouter(prefix="/api/v1/javiera", tags=["Proyecto JAVIERA"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DossierInput(Strict):
    site_id: str
    employer_id: str
    worker_id: str | None = None
    parent_id: str | None = None
    relationship: str = Field(pattern="^(contractor|subcontractor)$")
    data: dict = Field(default_factory=dict)
    expected_revision: int | None = None


class Evaluation(Strict):
    data: dict = Field(default_factory=dict)
    dossier_id: str | None = None
    data_revision: int = 0


class Action(Strict):
    dossier_id: str
    code: str
    reissue_reason: str | None = Field(default=None, max_length=600)
    expected_preview_fingerprint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class PilotMatrixPrint(Strict):
    confirmed_content: bool = False


class BatchIssue(Strict):
    dossier_id: str
    codes: list[str] = Field(min_length=1, max_length=10)
    expected_preview_fingerprints: dict[str, str] = Field(default_factory=dict)


class IssueArchive(Strict):
    issue_ids: list[str] = Field(min_length=1, max_length=200)


class TemplateChange(Strict):
    title: str = Field(min_length=3, max_length=180)
    area: str = Field(min_length=3, max_length=65)
    body: str = Field(min_length=20, max_length=35000)
    fields: list[str] = Field(min_length=1, max_length=70)
    rule: dict = Field(default_factory=dict)
    layout: dict = Field(default_factory=dict)
    reason: str = Field(min_length=6, max_length=500)


class MatrixChange(Strict):
    kind: str = Field(pattern="^(PTS|IRL|PUESTOS|PERFILES|SUSTANCIAS)$")
    cargo: str = Field(min_length=2, max_length=160)
    sections: list[str] = Field(min_length=1, max_length=1500)
    source: str = Field(default="", max_length=180)


class HistoryReview(Strict):
    verified: bool
    reason: str = Field(min_length=6, max_length=300)


def audit(db: Session, user: User, action: str, resource: str):
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                      action=action, resource_id=resource))


def by_org(db: Session, cls, ident: str, org: str):
    result = db.get(cls, ident)
    if result is None or result.org_id != org:
        raise HTTPException(404, "Registro no encontrado")
    return result


def dossier(db, user, ident):
    if db.scalar(select(JavieraArchive.id).where(JavieraArchive.org_id == user.org_id,
            JavieraArchive.kind == "dossier", JavieraArchive.resource_id == ident)):
        raise HTTPException(409, "Expediente archivado en el reinicio; disponible mediante restauración")
    return by_org(db, JavieraDossier, ident, user.org_id)


def template_data(db, org):
    rows = db.scalars(select(JavieraTemplate).where(JavieraTemplate.org_id == org)).all()
    result = {}
    # Una consulta para los últimos borradores; se evitan consultas N+1 cada vez
    # que el usuario cambia un campo o pide evaluar la disponibilidad de PDFs.
    drafts = db.scalars(select(JavieraRevision).where(
        JavieraRevision.org_id == org, JavieraRevision.state == "draft",
        JavieraRevision.template_id.in_([row.id for row in rows])
    ).order_by(JavieraRevision.revision.desc())).all() if rows else []
    newest_draft = {}
    for draft in drafts:
        newest_draft.setdefault(draft.template_id, draft)
    for row in rows:
        draft = newest_draft.get(row.id)
        result[row.code] = {"area": row.area, "title": row.title, "fields": row.fields,
            "rule": row.rule, "published_version": row.published_version,
            "has_body": bool(row.body or (draft and draft.contents.get("body")))}
    from .javiera_logic import DOCUMENT_BY_CODE
    layout_rows = db.scalars(select(JavieraExcelLayout).where(
        JavieraExcelLayout.org_id == org,
        JavieraExcelLayout.state == "approved"
    ).order_by(JavieraExcelLayout.revision.asc())).all()
    for layout in layout_rows:
        entry = DOCUMENT_BY_CODE.get(layout.code)
        if entry:
            current = result.get(layout.code, {})
            result[layout.code] = {
                "title": current.get("title", entry[2]),
                "area": current.get("area", entry[1]),
                "fields": list(dict.fromkeys([
                    *current.get("fields", entry[4]), *LAYOUT_REQUIRED.get(layout.code, [])
                ])),
                "published_version": layout.revision,
                "has_body": True,
                "rule": current.get("rule", {}),
                "excel_source": True,
            }
    current_workbook = active_workbook(db, org)
    head = head_for(db, org)
    if head and head.legacy_disabled:
        result = {}
    if current_workbook:
        for code, area, title, _, fields in DOCUMENTS:
            published = active_workbook(db, org, published=True, code=code)
            if published or not result.get(code, {}).get("published_version"):
                result[code] = {"title": title, "area": area,
                    "fields": list(dict.fromkeys([*fields, *LAYOUT_REQUIRED.get(code, []),
                        "employer.name", "employer.rut", "site.name",
                        *(["role"] if code == "labor_contract" else []),
                        *(["extra.employer_address"] if code == "pts" else [])])),
                    "has_body": True, "published_version": published.revision if published else 0,
                    "workbook_source": True, "excel_source": False, "rule": {}}
    return result


def resolve_data(db: Session, user: User, record: DossierInput) -> dict:
    if len(json.dumps(record.data, ensure_ascii=False)) > 24000:
        raise HTTPException(413, "Ficha demasiado extensa")
    site = by_org(db, Worksite, record.site_id, user.org_id)
    employer = by_org(db, Contractor, record.employer_id, user.org_id)
    if not db.scalar(select(ContractorWorksite.id).where(
        ContractorWorksite.org_id == user.org_id,
        ContractorWorksite.worksite_id == site.id,
        ContractorWorksite.contractor_id == employer.id)):
        raise HTTPException(422, "El empleador no está vinculado con la obra")
    if record.parent_id:
        parent = by_org(db, Contractor, record.parent_id, user.org_id)
        if parent.id == employer.id:
            raise HTTPException(422, "El contratista principal debe ser diferente")
        if not db.scalar(select(ContractorWorksite.id).where(
            ContractorWorksite.org_id == user.org_id,
            ContractorWorksite.worksite_id == site.id,
            ContractorWorksite.contractor_id == parent.id
        )):
            raise HTTPException(422, "El contratista principal no está vinculado a esta obra")
        if record.relationship != "subcontractor":
            raise HTTPException(422, "Indica el tipo Subcontratos")
    elif record.relationship == "subcontractor":
        raise HTTPException(422, "Indica el contratista principal")
    worker = None
    if record.worker_id:
        worker = by_org(db, Worker, record.worker_id, user.org_id)
        assigned = db.scalar(select(WorkerAssignment.id).where(
            WorkerAssignment.org_id == user.org_id,
            WorkerAssignment.worker_id == worker.id,
            WorkerAssignment.contractor_id == employer.id,
            WorkerAssignment.worksite_id == site.id))
        if not assigned:
            raise HTTPException(422, "Trabajador sin vínculo con el empleador en esta obra")
    data = json.loads(json.dumps(record.data, ensure_ascii=False))
    data["employer"] = {"name": employer.name, "rut": employer.rut or ""}
    data["site"] = {"name": site.name}
    data["worker"] = {"name": worker.name, "rut": worker.rut or ""} if worker else {"name": "", "rut": ""}
    return data


def evaluated(db: Session, user: User, data: dict, dossier_id: str | None,
              ignore_history: bool = False):
    templates = template_data(db, user.org_id)
    cargo = normalize_cargo(data.get("role"))
    matrix_rows = db.execute(select(JavieraMatrix.kind, JavieraMatrix.cargo).where(
        JavieraMatrix.org_id == user.org_id, JavieraMatrix.status == "approved")).all()
    approved = {kind + ":" + normalize_cargo(matrix_cargo) for kind, matrix_cargo in matrix_rows}
    # IRL, PTS y Recepción PTS suelen apuntar al mismo Excel publicado:
    # leer y analizar sus matrices una sola vez por solicitud, no tres.
    workbook_role_index = {}
    for code in ("irl", "pts", "pts_receipt"):
        master = active_workbook(db, user.org_id, published=True, code=code)
        if master:
            if master.sha256 not in workbook_role_index:
                workbook_role_index[master.sha256] = workbook_roles(raw_for(master))
            index = workbook_role_index[master.sha256]
            kind = "IRL" if code == "irl" else "PTS"
            approved = {key for key in approved if not key.startswith(kind + ":")}
            try:
                resolve_workbook_role(index, str(data.get("role") or ""), kind)
            except LayoutError:
                pass
            else:
                # The workbook must already be published. Matching a source
                # name must never approve an unpublished preventive matrix.
                approved.add(kind + ":" + cargo)
    existing, history = set(), set()
    if dossier_id and not ignore_history:
        record = dossier(db, user, dossier_id)
        issues = db.scalars(select(JavieraIssue).where(
            JavieraIssue.org_id == user.org_id,
            JavieraIssue.dossier_id == dossier_id)).all()
        for item in issues:
            current = templates.get(item.code) or {}
            current_version = current.get("published_version", 0)
            current_source = "workbook" if current.get("workbook_source") else "excel" if current.get("excel_source") else "structured"
            saved_source = item.snapshot.get("source", "structured")
            same_source = (item.dossier_revision == record.revision and
                item.template_revision == current_version and
                saved_source == current_source)
            stored_fingerprint = item.snapshot.get("source_fingerprint")
            if same_source and stored_fingerprint:
                current_kind, current_document = published_document_source(
                    db, user.org_id, item.code
                )
                current_fingerprint = document_source_fingerprint(
                    current_kind, current_document, record, db=db,
                    org_id=user.org_id, code=item.code
                )
                same_source = stored_fingerprint == current_fingerprint
            if same_source:
                existing.add(item.code)
            else:
                history.add(item.code)
        history.update(db.scalars(select(JavieraHistory.code).where(
            JavieraHistory.org_id == user.org_id,
            JavieraHistory.dossier_id == dossier_id)).all())
    results = eligibility(data, templates, approved, existing, history)
    # Template availability is automatic. Data quality is evaluated for the
    # requested specialty only, so a defect in CARPINTERO never blocks ALBAÑIL.
    preventive_audits = {}
    for code in ("irl", "pts", "pts_receipt"):
        master = active_workbook(db, user.org_id, published=True, code=code)
        if not master:
            continue
        if master.sha256 not in preventive_audits:
            preventive_audits[master.sha256] = audit_preventive_master(raw_for(master))
        scope = "IRL" if code == "irl" else "PTS"
        faults = [entry for entry in preventive_audits[master.sha256]["findings"]
                  if entry["severity"] == "error" and entry["scope"] == scope
                  and normalize_cargo(entry["role"]) == cargo]
        row = next((item for item in results if item["code"] == code), None)
        if row and faults and row["applicability"] == "aplica":
            positions = ", ".join(
                entry["matrix"] + "!" + entry["cell"] for entry in faults[:5]
            )
            row.update(
                status="FALTAN_DATOS", can_issue=False, can_preview=False,
                reason="Completa la información del cargo en " + positions,
            )
    # Una declaración de ausencia de trabajadores no puede inferirse de una
    # ficha individual vacía: revisar también las asignaciones de la empresa.
    # La presencia de trabajadores activos es bloqueo conservador; para
    # períodos históricos se debe aportar evidencia y revisión especializada.
    if dossier_id:
        record = dossier(db, user, dossier_id)
        if record.employer_id and record.site_id:
            associated = db.scalar(select(WorkerAssignment.id).where(
                WorkerAssignment.org_id == user.org_id,
                WorkerAssignment.contractor_id == record.employer_id,
                WorkerAssignment.worksite_id == record.site_id,
                WorkerAssignment.active.is_(True)
            ).limit(1))
            if associated:
                for row in results:
                    if row["code"] == "sworn_declaration":
                        row["status"] = "NO_APLICA"
                        row["applicability"] = "no_aplica"
                        row["reason"] = (
                            "La empresa tiene trabajadores activos asignados a esta obra. "
                            "No se emitirá una declaración de ausencia de trabajadores "
                            "sin verificación documentada del período")
                        row["can_issue"] = False
                        row["can_preview"] = False
    return results


def pdf_for(title: str, body: str, draft: bool, layout: dict | None = None) -> bytes:
    """Genera PDF A4 sin HTML, JS o plantillas ejecutables.

    Opciones de composición válidas y acotadas; la vista previa nunca equivale
    a firma, validación legal ni capacitación.
    """
    layout = layout or {}
    def integer(key, default, low, high):
        try:
            n = int(layout.get(key, default))
        except (TypeError, ValueError):
            n = default
        return max(low, min(high, n))

    margin = integer("margin", 45, 30, 75)
    font_size = integer("font_size", 10, 9, 12)
    top = integer("top", 55, 35, 110)
    heading = str(layout.get("header", "GALANT · PROYECTO JAVIERA"))[:120]
    footer = str(layout.get("footer", "Documento generado por GALANT"))[:130]
    max_width = 595 - 2 * margin
    doc = fitz.open()

    def new_page():
        page = doc.new_page(width=595, height=842)
        page.insert_text((margin, 28), heading, fontsize=9, fontname="helv",
                         color=(0.15, 0.3, 0.5))
        if footer:
            page.insert_text((margin, 819), footer, fontsize=8, fontname="helv",
                             color=(0.35, 0.39, 0.44))
        return page, top

    page, y = new_page()
    if draft:
        page.insert_text((margin, y), "VISTA PREVIA - NO VALIDO PARA FIRMA NI ENTREGA",
                         fontsize=9, color=(0.75, 0.2, 0.2))
        y += 30
    for paragraph in [title, "", *body.splitlines()]:
        line = ""
        parts = []
        for word in paragraph.split():
            candidate = (line + " " + word).strip()
            if fitz.get_text_length(candidate, fontname="helv", fontsize=font_size) > max_width and line:
                parts.append(line)
                line = word
            else:
                line = candidate
        parts.append(line or " ")
        for part in parts:
            if y > 788:
                page, y = new_page()
            page.insert_text((margin, y), part[:500], fontsize=font_size,
                             fontname="helv")
            y += font_size + 7
    raw = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return raw


@router.get("/epp/catalog")
def get_epp_catalog(user: User = Depends(administrator)):
    """Lista real de las ocho filas D12:D19 de la plantilla original."""
    from .javiera_epp import epp_catalog
    return epp_catalog()


@router.get("/catalog")
def catalog(user: User = Depends(administrator), db: Session = Depends(get_db)):
    configured = template_data(db, user.org_id)
    return [{"code": code, "area": configured.get(code, {}).get("area", area),
             "title": configured.get(code, {}).get("title", title),
             "required_fields": list(dict.fromkeys([*configured.get(code, {}).get("fields", fields), *LAYOUT_REQUIRED.get(code, [])])),
             "published_version": configured.get(code, {}).get("published_version", 0)}
            for code, area, title, _, fields in DOCUMENTS]


@router.get("/roles")
def available_roles(user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Cargos del Excel/matrices, con normalización explícita y sin coincidencia difusa."""
    from .javiera_logic import CARGO_ALIASES
    rows = db.execute(select(JavieraMatrix.cargo).where(
        JavieraMatrix.org_id == user.org_id,
        JavieraMatrix.kind.in_(["PTS", "IRL"])
    ).limit(450)).all()
    canonical = {normalize_cargo(row[0]) for row in rows if row[0]}
    canonical.update(CARGO_ALIASES.values())
    return {"roles": sorted(canonical), "aliases": CARGO_ALIASES,
            "matrix_roles": sorted({normalize_cargo(row[0]) for row in rows if row[0]})}


@router.get("/sources")
def sources(site_id: str = "", contractor_id: str = "",
            user: User = Depends(administrator), db: Session = Depends(get_db)):
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id)
                       .order_by(Worksite.name).limit(100)).all()
    company_query = select(ContractorWorksite, Contractor).join(
        Contractor, ContractorWorksite.contractor_id == Contractor.id).where(
        ContractorWorksite.org_id == user.org_id)
    if site_id:
        by_org(db, Worksite, site_id, user.org_id)
        company_query = company_query.where(ContractorWorksite.worksite_id == site_id)
    companies = db.execute(company_query.limit(500)).all()
    from .platform_models import ContractorDetails
    from .control_models import ContractRegister
    details = {row.contractor_id: row.values for row in db.scalars(select(ContractorDetails).where(
        ContractorDetails.contractor_id.in_([c.id for _, c in companies])))}
    def defaults(company_id, worksite_id):
        raw = details.get(company_id) or {}
        scoped = (raw.get("worksites") or {}).get(worksite_id) or {}
        fields = {**raw, **scoped}
        mapping = {"legal_representative":"representative_name", "legal_representative_rut":"representative_rut",
                   "phone":"employer_phone", "email":"employer_email", "address":"employer_address",
                   "city":"employer_city", "commune":"employer_commune", "specialty":"specialty"}
        return {dest: (format_rut(fields[key]) if dest.endswith("_rut") else str(fields[key]))
                for key,dest in mapping.items() if fields.get(key) and isinstance(fields[key], (str,int,float))}
    workers = []
    if site_id and contractor_id:
        by_org(db, Contractor, contractor_id, user.org_id)
        assignments = db.execute(select(WorkerAssignment, Worker).join(
            Worker, WorkerAssignment.worker_id == Worker.id).where(
            WorkerAssignment.org_id == user.org_id, WorkerAssignment.worksite_id == site_id,
            WorkerAssignment.contractor_id == contractor_id).limit(500)).all()
        contracts = db.scalars(select(ContractRegister).where(ContractRegister.org_id == user.org_id,
            ContractRegister.worker_assignment_id.in_([a.id for a,_ in assignments]),
            ContractRegister.status == "active").order_by(ContractRegister.updated_at.desc())).all()
        registered = {}
        for contract in contracts: registered.setdefault(contract.worker_assignment_id, contract)
        workers = [{"id": w.id, "association_id": a.id, "name": w.name, "rut": format_rut(w.rut),
                    "active": a.active, "contract": {
                        "start": registered[a.id].start_date.isoformat(),
                        "end": registered[a.id].end_date.isoformat() if registered[a.id].end_date else ""
                    } if a.id in registered else {}} for a, w in assignments]
    return {"sites": [{"id": s.id, "name": s.name} for s in sites],
            "contractors": [{"id": c.id, "association_id": a.id, "site_id": a.worksite_id,
                             "name": c.name, "rut": format_rut(c.rut), "nature": c.nature,
                             "defaults": defaults(c.id,a.worksite_id)}
                            for a, c in companies],
            "workers": workers}


@router.post("/dossiers")
def save_dossier(payload: DossierInput,
                 user: User = Depends(administrator), db: Session = Depends(get_db)):
    data = resolve_data(db, user, payload)
    record = None
    dossier_id = payload.data.get("_dossier_id")
    if dossier_id:
        record = dossier(db, user, dossier_id)
        if payload.expected_revision != record.revision:
            raise HTTPException(409, "Otro usuario modificó la ficha. Recarga antes de guardar")
        if (record.site_id, record.employer_id, record.worker_id, record.parent_id,
                record.relationship) != (payload.site_id, payload.employer_id,
                    payload.worker_id, payload.parent_id, payload.relationship):
            raise HTTPException(409, "El expediente pertenece a otra empresa, obra o trabajador. Guarda una ficha nueva para conservar su historial")
    data.pop("_dossier_id", None)
    values = {"site_id":payload.site_id, "employer_id":payload.employer_id,
              "worker_id":payload.worker_id, "parent_id":payload.parent_id,
              "relationship":payload.relationship, "data":data,
              "updated_at":utcnow(), "updated_by":user.id}
    if record is None:
        record = JavieraDossier(org_id=user.org_id, revision=1, **values)
        db.add(record); db.flush()
        ident, revision = record.id, 1
    else:
        ident, revision = record.id, record.revision + 1
        changed = db.execute(update(JavieraDossier).where(
            JavieraDossier.id == ident, JavieraDossier.org_id == user.org_id,
            JavieraDossier.revision == payload.expected_revision
        ).values(**values, revision=revision), execution_options={"synchronize_session":False})
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "Otro usuario modificó la ficha. Conserva tus cambios y recarga antes de guardar")
    audit(db, user, "javiera.dossier_saved", ident)
    db.commit()
    return {"id": ident, "revision": revision, "data": data}


@router.get("/dossiers")
def list_dossiers(site_id: str = "", employer_id: str = "", user: User = Depends(administrator),
                  db: Session = Depends(get_db)):
    query = select(JavieraDossier).where(JavieraDossier.org_id == user.org_id,
                                        unarchived(JavieraDossier, user.org_id, "dossier"))
    if site_id:
        by_org(db, Worksite, site_id, user.org_id)
        query = query.where(JavieraDossier.site_id == site_id)
    if employer_id:
        by_org(db, Contractor, employer_id, user.org_id)
        query = query.where(JavieraDossier.employer_id == employer_id)
    rows = db.scalars(query.order_by(JavieraDossier.updated_at.desc()).limit(120)).all()
    return [{"id": r.id, "site_id": r.site_id, "employer_id": r.employer_id,
             "worker_id": r.worker_id, "relationship": r.relationship,
             "revision": r.revision, "worker_name": (r.data.get("worker") or {}).get("name", ""),
             "employer_name": (r.data.get("employer") or {}).get("name", ""),
             "updated_at": r.updated_at.isoformat()} for r in rows]


@router.get("/dossiers/{dossier_id}")
def get_dossier(dossier_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = dossier(db, user, dossier_id)
    issues = db.scalars(select(JavieraIssue).where(
        JavieraIssue.org_id == user.org_id, JavieraIssue.dossier_id == row.id).order_by(
        JavieraIssue.issued_at.desc()).limit(100)).all()
    historical = db.scalars(select(JavieraHistory).where(
        JavieraHistory.org_id == user.org_id, JavieraHistory.dossier_id == row.id).limit(100)).all()
    return {"id": row.id, "revision": row.revision, "data": row.data,
            "site_id": row.site_id, "employer_id": row.employer_id,
            "parent_id": row.parent_id, "worker_id": row.worker_id,
            "relationship": row.relationship,
            "issues": [{"id": d.id, "code": d.code, "at": d.issued_at.isoformat(),
                        "sha256": d.sha256, "version": d.template_revision,
                        "evidence": "no_presentada"} for d in issues],
            "historical": [{"id": h.id, "code": h.code, "state": h.evidence_state,
                            "comment": h.comment} for h in historical]}


@router.post("/eligibility/evaluate")
def evaluate(payload: Evaluation, user: User = Depends(administrator), db: Session = Depends(get_db)):
    if len(json.dumps(payload.data, ensure_ascii=False)) > 24000:
        raise HTTPException(413, "Ficha demasiado extensa")
    stored = dossier(db, user, payload.dossier_id) if payload.dossier_id else None
    # Si el cliente envía datos transitorios, se calculan los cambios en vivo.
    # Si solo envía el ID, se evalúa la última versión efectivamente guardada.
    data = payload.data if payload.data else (stored.data if stored else {})
    return {"data_revision": payload.data_revision,
            "documents": evaluated(db, user, data, payload.dossier_id)}


@router.post("/eligibility/preflight")
def preflight_documents(payload: BatchIssue, user: User = Depends(administrator),
                        db: Session = Depends(get_db)):
    """Comprobar la salida REAL antes de ofrecer el botón PDF.

    Se usa el mismo motor, revisión publicada y caché que /issue.
    No registra una emisión ni altera los expedientes/plantillas aprobados.
    """
    record = dossier(db, user, payload.dossier_id)
    codes = list(dict.fromkeys(payload.codes))
    if len(codes) != len(payload.codes) or any(code not in DOCUMENT_BY_CODE for code in codes):
        raise HTTPException(422, "Selección de documentos inválida")
    from .javiera_excel import LayoutError
    candidates = {row["code"]: row for row in evaluated(db, user, record.data, record.id)}
    report = []
    for code in codes:
        row = dict(candidates[code])
        if not row["can_issue"]:
            report.append(row)
            continue
        kind, source = published_document_source(db, user.org_id, code)
        row["preview_fingerprint"] = document_source_fingerprint(kind, source, record, db=db, org_id=user.org_id, code=code)
        try:
            if kind == "workbook":
                _, validation = cached_pdf(
                    raw_for(source), code, record.data, user.org_id,
                    root_for(user.org_id) / "pdf-cache", False,
                    reference=original_for(db, source), dossier_id=record.id,
                    template_revision=source.revision)
                row["cache_hit"] = bool(validation.get("cache_hit"))
            elif kind == "excel":
                make_pdf(db, user, source, record.data, preview=False)
            else:
                _, template, title, body = prepared(db, user, record.id, code, False)
                raw = pdf_for(title, body, False, template.layout)
                with fitz.open(stream=raw, filetype="pdf") as rendered:
                    if not rendered.page_count or not any(p.get_text().strip() for p in rendered):
                        raise HTTPException(422, "El PDF estructurado está vacío")
        except HTTPException as exc:
            detail = exc.detail
            explanation = detail if isinstance(detail, str) else str(
                detail.get("error") or detail.get("reason") or "Error en plantilla"
            ) if isinstance(detail, dict) else "Error de validación documental"
            row.update(status="BLOQUEADO_PLANTILLA", can_issue=False, can_preview=False,
                       reason=explanation)
        except LayoutError as exc:
            row.update(status="BLOQUEADO_PLANTILLA", can_issue=False, can_preview=False, reason=str(exc))
        # No emitir nunca un archivo cuya conversión no se pudo verificar.
        except Exception:
            row.update(status="ERROR_TEMPORAL", can_issue=False, can_preview=False,
                       reason="No se pudo verificar el PDF. Intenta nuevamente o consulta al administrador.")
        if not row["can_issue"]:
            row["source_cells"] = re.findall(
                r"\b(?:[A-Z]{1,3})[1-9]\d{0,5}\b", row["reason"])[:15]
        report.append(row)
    return {"dossier_revision": record.revision, "documents": report}


def published_document_source(db: Session, org_id: str, code: str):
    """Resolve one document source for preview, preflight and definitive issue.

    Draft workbook previews use the explicit administrative endpoint, never
    the regular worker-facing document preview.
    """
    master = active_workbook(db, org_id, published=True, code=code)
    if master:
        return "workbook", master
    layout = latest_layout(db, org_id, code)
    if layout:
        return "excel", layout
    template = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == org_id, JavieraTemplate.code == code))
    return "structured", template


def document_source_fingerprint(kind: str, source, record: JavieraDossier,
                                *, db=None, org_id: str | None = None,
                                code: str | None = None) -> str:
    """Pin source, dossier and current approved preventive matrix revisions."""

    if kind == "workbook":
        version = [source.id, source.sha256, source.revision]
    elif kind == "excel":
        version = [source.id, source.workbook_sha256, source.revision,
                   source.overrides]
    else:
        version = ([source.id, source.published_version, source.body,
                    source.layout] if source else ["no-template"])
    preventive_matrices = []
    if (kind != "workbook" and db is not None and org_id and
            code in {"irl", "pts", "pts_receipt"}):
        role = normalize_cargo(record.data.get("role"))
        kinds = ("IRL", "PERFILES", "PUESTOS", "SUSTANCIAS") if code == "irl" else ("PTS",)
        for matrix_kind in kinds:
            matrix = latest_approved_matrix(db, org_id, matrix_kind, role)
            preventive_matrices.append([
                matrix_kind, matrix.id, matrix.revision,
                matrix.sections, matrix.created_at
            ] if matrix else [matrix_kind, None])
    payload = {
        "preventive_matrices": preventive_matrices,
        "kind": kind, "version": version, "dossier_id": record.id,
        "dossier_revision": record.revision, "dossier_data": record.data,
        "engine_revision": IRL_PDF_ENGINE_REVISION if code == "irl" else None,
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, ensure_ascii=False, default=str
    ).encode("utf-8")).hexdigest()


def prepared(db, user, ident: str, code: str, preview: bool,
             allow_reissue: bool = False):
    if code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Documento desconocido")
    record = dossier(db, user, ident)
    result = next(d for d in evaluated(db, user, record.data, ident,
                                        ignore_history=allow_reissue and not preview)
                  if d["code"] == code)
    if (preview and not result["can_preview"]) or (not preview and not result["can_issue"]):
        raise HTTPException(409, {"error": "Documento bloqueado", "status": result["status"],
                                  "missing_fields": result["missing_fields"],
                                  "errors": result["blocking_errors"], "reason": result["reason"]})
    template = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == code))
    if not template:
        raise HTTPException(409, "Plantilla pendiente de configuración")
    if not preview and template.published_version == 0:
        raise HTTPException(409, "Plantilla no aprobada")
    body = template.body
    title = template.title
    if preview and not body:
        draft = db.scalar(select(JavieraRevision).where(
            JavieraRevision.org_id == user.org_id, JavieraRevision.template_id == template.id,
            JavieraRevision.state == "draft").order_by(JavieraRevision.revision.desc()))
        if draft:
            body = draft.contents.get("body", "")
            title = draft.contents.get("title", title)
    if not body:
        raise HTTPException(409, "Plantilla sin contenido previsualizable")
    output = render_tokens(body, record.data)
    if code in {"pts", "irl", "pts_receipt"}:
        kind = "IRL" if code == "irl" else "PTS"
        cargo = normalize_cargo(record.data.get("role"))
        matrix = latest_approved_matrix(db, user.org_id, kind, cargo)
        if not matrix:
            raise HTTPException(409, "Matriz preventiva pendiente de aprobación")
        if code != "pts_receipt":
            output += "\n\n" + kind + " · " + matrix.cargo + " · Revisión " + str(matrix.revision)
            for number, section in enumerate(matrix.sections, 1):
                output += "\n\n" + str(number) + ". " + str(section)
        if code == "irl":
            for extra_kind in ("PERFILES", "PUESTOS", "SUSTANCIAS"):
                extra = latest_approved_matrix(db, user.org_id, extra_kind, cargo)
                if extra:
                    output += "\n\n" + extra_kind + " · " + extra.cargo
                    for section in extra.sections:
                        output += "\n" + str(section)
    return record, template, title, output


@router.post("/preview")
def preview(data: Action, user: User = Depends(administrator), db: Session = Depends(get_db)):
    if data.code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Documento desconocido")
    record = dossier(db, user, data.dossier_id)
    kind, source = published_document_source(db, user.org_id, data.code)
    item = next(x for x in evaluated(db, user, record.data, record.id)
                if x["code"] == data.code)
    if not item["can_preview"]:
        raise HTTPException(409, {"error": item["reason"] or "Completa los datos del documento",
                                  "missing": item["missing_fields"]})
    if kind == "workbook":
        from .javiera_excel import LayoutError
        try:
            raw, _ = cached_pdf(
                raw_for(source), data.code, record.data, user.org_id,
                root_for(user.org_id) / "pdf-cache", True,
                reference=original_for(db, source), dossier_id=record.id,
                template_revision=source.revision)
        except LayoutError as exc:
            raise HTTPException(422, str(exc)) from None
    elif kind == "excel":
        raw = make_pdf(db, user, source, record.data, preview=True)
    else:
        if not source or not source.published_version or not source.body:
            raise HTTPException(
                409, "Esta plantilla es un borrador. Publícala antes de generar una vista previa para emitir."
            )
        _, template, title, body = prepared(db, user, record.id, data.code, True)
        raw = pdf_for(title, body, True, template.layout)
    fingerprint = document_source_fingerprint(kind, source, record, db=db, org_id=user.org_id, code=data.code)
    published = kind != "structured" or bool(source and source.published_version)
    return Response(content=raw, media_type="application/pdf", headers={
        "Cache-Control": "no-store",
        "X-Galant-Source-Type": kind,
        "X-Galant-Preview-Fingerprint": fingerprint,
        "X-Galant-Dossier-Revision": str(record.revision),
        "X-Galant-Preview-Draft": "false" if published else "true",
    })

@router.post("/issue")
def issue(data: Action, user: User = Depends(administrator), db: Session = Depends(get_db)):
    if data.code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Documento desconocido")
    # Same lock order as administrative reset/publication. A reset cannot race
    # an in-flight native issuance into the newly emptied workspace.
    from .javiera_workbook_models import JavieraWorkbookHead
    db.scalar(select(JavieraWorkbookHead).where(JavieraWorkbookHead.org_id==user.org_id).with_for_update())
    # Serializar emisiones concurrentes del mismo expediente en PostgreSQL:
    # dos clics simultáneos no deben escribir dos PDF distintos.
    dossier(db, user, data.dossier_id)
    record = db.scalar(select(JavieraDossier).where(
        JavieraDossier.id == data.dossier_id,
        JavieraDossier.org_id == user.org_id,
    ).with_for_update())
    if record is None:
        raise HTTPException(404, "Expediente no encontrado")
    source_kind, source = published_document_source(db, user.org_id, data.code)
    actual_fingerprint = document_source_fingerprint(source_kind, source, record, db=db, org_id=user.org_id, code=data.code)
    if (data.expected_preview_fingerprint and
            actual_fingerprint != data.expected_preview_fingerprint):
        raise HTTPException(409, "El documento o expediente cambió desde la vista previa. Vuelve a revisarlo antes de emitir.")
    status = next(x for x in evaluated(db, user, record.data, record.id)
                  if x["code"] == data.code)
    master = source if source_kind == "workbook" else None
    layout = source if source_kind == "excel" else None
    desired_source = source_kind
    if status["status"] == "EMITIDO":
        current = db.scalars(select(JavieraIssue).where(
            JavieraIssue.org_id == user.org_id, JavieraIssue.dossier_id == record.id,
            JavieraIssue.code == data.code,
            JavieraIssue.dossier_revision == record.revision,
            JavieraIssue.template_revision == status["template_version"])).all()
        for previous in current:
            if (previous.snapshot.get("source", "structured") == desired_source and
                previous.snapshot.get("source_fingerprint", actual_fingerprint) == actual_fingerprint):
                return {"id":previous.id, "sha256":previous.sha256, "reused":True}
    is_reissue = status["status"] == "EXISTENTE_POR_VERIFICAR"
    justification = (data.reissue_reason or "").strip()
    if is_reissue and len(justification) >= 20:
        new_check = next(x for x in evaluated(db, user, record.data, record.id,
                                             ignore_history=True)
                         if x["code"] == data.code)
        if not new_check["can_issue"]:
            status = new_check
    elif not status["can_issue"]:
        raise HTTPException(409, {"error":"Documento bloqueado",
            "status":status["status"],"missing_fields":status["missing_fields"],
            "errors":status["blocking_errors"],"reason":status["reason"],
            "requires_reissue_reason":is_reissue})
    if not status["can_issue"] and not (
        is_reissue and len(justification) >= 20 and new_check["can_issue"]
    ):
        raise HTTPException(409, {"error":"Documento bloqueado",
            "status":status["status"],"missing_fields":status["missing_fields"],
            "errors":status["blocking_errors"],"reason":status["reason"]})
    if master:
        from .javiera_excel import LayoutError
        try:
            raw, report = cached_pdf(raw_for(master), data.code, record.data, user.org_id,
                                     root_for(user.org_id) / "pdf-cache", False,
                                     reference=original_for(db,master), dossier_id=record.id,
                                     template_revision=master.revision)
        except LayoutError as exc: raise HTTPException(422, str(exc)) from None
        template_revision = master.revision; source = "workbook"
        snapshot = {"data": record.data, "source": source, "workbook_id": master.id,
                    "workbook_sha256": master.sha256, "conversion": report,
                    "reissue_reason": justification if is_reissue else None}
    elif layout:
        template_revision = layout.revision
        source = "excel"
        raw = make_pdf(db, user, layout, record.data, preview=False)
        snapshot = {"data": record.data, "source": source,
                    "reissue_reason": justification if is_reissue else None,
                    "layout_id": layout.id, "layout_revision": layout.revision,
                    "workbook_sha256": layout.workbook_sha256, "overrides": layout.overrides}
    else:
        record, template, title, body = prepared(db, user, record.id, data.code, False,
                                                  allow_reissue=is_reissue)
        template_revision = template.published_version
        source = "structured"
        raw = pdf_for(title, body, False, template.layout)
        snapshot = {"data": record.data, "source": source,
                    "reissue_reason": justification if is_reissue else None,
                    "title": template.title, "body": template.body,
                    "fields": template.fields, "layout": template.layout,
                    "rendered": body}
    previous = db.scalars(select(JavieraIssue).where(
        JavieraIssue.org_id == user.org_id, JavieraIssue.dossier_id == record.id,
        JavieraIssue.code == data.code,
        JavieraIssue.template_revision == template_revision,
        JavieraIssue.dossier_revision == record.revision)).all()
    for existing in previous:
        if (existing.snapshot.get("source", "structured") == source and
                existing.snapshot.get("source_fingerprint", actual_fingerprint) == actual_fingerprint):
            return {"id": existing.id, "sha256": existing.sha256, "reused": True}
    snapshot["source_fingerprint"] = actual_fingerprint
    digest = hashlib.sha256(raw).hexdigest()
    ident = str(uuid4())
    directory = settings().document_dir / user.org_id / "javiera" / record.id
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    location = directory / (ident + ".pdf")
    try:
        with location.open("xb") as handle:
            handle.write(raw)
        location.chmod(0o600)
        obj = JavieraIssue(id=ident, org_id=user.org_id,
            dossier_id=record.id, code=data.code,
            template_revision=template_revision, dossier_revision=record.revision,
            snapshot=snapshot, sha256=digest,
            storage_path=str(location), issued_by=user.id)
        db.add(obj)
        audit(db, user, "javiera.pdf_issued", obj.id)
        db.commit()
    except Exception:
        db.rollback()
        location.unlink(missing_ok=True)
        raise
    return {"id": ident, "sha256": digest, "reused": False}


@router.post("/issue/batch")
def issue_batch(payload: BatchIssue, user: User = Depends(administrator),
                db: Session = Depends(get_db)):
    """Emite solo los elegibles; cada PDF es una transacción independiente.

    Un error no anula los PDFs válidos ya emitidos, ni declara éxito falso.
    Dos clics recuperan la emisión vigente sin duplicar el archivo.
    La reemisión histórica se solicita individualmente con motivo.
    """
    dossier(db, user, payload.dossier_id)
    codes = list(dict.fromkeys(payload.codes))
    if len(codes) != len(payload.codes):
        raise HTTPException(422, "No se permiten documentos repetidos en un lote")
    if any(code not in DOCUMENT_BY_CODE for code in codes):
        raise HTTPException(422, "El lote contiene documentos desconocidos")
    report = []
    for code in codes:
        try:
            result = issue(Action(dossier_id=payload.dossier_id, code=code,
                                  expected_preview_fingerprint=payload.expected_preview_fingerprints.get(code)),
                           user=user, db=db)
            report.append({"code":code, "ok":True,
                           "id":result["id"], "reused":result["reused"]})
        except HTTPException as exc:
            db.rollback()
            detail = exc.detail
            explanation = detail.get("reason") or detail.get("status") or detail.get("error") if isinstance(detail, dict) else str(detail)
            report.append({"code":code, "ok":False, "reason":str(explanation)[:240]})
        except Exception:
            db.rollback()
            # Evitar registrar RUT, nombres, sueldo o contenido de PDF en la respuesta.
            report.append({"code":code, "ok":False,
                           "reason":"Fallo técnico del documento; revisa el sistema antes de reintentar"})
    return {"dossier_id":payload.dossier_id,
            "total":len(report), "issued":sum(1 for x in report if x["ok"]),
            "failed":sum(1 for x in report if not x["ok"]),
            "results":report}


@router.post("/issue/archive")
def issue_archive(payload: IssueArchive, user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Download issued PDFs only; never regenerate or bypass per-document checks."""
    ids = list(dict.fromkeys(payload.issue_ids))
    rows = db.scalars(select(JavieraIssue).where(JavieraIssue.org_id == user.org_id,
        JavieraIssue.id.in_(ids), unarchived(JavieraIssue, user.org_id, "issue"))).all()
    if len(rows) != len(ids):
        raise HTTPException(404, "Algún documento no está disponible en esta organización")
    allowed = (settings().document_dir / user.org_id / "javiera").resolve()
    total = 0; files = []
    for item in rows:
        path = Path(item.storage_path).resolve()
        if not path.is_relative_to(allowed) or not path.is_file():
            raise HTTPException(404, "PDF no disponible")
        total += path.stat().st_size
        if total > 100 * 1024 * 1024:
            raise HTTPException(422, "El lote supera 100 MB; descarga menos documentos a la vez")
        files.append((item, path))
    buffer = io.BytesIO(); manifest = []
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for item, path in files:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != item.sha256:
                raise HTTPException(409, "Un PDF cambió desde su emisión; revisa su integridad")
            filename = item.dossier_id + "/" + item.code + "-" + item.id + ".pdf"
            archive.writestr(filename, raw)
            manifest.append({"file":filename, "sha256":item.sha256,
                             "dossier_revision":item.dossier_revision, "template_revision":item.template_revision})
        archive.writestr("documentos.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return Response(buffer.getvalue(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="JAVIERA-documentos.zip"', "Cache-Control":"no-store"})


@router.get("/issued/{issue_id}/pdf")
def issued_pdf(issue_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    item = by_org(db, JavieraIssue, issue_id, user.org_id)
    path = Path(item.storage_path)
    allowed = (settings().document_dir / user.org_id / "javiera").resolve()
    if not path.resolve().is_relative_to(allowed) or not path.is_file():
        raise HTTPException(404, "PDF no disponible")
    return FileResponse(path, media_type="application/pdf",
                        filename="GALANT-JAVIERA-" + item.code + ".pdf",
                        content_disposition_type="inline",
                        headers={"Cache-Control": "no-store"})


@router.get("/admin/templates")
def admin_templates(user: User = Depends(administrator), db: Session = Depends(get_db)):
    rows = {r.code: r for r in db.scalars(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id)).all()}
    result = []
    for code, area, title, _, required in DOCUMENTS:
        row = rows.get(code)
        revisions = db.scalars(select(JavieraRevision).where(
            JavieraRevision.org_id == user.org_id, JavieraRevision.template_id == row.id
        ).order_by(JavieraRevision.revision.desc()).limit(5)).all() if row else []
        result.append({"code": code, "title": row.title if row else title,
            "area": row.area if row else area, "body": row.body if row else "",
            "fields": row.fields if row else required,
            "rule": row.rule if row else {}, "layout": row.layout if row else {},
            "published_version": row.published_version if row else 0,
            "revisions": [{"id": v.id, "revision": v.revision, "state": v.state,
                           "author_id": v.author_id, "reason": v.reason,
                           "contents": v.contents} for v in revisions]})
    return result


@router.put("/admin/templates/{code}")
def change_template(code: str, change: TemplateChange, user: User = Depends(administrator),
                    db: Session = Depends(get_db)):
    if code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Tipo documental desconocido")
    try:
        check_template_fields(change.fields, change.body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    row = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == code))
    if not row:
        row = JavieraTemplate(org_id=user.org_id, code=code,
            title=DOCUMENT_BY_CODE[code][2], area=DOCUMENT_BY_CODE[code][1],
            fields=DOCUMENT_BY_CODE[code][4])
        db.add(row)
        db.flush()
    last = db.scalar(select(func.max(JavieraRevision.revision)).where(
        JavieraRevision.template_id == row.id)) or 0
    revision = JavieraRevision(org_id=user.org_id, template_id=row.id, revision=last + 1,
        contents={"title": change.title, "area": change.area, "body": change.body,
                  "fields": change.fields, "rule": change.rule, "layout": change.layout},
        author_id=user.id, reason=change.reason)
    db.add(revision)
    db.flush()
    audit(db, user, "javiera.template_draft", revision.id)
    db.commit()
    return {"revision": revision.revision, "state": revision.state,
            "message": "Borrador guardado; requiere revisión por otro administrador"}


@router.post("/admin/templates/{code}/approve/{revision}")
def approve_template(code: str, revision: int,
                     user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == code))
    if not row:
        raise HTTPException(404, "Plantilla no encontrada")
    item = db.scalar(select(JavieraRevision).where(
        JavieraRevision.org_id == user.org_id,
        JavieraRevision.template_id == row.id, JavieraRevision.revision == revision))
    if not item or item.state != "draft":
        raise HTTPException(409, "Versión no disponible para aprobación")
    if item.author_id == user.id:
        raise HTTPException(403, "La aprobación requiere un segundo administrador")
    require_signoff(db, user, "template", item.id, specialty_for_code(code))
    if revision <= row.published_version:
        raise HTTPException(409, "No se puede reemplazar con una revisión anterior")
    obj = item.contents
    row.title, row.area, row.body = obj["title"], obj["area"], obj["body"]
    row.fields, row.rule, row.layout = obj["fields"], obj["rule"], obj["layout"]
    row.published_version, row.updated_at = revision, utcnow()
    item.state, item.reviewer_id, item.reviewed_at = "published", user.id, utcnow()
    audit(db, user, "javiera.template_published", item.id)
    db.commit()
    return {"code": code, "published_version": revision}


@router.get("/admin/matrices")
def matrices(kind: str = "", user: User = Depends(administrator), db: Session = Depends(get_db)):
    query = select(JavieraMatrix).where(JavieraMatrix.org_id == user.org_id)
    if kind:
        if kind not in {"PTS", "IRL", "PUESTOS", "PERFILES", "SUSTANCIAS"}:
            raise HTTPException(422, "Matriz inválida")
        query = query.where(JavieraMatrix.kind == kind)
    rows = db.scalars(query.order_by(JavieraMatrix.cargo, JavieraMatrix.revision.desc()).limit(800)).all()
    return [{"id": r.id, "kind": r.kind, "cargo": r.cargo, "revision": r.revision,
             "sections": r.sections, "status": r.status, "source": r.source,
             "author_id": r.author_id} for r in rows]


@router.post("/admin/matrices")
def change_matrix(item: MatrixChange, user: User = Depends(administrator),
                  db: Session = Depends(get_db)):
    cargo = normalize_cargo(item.cargo)
    if item.kind == "PTS" and (len(item.sections) != 17 or any(not str(s).strip() for s in item.sections)):
        raise HTTPException(422, "PTS requiere 17 secciones con contenido")
    max_sections = 1500 if item.kind == "IRL" else (17 if item.kind == "PTS" else 500)
    if len(item.sections) > max_sections or len(json.dumps(item.sections, ensure_ascii=False).encode("utf-8")) > 220000:
        raise HTTPException(413, "Matriz excesivamente grande o superior al máximo por tipo")
    version = next_matrix_revision(db, user.org_id, item.kind, cargo)
    row = JavieraMatrix(org_id=user.org_id, kind=item.kind, cargo=cargo,
        revision=version, sections=item.sections, source=item.source,
        author_id=user.id)
    db.add(row)
    db.flush()
    audit(db, user, "javiera.matrix_draft", row.id)
    db.commit()
    return {"id": row.id, "revision": row.revision, "status": row.status}


def _check_preventive_matrix_before_approval(row: JavieraMatrix):
    """Impedir que borradores técnicos incompletos se impriman como vigentes."""
    sections = row.sections or []
    from .javiera_preventive_audit import matrix_issues as preventive_matrix_issues
    from .javiera_role_scope_drafts import role_metadata
    if role_metadata(row.cargo)["source_only"]:
        raise HTTPException(422, "La fuente histórica no constituye un cargo activo ni una equivalencia química.")
    if sections and all(isinstance(part, str) for part in sections):
        findings = preventive_matrix_issues(row.kind, row.cargo, sections)
        if findings:
            raise HTTPException(422, ("Auditoría preventiva — fichas de seguridad: " if row.kind == "SUSTANCIAS" else "Auditoría preventiva: ") + " ".join(findings[:8]))
    if not sections or any(not isinstance(part, str) or not part.strip() for part in sections):
        raise HTTPException(422, "Completa los apartados de la matriz antes de aprobarla.")
    if row.kind == "PTS" and len(sections) != 17:
        raise HTTPException(422, "PTS exige exactamente 17 apartados completos por cargo.")
    # El formulario de levantamiento de PAISAJISTA es útil para edición,
    # pero carece de nombres comerciales, fabricante y fichas HDS reales.
    # Ni el administrador ni el modo piloto pueden liberarlo con
    # marcadores pendientes como si fueran datos preventivos verificados.
    if (row.kind == "SUSTANCIAS" and
            (normalize_cargo(row.cargo) == "PAISAJISTA" or
             str(row.source or "").startswith("Editor visual GALANT 19.5.0 HDS"))):
        if len(sections) != 12 or any(
            ("PENDIENTE" in str(value).upper() or
             not str(value).strip())
            for value in sections
        ):
            raise HTTPException(
                422, "No se puede aprobar la HDS de PAISAJISTA con campos "
                "pendientes. Registrar productos reales y sus fichas de "
                "seguridad, o acreditación de no utilización verificada "
                "por Prevención de Riesgos."
            )
    if row.kind == "IRL" and str(row.source or "").startswith((
            "GALANT 19.2 XLSX", "Editor visual GALANT ")):
        # Incluye nuevas revisiones 19.4 precargadas desde el Excel.
        # Un campo faltante jamás se publica como medida preventiva válida.
        for number, section in enumerate(sections, 1):
            patterns = (
                r"(?im)^Tarea:[ \t]*\S",
                r"(?im)^Peligro:[ \t]*\S",
                r"(?im)^Riesgo:[ \t]*\S",
                r"(?im)^Medidas?:[ \t]*\S",
            )
            if any(re.search(pattern, section) is None for pattern in patterns):
                raise HTTPException(422, "IRL incompleto: revisa Tarea, Peligro, Riesgo y Medidas "
                                    f"en la fila {number}.")


@router.post("/admin/matrices/{matrix_id}/enable-print")
def enable_matrix_for_pilot(matrix_id: str, payload: PilotMatrixPrint,
                            user: User = Depends(administrator),
                            db: Session = Depends(get_db)):
    """Autoriza usar el contenido de una matriz en un PDF de firma física.

    No crea actas profesionales ni acredita la entrega de ese documento.
    """
    if not settings().javiera_solo_pilot:
        raise HTTPException(403, "Modo piloto administrativo desactivado")
    if not payload.confirmed_content:
        raise HTTPException(422, "Revisa el contenido completo de la matriz antes de habilitar su PDF")
    row = by_org(db, JavieraMatrix, matrix_id, user.org_id)
    newest_revision = next_matrix_revision(db, user.org_id, row.kind, row.cargo) - 1
    if row.revision != newest_revision:
        raise HTTPException(409, "Existe una versión más reciente de esta matriz")
    if row.status == "approved":
        _check_preventive_matrix_before_approval(row)
        return {"id": row.id, "status": row.status, "pilot_print_only": True}
    if row.status != "draft":
        raise HTTPException(409, "La matriz no está disponible para impresión")
    _check_preventive_matrix_before_approval(row)
    row.status, row.reviewer_id = "approved", user.id
    audit(db, user, "javiera.pilot_matrix_enabled_for_print", row.id)
    db.commit()
    return {"id": row.id, "status": row.status, "pilot_print_only": True,
            "message": "Matriz habilitada para usar en PDF imprimible; no implica validación profesional ni firma."}


@router.post("/admin/matrices/{matrix_id}/approve")
def approve_matrix(matrix_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = by_org(db, JavieraMatrix, matrix_id, user.org_id)
    if row.status != "draft":
        raise HTTPException(409, "Matriz no está en borrador")
    _check_preventive_matrix_before_approval(row)
    if row.author_id == user.id:
        raise HTTPException(403, "Requiere validación independiente de prevención")
    require_signoff(db, user, "matrix", row.id, "prevencion")
    row.status, row.reviewer_id = "approved", user.id
    audit(db, user, "javiera.matrix_approved", row.id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/dossiers/{dossier_id}/history/{code}")
async def upload_historical(dossier_id: str, code: str, file: UploadFile = File(...),
                            user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = dossier(db, user, dossier_id)
    if code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Documento no identificado")
    raw = await file.read(10 * 1024 * 1024 + 1)
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "Máximo 10 MB")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(415, "Se requiere PDF válido")
    try:
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            if pdf.is_encrypted or pdf.page_count < 1 or pdf.page_count > 200:
                raise HTTPException(422, "PDF no admitido")
    except fitz.FileDataError:
        raise HTTPException(422, "PDF dañado") from None
    ident = str(uuid4())
    root = settings().document_dir / user.org_id / "javiera" / record.id
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / (ident + "-historico.pdf")
    with path.open("xb") as output:
        output.write(raw)
    path.chmod(0o600)
    row = JavieraHistory(id=ident, org_id=user.org_id, dossier_id=record.id,
        code=code, sha256=hashlib.sha256(raw).hexdigest(), storage_path=str(path),
        evidence_state="pending", uploaded_by=user.id)
    db.add(row)
    audit(db, user, "javiera.history_uploaded", row.id)
    db.commit()
    return {"id": ident, "status": "pending", "message": "Requiere verificación independiente"}


@router.post("/admin/history/{history_id}/verify")
def verify_history(history_id: str, data: HistoryReview,
                   user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = by_org(db, JavieraHistory, history_id, user.org_id)
    if row.uploaded_by == user.id:
        raise HTTPException(403, "No puedes verificar tu propia carga")
    if row.evidence_state != "pending":
        raise HTTPException(409, "Documento ya revisado")
    row.evidence_state = "verified" if data.verified else "rejected"
    row.verified_by, row.comment = user.id, data.reason
    audit(db, user, "javiera.history_verified", row.id)
    db.commit()
    return {"id": row.id, "state": row.evidence_state}


@router.post("/admin/import-workbook")
async def import_workbook(file: UploadFile = File(...),
                          user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Importación privada de matrices del Excel JAVIERA (no publica automáticamente).

    Se extraen únicamente datos técnicos de matrices; no se importa la hoja de
    ejemplo Datos Contrato, ni se guardan RUT/remuneraciones del archivo.
    """
    raw = await file.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Carga un XLSX optimizado de máximo 8 MB")
    if not raw.startswith(b"PK"):
        raise HTTPException(415, "Archivo XLSX inválido")
    try:
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
    except Exception:
        raise HTTPException(422, "No se pudo abrir el XLSX") from None
    staged = {}
    omissions = []
    def collect(kind: str, cargo, sections):
        cargo = normalize_cargo(str(cargo or ""))
        values = [str(v).strip() for v in sections if v is not None and str(v).strip()]
        if not cargo or len(cargo) > 160:
            return
        if kind == "PTS" and len(values) != 17:
            omissions.append(kind + ": " + cargo + " incompleto")
            return
        if not values:
            return
        key = (kind, cargo)
        if key not in staged:
            staged[key] = values
        elif kind == "IRL":
            staged[key].extend(values)
    try:
        if "MATRIZ PTS" in book.sheetnames:
            ws = book["MATRIZ PTS"]
            for row in ws.iter_rows(min_row=2, max_row=min(ws.max_row, 200), max_col=20, values_only=True):
                if row[0]:
                    collect("PTS", row[0], row[3:20])
        if "MATRIZ IRL" in book.sheetnames:
            ws = book["MATRIZ IRL"]
            for row in ws.iter_rows(min_row=2, max_row=min(ws.max_row, 1500), max_col=6, values_only=True):
                if row[1]:
                    task, hazard, risk, prevention = row[2:6]
                    text = "Tarea: " + str(task or "") + "\nPeligro: " + str(hazard or "")
                    text += "\nRiesgo: " + str(risk or "") + "\nMedidas: " + str(prevention or "")
                    collect("IRL", row[1], [text])
        for sheet_name, kind, cargo_col, start_col, max_col in (
            ("Matriz IRL Optimizada", "PUESTOS", 0, 1, 5),
            ("MATRIZ DESCRIPCION DE CARGO IRL", "PERFILES", 1, 2, 3),
            ("Base_Datos_Sustancias", "SUSTANCIAS", 0, 1, 12),
        ):
            if sheet_name not in book.sheetnames:
                continue
            ws = book[sheet_name]
            for row in ws.iter_rows(min_row=2, max_row=min(ws.max_row, 500),
                                    max_col=max_col, values_only=True):
                if row[cargo_col]:
                    collect(kind, row[cargo_col], row[start_col:max_col])
    finally:
        book.close()
    if not staged:
        raise HTTPException(422, "No se encontraron matrices compatibles. Revisa los nombres de hojas.")
    if len(staged) > 250:
        raise HTTPException(413, "Demasiadas matrices para una importación")
    # Importación LEGACY: abortar todo ante omisiones, sin crear revisiones parciales.
    for (kind, cargo), sections in staged.items():
        if len(sections) > 35 or len(json.dumps(sections, ensure_ascii=False)) > 50000:
            omissions.append(kind + ": " + cargo + " excede el límite del importador heredado")
    if omissions:
        raise HTTPException(422, {
            "error": "El importador heredado no puede conservar todas las filas. "
                     "Utiliza la importación verificada de GALANT 19.2.",
            "omissions": omissions[:80],
        })
    counts = {}
    for (kind, cargo), sections in staged.items():
        revision = next_matrix_revision(db, user.org_id, kind, cargo)
        db.add(JavieraMatrix(org_id=user.org_id, kind=kind, cargo=cargo,
            revision=revision, sections=sections, status="draft",
            source="Excel JAVIERA (carga privada)", author_id=user.id))
        counts[kind] = counts.get(kind, 0) + 1
    audit(db, user, "javiera.workbook_import", str(uuid4()))
    db.commit()
    return {"drafts": counts, "omissions": omissions[:80],
            "message": "Importación privada, borradores pendientes de aprobación independiente"}

