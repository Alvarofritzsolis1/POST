"""GALANT JAVIERA v16.6 - separate documentary workflow.

Only reads operational companies and workers. All writes stay in
javiera_local_* tables; a documentary person never joins the active workforce.
"""
from __future__ import annotations

import hashlib
import io
import json
import time
from datetime import timezone
from pathlib import Path
from uuid import uuid4

import fitz
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .javiera_api import audit, by_org, pdf_for, template_data
from .javiera_layout_api import latest_layout, make_pdf
from .javiera_filenames import document_filename, inline_disposition
from .javiera_logic import DOCUMENTS, DOCUMENT_BY_CODE, eligibility, normalize_cargo, render_tokens
from .javiera_excel import DOC_SHEETS, LayoutError
from .javiera_document_quality import QUALITY_REVISION, inspect_pdf, verify_irl_print_layout
from .javiera_workbook_api import active_workbook, raw_for, original_for, root_for
from .javiera_workbook import cached_pdf, roles as workbook_roles, resolve_workbook_role, audit_preventive_master, IRL_PDF_ENGINE_REVISION
from .javiera_matrices import latest_approved_matrix
from .javiera_irl import preventive_matrix_blocker
from .javiera_models import JavieraExcelLayout, JavieraMatrix, JavieraTemplate, JavieraIssue, JavieraDossier
from .javiera_v166_models import (
    JavieraLocalCompany, JavieraLocalPerson, JavieraLocalDossier,
    JavieraLocalIssue, JavieraLocalBatch, JavieraQualityCheck,
)
from .models import User, utcnow
from .ops_models import Contractor, ContractorWorksite, Worker, WorkerAssignment, Worksite
from .security import administrator

router = APIRouter(prefix="/api/v1/javiera/v166", tags=["Javiera documentaria v16.6"])
EVENT = {
    "labor_contract": "ingreso", "transfer_addendum": "traslado",
    "sworn_declaration": "declaracion", "extension_addendum": "prorroga",
    "internal_rules_receipt": "reglamento", "ppe_delivery": "entrega_epp",
    "irl": "ingreso", "pts": "ingreso", "pts_receipt": "recepcion_pts",
    "induction": "induccion",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompanyInput(Strict):
    active_only: bool = False
    site_id: str
    origin: str = Field(pattern="^(new|operational|documentary)$")
    source_id: str | None = None
    name: str = Field(default="", max_length=240)
    rut: str = Field(default="", max_length=30)
    details: dict = Field(default_factory=dict)


class PersonInput(Strict):
    active_only: bool = False
    company_id: str
    origin: str = Field(pattern="^(new|operational|documentary)$")
    source_id: str | None = None
    name: str = Field(default="", max_length=240)
    rut: str = Field(default="", max_length=30)
    details: dict = Field(default_factory=dict)


class DossierInput(Strict):
    site_id: str
    company_id: str
    person_id: str | None = None
    relationship: str = Field(pattern="^(contractor|subcontractor)$")
    parent_name: str | None = Field(default=None, max_length=240)
    selected_codes: list[str] = Field(default_factory=list, max_length=10)
    shared: dict = Field(default_factory=dict)
    document_data: dict = Field(default_factory=dict)
    dossier_id: str | None = None
    expected_revision: int | None = None


class BatchInput(Strict):
    dossier_id: str
    codes: list[str] = Field(min_length=1, max_length=10)
    reissue_reasons: dict[str, str] = Field(default_factory=dict)
    expected_revision: int | None = None


class PreviewInput(Strict):
    dossier_id: str
    code: str
    expected_revision: int | None = None


def _dossier(db, user, ident):
    return by_org(db, JavieraLocalDossier, ident, user.org_id)


def _locked_dossier(db, user, ident):
    record = db.scalar(select(JavieraLocalDossier).where(
        JavieraLocalDossier.id == ident,
        JavieraLocalDossier.org_id == user.org_id,
    ).with_for_update().execution_options(populate_existing=True))
    if record is None:
        raise HTTPException(404, "Expediente no encontrado")
    return record


def _assert_revision(record, expected):
    if expected is not None and record.revision != expected:
        raise HTTPException(409, "La ficha fue modificada. Recarga y vuelve a verificar.")


def _merge_document_data(previous: dict, updates: dict) -> dict:
    """Empty UI patches must not erase recovered document-specific fields."""
    merged = dict(previous)
    for code, patch in updates.items():
        old = previous.get(code) or {}
        merged[code] = {**old, **patch}
        for section in ("contract", "event", "extra"):
            if isinstance(old.get(section), dict) and isinstance(patch.get(section), dict):
                merged[code][section] = {**old[section], **patch[section]}
    return merged


def _safe_data(value: dict, limit: int = 30000):
    if len(json.dumps(value, ensure_ascii=False)) > limit:
        raise HTTPException(413, "Datos documentales demasiado extensos")


def _only_codes(codes):
    if len(codes) != len(set(codes)) or any(code not in DOCUMENT_BY_CODE for code in codes):
        raise HTTPException(422, "Selección documental duplicada o desconocida")


def _company(db, user, company_id):
    return by_org(db, JavieraLocalCompany, company_id, user.org_id)


def _person(db, user, person_id):
    return by_org(db, JavieraLocalPerson, person_id, user.org_id)


def _document(record, code, db, user):
    """Build one document's values without overwriting a different document's event."""
    company = _company(db, user, record.company_id)
    person = _person(db, user, record.person_id) if record.person_id else None
    site = by_org(db, Worksite, record.site_id, user.org_id)
    data = json.loads(json.dumps(record.shared))
    specific = record.document_data.get(code) or {}
    for key, value in specific.items():
        if key in {"extra", "contract", "event"} and isinstance(value, dict):
            data[key] = {**(data.get(key) if isinstance(data.get(key), dict) else {}), **value}
        elif key not in {"employer", "worker", "site", "event_type"}:
            data[key] = value
    data["employer"] = {"name": company.name, "rut": company.rut or ""}
    data["worker"] = {"name": person.name, "rut": person.rut or ""} if person else {"name": "", "rut": ""}
    data["site"] = {"name": site.name}
    data["event_type"] = EVENT[code]
    extra = data.get("extra") if isinstance(data.get("extra"), dict) else {}
    data["extra"] = {**(company.details or {}), **(person.details if person else {}), **extra}
    if record.parent_name:
        data["extra"]["principal_company"] = record.parent_name
    return data


def _status(db, user, record, code):
    templates = template_data(db, user.org_id)
    role = normalize_cargo((record.shared or {}).get("role"))
    matrices = db.execute(select(JavieraMatrix.kind, JavieraMatrix.cargo).where(
        JavieraMatrix.org_id == user.org_id,
        JavieraMatrix.status == "approved")).all()
    approved = {kind + ":" + normalize_cargo(cargo) for kind, cargo in matrices}
    # La revisión Excel publicada es la fuente de la matriz para este documento.
    # Un expediente documental no necesita dar de alta al contratista ni al trabajador.
    master = active_workbook(db, user.org_id, published=True, code=code) if code in {"irl", "pts", "pts_receipt"} else None
    source_error = ""
    source_faults = []
    if master:
        kind = "IRL" if code == "irl" else "PTS"
        try:
            workbook_data = raw_for(master)
            resolve_workbook_role(workbook_roles(workbook_data), role, kind)
            findings = audit_preventive_master(workbook_data)["findings"]
            source_faults = [f for f in findings
                             if f["severity"] == "error" and f["scope"] == kind
                             and normalize_cargo(f["role"]) == role]
            if not source_faults:
                approved.add(kind + ":" + role)
        except (LayoutError, HTTPException) as error:
            source_error = str(error.detail) if isinstance(error, HTTPException) else str(error)
    data = _document(record, code, db, user)
    item = next(s for s in eligibility(data, templates, approved) if s["code"] == code)
    # Una labor nueva pertenece al borrador documental y no puede emitirse
    # mediante el motor antiguo ni el nuevo hasta su revisión preventiva.
    if code in {"irl", "pts"}:
        document_fields = record.document_data or {}
        manual = []
        for subtype, key in (("irl", "irl_manual_labor"), ("pts", "pts_manual_labor")):
            section = document_fields.get(subtype) or {}
            value = (section.get("event") or {}).get(key, "")
            if isinstance(value, str) and value.strip():
                manual.append(value)
        if manual:
            warning = ("Labor manual pendiente de vincular a la matriz preventiva. "
                       "Solicita revisión antes de generar IRL o PTS.")
            item.update(status="PENDIENTE_REVISION", reason=warning,
                        can_issue=False, can_preview=False)
            item.setdefault("blocking_errors", []).append(warning)
    if code in {"irl", "pts", "pts_receipt"}:
        kind = "IRL" if code == "irl" else "PTS"
        if master:
            if source_faults:
                locations = ", ".join(f["matrix"] + "!" + f["cell"] for f in source_faults[:8])
                source_error = "Corrige las celdas de " + role + ": " + locations
            if source_error:
                item.update(status="FALTAN_DATOS", reason=source_error,
                            can_issue=False, can_preview=False)
                item.setdefault("blocking_errors", []).append(source_error)
        else:
            source = latest_approved_matrix(db, user.org_id, kind, role)
            issue = preventive_matrix_blocker(kind, source.sections if source else None)
            if issue:
                manual_priority = any("Labor manual" in warning for warning in item.get("blocking_errors", []))
                item.update(status="PENDIENTE_REVISION",
                            reason=item["reason"] if manual_priority else issue,
                            can_issue=False, can_preview=False)
                item.setdefault("blocking_errors", []).append(issue)
    # An imported Excel in draft status must never silently fall back to
    # an unrelated text template merely because that text was published.
    newest = latest_layout(db, user.org_id, code, approved=False)
    enabled = latest_layout(db, user.org_id, code)
    # Una maqueta Excel antigua en borrador no debe bloquear un maestro
    # más reciente ya publicado para este código: era un bloqueo obsoleto.
    if (not active_workbook(db, user.org_id, published=True, code=code)
            and newest and (not enabled or newest.revision > enabled.revision)):
        item.update(status="PENDIENTE_REVISION",
                    reason="El diseño vigente requiere una revisión visual antes de imprimir.",
                    can_issue=False, can_preview=False)
    # JAVIERA prepara documentos en blanco para firma presencial.
    # No exigir que la entrega, inducción o firma hayan ocurrido para imprimir.
    # Emitir un PDF nunca cambia el estado de entrega/recepción del trabajador.
    if code == "sworn_declaration":
        if record.person_id:
            item.update(status="NO_APLICA", applicability="no_aplica",
                        reason="La declaración corresponde a la empresa, no a una persona.",
                        can_issue=False, can_preview=False)
        elif not (record.document_data.get(code) or {}).get("verified_no_workers"):
            item.update(status="POR_DETERMINAR",
                        reason="Confirmar y documentar la ausencia de trabajadores en el período.",
                        can_issue=False, can_preview=False)
    if code == "sworn_declaration":
        company = _company(db, user, record.company_id)
        if company.source_contractor_id:
            active = db.scalar(select(WorkerAssignment.id).where(
                WorkerAssignment.org_id == user.org_id,
                WorkerAssignment.worksite_id == record.site_id,
                WorkerAssignment.contractor_id == company.source_contractor_id,
                WorkerAssignment.active.is_(True)).limit(1))
            if active:
                item.update(status="NO_APLICA", applicability="no_aplica",
                            reason="La empresa tiene personas activas registradas en esta obra.",
                            can_issue=False, can_preview=False)
    previous = db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id,
        JavieraLocalIssue.dossier_id == record.id,
        JavieraLocalIssue.code == code).order_by(JavieraLocalIssue.issued_at.desc()).limit(1)).first()
    if previous:
        item["has_history"] = True
    item["code"] = code
    return item, data, previous


def _company_dict(row):
    return {"id": row.id, "site_id": row.site_id, "name": row.name,
            "rut": row.rut or "", "source_contractor_id": row.source_contractor_id,
            "details": row.details, "origin": "documentary"}


def _person_dict(row):
    return {"id": row.id, "company_id": row.company_id, "name": row.name,
            "rut": row.rut or "", "source_worker_id": row.source_worker_id,
            "details": row.details, "origin": "documentary"}


@router.get("/sources")
def sources(site_id: str = "", company_id: str = "", active_only: bool = False,
            user: User = Depends(administrator), db: Session = Depends(get_db)):
    from .javiera_contractor_induction_api import site_document_context
    site = by_org(db, Worksite, site_id, user.org_id) if site_id else None
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id).order_by(Worksite.name)).all()
    local_q = select(JavieraLocalCompany).where(JavieraLocalCompany.org_id == user.org_id)
    if site_id:
        local_q = local_q.where(JavieraLocalCompany.site_id == site_id)
    local = db.scalars(local_q.order_by(JavieraLocalCompany.name).limit(500)).all()
    operational_q = select(ContractorWorksite, Contractor).join(
        Contractor, ContractorWorksite.contractor_id == Contractor.id).where(
        ContractorWorksite.org_id == user.org_id)
    if site_id:
        operational_q = operational_q.where(ContractorWorksite.worksite_id == site_id)
    if active_only:
        operational_q = operational_q.where(ContractorWorksite.contract_status == "active", Contractor.org_id == user.org_id)
    operational_q = operational_q.order_by(Contractor.name, Contractor.id)
    operational = db.execute(operational_q if active_only else operational_q.limit(500)).all()
    people, op_people = [], []
    if company_id:
        company = _company(db, user, company_id)
        people = db.scalars(select(JavieraLocalPerson).where(
            JavieraLocalPerson.org_id == user.org_id,
            JavieraLocalPerson.company_id == company.id).order_by(JavieraLocalPerson.name).limit(500)).all()
        if active_only and (not site_id or company.site_id != site_id):
            raise HTTPException(422, "La empresa no corresponde a la obra seleccionada")
        if company.source_contractor_id:
            assignment_q = select(WorkerAssignment, Worker).join(
                Worker, WorkerAssignment.worker_id == Worker.id).where(
                WorkerAssignment.org_id == user.org_id,
                WorkerAssignment.worksite_id == company.site_id,
                WorkerAssignment.contractor_id == company.source_contractor_id)
            if active_only:
                assignment_q = assignment_q.where(
                    WorkerAssignment.active.is_(True), Worker.org_id == user.org_id)
                if not any(c.id == company.source_contractor_id for a, c in operational):
                    raise HTTPException(422, "La empresa ya no está activa en esta obra")
            assignment_q = assignment_q.order_by(Worker.name, Worker.id)
            assignments = db.execute(assignment_q if active_only else assignment_q.limit(500)).all()
            hints = {}
            if active_only:
                for person, dossier in db.execute(select(JavieraLocalPerson, JavieraLocalDossier)
                    .join(JavieraLocalDossier, JavieraLocalDossier.person_id == JavieraLocalPerson.id)
                    .where(JavieraLocalPerson.org_id == user.org_id,
                           JavieraLocalPerson.company_id == company.id,
                           JavieraLocalDossier.org_id == user.org_id,
                           JavieraLocalDossier.site_id == company.site_id,
                           JavieraLocalDossier.company_id == company.id)
                    .order_by(JavieraLocalDossier.updated_at.desc())):
                    role = (dossier.shared or {}).get("role")
                    if person.source_worker_id and isinstance(role, str) and role.strip():
                        hints.setdefault(person.source_worker_id, role)
            op_people = [{"id": w.id, "name": w.name, "rut": w.rut or "",
                          "role": hints.get(w.id, ""), "origin": "operational"} for a, w in assignments]
    return {"sites": [{"id": s.id, "name": s.name} for s in sites],
            "site_context": site_document_context(db, user, site) if site else {},
            "companies": [] if active_only else [_company_dict(c) for c in local],
            "operational_companies": [{"id": c.id, "name": c.name, "rut": c.rut or "",
                                       "site_id": a.worksite_id, "origin": "operational"}
                                      for a, c in operational],
            "people": [] if active_only else [_person_dict(p) for p in people], "operational_people": op_people}



@router.get("/templates/status")
def documentary_template_status(user: User = Depends(administrator),
                                db: Session = Depends(get_db)):
    """Explicitly distinguish source mapping, private import and approved PDF layout."""
    layouts = db.scalars(select(JavieraExcelLayout).where(
        JavieraExcelLayout.org_id == user.org_id
    ).order_by(JavieraExcelLayout.revision.desc()).limit(500)).all()
    latest, published = {}, {}
    for item in layouts:
        latest.setdefault(item.code, item)
        if item.state == "approved":
            published.setdefault(item.code, item)
    result = []
    engine_available = bool(settings().javiera_calc_url or __import__("shutil").which("libreoffice") or
                            __import__("shutil").which("soffice"))
    for code, sheet in DOC_SHEETS.items():
        current = latest.get(code)
        approved = published.get(code)
        master = active_workbook(db, user.org_id, published=True, code=code)
        if master:
            try:
                raw_for(master)
                state, message = (
                    ("published", "Excel maestro publicado: plantilla y fórmulas disponibles.")
                    if engine_available else
                    ("engine_unavailable", "El motor de conversión PDF no está disponible.")
                )
            except HTTPException as exc:
                state, message = "missing_storage", str(exc.detail)
            result.append({
                "code": code, "sheet": sheet, "linked": True,
                "imported": True, "latest_revision": master.revision,
                "approved_revision": master.revision, "state": state,
                "message": message, "ready": state == "published",
                "source_sha256": master.sha256,
                "fields_detected": len(DOCUMENT_BY_CODE[code][4]),
            })
            continue
        source_exists = False
        if approved:
            safe_root = (settings().document_dir / user.org_id /
                         "javiera" / "layout-sources").resolve()
            candidate = Path(approved.workbook_path).resolve()
            source_exists = candidate.is_relative_to(safe_root) and candidate.is_file()
        if not current:
            state, message = "not_imported", "La hoja está reconocida por GALANT, pero su Excel aún no se ha importado."
        elif not approved or current.revision > approved.revision:
            state, message = "draft", "Hay una versión vigente pendiente de habilitar para impresión."
        elif not source_exists:
            state, message = "missing_storage", "El Excel aprobado no está disponible en el almacenamiento privado."
        elif not engine_available:
            state, message = "engine_unavailable", "Falta el motor de conversión PDF LibreOffice."
        else:
            state, message = "published", "Diseño Excel original aprobado y disponible para generar PDF."
        result.append({
            "code": code, "sheet": sheet, "linked": True,
            "imported": bool(current), "latest_revision": current.revision if current else None,
            "approved_revision": approved.revision if approved else None,
            "state": state, "message": message,
            "ready": state == "published",
            "source_sha256": approved.workbook_sha256 if approved else None,
            "fields_detected": len(DOCUMENT_BY_CODE[code][4]),
        })
    return {"engine_available": engine_available, "documents": result}


@router.post("/companies")
def save_company(payload: CompanyInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    site = by_org(db, Worksite, payload.site_id, user.org_id)
    _safe_data(payload.details, 9000)
    if payload.active_only and payload.origin != "operational":
        raise HTTPException(422, "Selecciona un contratista activo de la obra")
    if payload.origin == "documentary":
        company = _company(db, user, payload.source_id)
        if company.site_id != site.id:
            raise HTTPException(422, "Empresa documental de otra obra")
        return _company_dict(company)
    linked_id = None
    name, rut = payload.name.strip(), payload.rut.strip()
    if payload.origin == "operational":
        origin = by_org(db, Contractor, payload.source_id, user.org_id)
        link_q = select(ContractorWorksite.id).where(
            ContractorWorksite.org_id == user.org_id,
            ContractorWorksite.worksite_id == site.id,
            ContractorWorksite.contractor_id == origin.id)
        if payload.active_only:
            link_q = link_q.where(ContractorWorksite.contract_status == "active")
        exists = db.scalar(link_q)
        if not exists:
            raise HTTPException(422, "Empresa no vinculada a la obra")
        linked_id, name, rut = origin.id, origin.name, origin.rut or ""
        previous = db.scalar(select(JavieraLocalCompany).where(
            JavieraLocalCompany.org_id == user.org_id,
            JavieraLocalCompany.site_id == site.id,
            JavieraLocalCompany.source_contractor_id == linked_id))
        if previous:
            # La selección explícita de una empresa operativa actualiza solo
            # la copia documental; resuelve correcciones posteriores de RUT/nombre.
            if previous.name != name or (previous.rut or "") != rut:
                previous.name, previous.rut = name, rut or None
                audit(db, user, "javiera.company_source_refreshed", previous.id)
                db.commit()
            return _company_dict(previous)
    if not name or len(name) < 2:
        raise HTTPException(422, "Escribe la razón social de la empresa")
    if payload.origin == "new":
        previous = db.scalar(select(JavieraLocalCompany).where(
            JavieraLocalCompany.org_id == user.org_id,
            JavieraLocalCompany.site_id == site.id,
            JavieraLocalCompany.name == name))
        if previous:
            if rut and previous.rut and rut != previous.rut:
                raise HTTPException(409, "Ya hay una empresa documental con ese nombre y diferente RUT")
            return _company_dict(previous)
    company = JavieraLocalCompany(org_id=user.org_id, site_id=site.id,
        source_contractor_id=linked_id, name=name, rut=rut or None,
        details=payload.details if payload.origin == "new" else {},
        created_by=user.id)
    db.add(company)
    db.flush()
    audit(db, user, "javiera.local_company_created", company.id)
    db.commit()
    return _company_dict(company)


@router.post("/people")
def save_person(payload: PersonInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    company = _company(db, user, payload.company_id)
    _safe_data(payload.details, 9000)
    if payload.active_only and payload.origin != "operational":
        raise HTTPException(422, "Selecciona un trabajador activo de la obra")
    if payload.origin == "documentary":
        person = _person(db, user, payload.source_id)
        if person.company_id != company.id:
            raise HTTPException(422, "Persona documental de otra empresa")
        return _person_dict(person)
    name, rut = payload.name.strip(), payload.rut.strip()
    source_id = None
    if payload.origin == "operational":
        worker = by_org(db, Worker, payload.source_id, user.org_id)
        if not company.source_contractor_id:
            raise HTTPException(422, "La empresa documental no tiene un vínculo operativo")
        assignment_q = select(WorkerAssignment.id).where(
            WorkerAssignment.org_id == user.org_id,
            WorkerAssignment.worksite_id == company.site_id,
            WorkerAssignment.contractor_id == company.source_contractor_id,
            WorkerAssignment.worker_id == worker.id)
        if payload.active_only:
            assignment_q = assignment_q.where(WorkerAssignment.active.is_(True))
            if not db.scalar(select(ContractorWorksite.id).where(
                    ContractorWorksite.org_id == user.org_id,
                    ContractorWorksite.worksite_id == company.site_id,
                    ContractorWorksite.contractor_id == company.source_contractor_id,
                    ContractorWorksite.contract_status == "active")):
                raise HTTPException(422, "El contratista ya no está activo en esta obra")
        assigned = db.scalar(assignment_q)
        if not assigned:
            raise HTTPException(422, "Trabajador fuera de esta empresa y obra")
        source_id, name, rut = worker.id, worker.name, worker.rut or ""
        previous = db.scalar(select(JavieraLocalPerson).where(
            JavieraLocalPerson.org_id == user.org_id,
            JavieraLocalPerson.company_id == company.id,
            JavieraLocalPerson.source_worker_id == source_id))
        if previous:
            # El trabajador corregido en GALANT se copia nuevamente al
            # seleccionarlo, sin tocar la ficha operativa ni un PDF emitido.
            if previous.name != name or (previous.rut or "") != rut:
                previous.name, previous.rut = name, rut or None
                audit(db, user, "javiera.person_source_refreshed", previous.id)
                db.commit()
            return _person_dict(previous)
    if len(name) < 2:
        raise HTTPException(422, "Escribe el nombre de la persona")
    if payload.origin == "new":
        previous = db.scalar(select(JavieraLocalPerson).where(
            JavieraLocalPerson.org_id == user.org_id,
            JavieraLocalPerson.company_id == company.id,
            JavieraLocalPerson.name == name))
        if previous:
            if rut and previous.rut and rut != previous.rut:
                raise HTTPException(409, "Existe una persona documental con este nombre y otro RUT")
            return _person_dict(previous)
    person = JavieraLocalPerson(org_id=user.org_id, company_id=company.id,
        source_worker_id=source_id, name=name, rut=rut or None,
        details=payload.details if payload.origin == "new" else {})
    db.add(person)
    db.flush()
    audit(db, user, "javiera.local_person_created", person.id)
    db.commit()
    return _person_dict(person)


def _dossier_dict(row, db, user):
    company = _company(db, user, row.company_id)
    person = _person(db, user, row.person_id) if row.person_id else None
    site = by_org(db, Worksite, row.site_id, user.org_id)
    return {"id": row.id, "revision": row.revision, "site_id": row.site_id,
            "site_name": site.name, "company_id": row.company_id, "company_name": company.name, "company_rut": company.rut or "",
            "person_id": row.person_id, "person_name": person.name if person else None,
            "person_rut": person.rut if person else "",
            "relationship": row.relationship, "parent_name": row.parent_name,
            "shared": row.shared, "document_data": row.document_data,
            "selected_codes": row.selected_codes, "updated_at": row.updated_at.isoformat()}



class LocalIdentityCorrection(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=240)
    rut: str | None = Field(default=None, max_length=30)


@router.patch("/companies/{ident}")
def correct_company(ident: str, payload: LocalIdentityCorrection,
                    user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Only changes the private documentary copy, never the operational Contractor."""
    company = _company(db, user, ident)
    if payload.name is not None:
        company.name = payload.name.strip()
    if payload.rut is not None:
        company.rut = payload.rut.strip() or None
    company.updated_at = utcnow()
    audit(db, user, "javiera.local_company_corrected", company.id)
    db.commit()
    return _company_dict(company)


@router.patch("/people/{ident}")
def correct_person(ident: str, payload: LocalIdentityCorrection,
                   user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Only changes the private documentary copy, never an operational Worker."""
    person = _person(db, user, ident)
    if payload.name is not None:
        person.name = payload.name.strip()
    if payload.rut is not None:
        person.rut = payload.rut.strip() or None
    person.updated_at = utcnow()
    audit(db, user, "javiera.local_person_corrected", person.id)
    db.commit()
    return _person_dict(person)


@router.post("/companies/{ident}/refresh-source")
def refresh_company_source(ident: str, user: User = Depends(administrator),
                           db: Session = Depends(get_db)):
    """Explicitly refresh a documentary snapshot; never mutate operational records."""
    company = _company(db, user, ident)
    if not company.source_contractor_id:
        raise HTTPException(422, "Empresa creada en Javiera: edita los datos de su ficha documental")
    original = by_org(db, Contractor, company.source_contractor_id, user.org_id)
    assigned = db.scalar(select(ContractorWorksite.id).where(
        ContractorWorksite.org_id == user.org_id,
        ContractorWorksite.worksite_id == company.site_id,
        ContractorWorksite.contractor_id == original.id))
    if not assigned:
        raise HTTPException(409, "La empresa ya no figura vinculada a esta obra")
    company.name, company.rut = original.name, original.rut
    audit(db, user, "javiera.company_source_refreshed", company.id)
    db.commit()
    return _company_dict(company)


@router.post("/people/{ident}/refresh-source")
def refresh_person_source(ident: str, user: User = Depends(administrator),
                          db: Session = Depends(get_db)):
    """Refresh documentary copy of a corrected worker, preserving all issued PDFs."""
    person = _person(db, user, ident)
    company = _company(db, user, person.company_id)
    if not person.source_worker_id or not company.source_contractor_id:
        raise HTTPException(422, "Trabajador creado en Javiera: edita los datos documentales")
    original = by_org(db, Worker, person.source_worker_id, user.org_id)
    assigned = db.scalar(select(WorkerAssignment.id).where(
        WorkerAssignment.org_id == user.org_id,
        WorkerAssignment.worksite_id == company.site_id,
        WorkerAssignment.contractor_id == company.source_contractor_id,
        WorkerAssignment.worker_id == original.id))
    if not assigned:
        raise HTTPException(409, "El trabajador ya no está asociado a esta obra y contratista")
    person.name, person.rut = original.name, original.rut
    audit(db, user, "javiera.person_source_refreshed", person.id)
    db.commit()
    return _person_dict(person)


@router.post("/dossiers")
def save_dossier(payload: DossierInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    _only_codes(payload.selected_codes)
    _safe_data({"shared": payload.shared, "document_data": payload.document_data})
    site = by_org(db, Worksite, payload.site_id, user.org_id)
    company = _company(db, user, payload.company_id)
    if company.site_id != site.id:
        raise HTTPException(422, "Empresa de otra obra")
    if payload.person_id and _person(db, user, payload.person_id).company_id != company.id:
        raise HTTPException(422, "Persona de otra empresa")
    if payload.relationship == "subcontractor" and not (payload.parent_name or "").strip():
        raise HTTPException(422, "Indica el contratista principal")
    if "sworn_declaration" in payload.selected_codes and (
        payload.person_id or len(payload.selected_codes) > 1):
        raise HTTPException(422, "La declaración de ausencia de trabajadores exige un expediente de empresa separado")
    if not isinstance(payload.document_data, dict) or any(
        code not in DOCUMENT_BY_CODE or not isinstance(v, dict)
        for code, v in payload.document_data.items()):
        raise HTTPException(422, "Datos específicos inválidos")
    if payload.dossier_id:
        record = _locked_dossier(db, user, payload.dossier_id)
        if record.revision != payload.expected_revision:
            raise HTTPException(409, "La ficha fue modificada. Recarga antes de guardar")
        if (record.site_id, record.company_id, record.person_id, record.relationship) != (
            payload.site_id, payload.company_id, payload.person_id, payload.relationship):
            raise HTTPException(409, "No se permite reasignar un expediente a otra identidad")
    else:
        record = JavieraLocalDossier(org_id=user.org_id, site_id=site.id,
            company_id=company.id, person_id=payload.person_id,
            relationship=payload.relationship, updated_by=user.id)
        db.add(record)
    new_parent = (payload.parent_name or "").strip() or None
    shared = payload.shared
    document_data = payload.document_data
    if not payload.dossier_id and company.source_contractor_id:
        # Reutilizar datos de un expediente anterior de la misma identidad exacta,
        # sin vincular el nuevo expediente a tablas operativas ni alterar el original.
        person = _person(db, user, payload.person_id) if payload.person_id else None
        old_person_id = person.source_worker_id if person else None
        historic = db.scalar(select(JavieraDossier).where(
            JavieraDossier.org_id == user.org_id,
            JavieraDossier.site_id == site.id,
            JavieraDossier.employer_id == company.source_contractor_id,
            JavieraDossier.worker_id == old_person_id,
        ).order_by(JavieraDossier.updated_at.desc()).limit(1))
        if historic and isinstance(historic.data, dict):
            old_values = {key: historic.data[key] for key in
                          ("role", "employment_type", "contract", "event", "extra")
                          if key in historic.data}
            shared = {**old_values, **payload.shared}
            for section in ("contract", "event", "extra"):
                previous = old_values.get(section)
                current = payload.shared.get(section)
                if isinstance(previous, dict) and isinstance(current, dict):
                    shared[section] = {**previous, **current}
            audit(db, user, "javiera.legacy_fields_reused", historic.id)
    if payload.dossier_id:
        # El formulario actual solo envía los campos editados: conservar
        # otros antecedentes anteriores sin impedir nuevas correcciones.
        former = record.shared if isinstance(record.shared, dict) else {}
        shared = {**former, **shared}
        for section in ("contract", "event", "extra"):
            old_section, new_section = former.get(section), payload.shared.get(section)
            if isinstance(old_section, dict) and isinstance(new_section, dict):
                shared[section] = {**old_section, **new_section}
        document_data = _merge_document_data(record.document_data or {}, document_data)
        _safe_data({"shared": shared, "document_data": document_data})
        if (record.parent_name, record.shared, record.document_data, record.selected_codes) == (
                new_parent, shared, document_data, payload.selected_codes):
            return _dossier_dict(record, db, user)
        record.revision += 1
    record.parent_name = new_parent
    record.shared = shared
    record.document_data = document_data
    record.selected_codes = payload.selected_codes
    record.updated_by = user.id
    record.updated_at = utcnow()
    db.flush()
    audit(db, user, "javiera.local_dossier_saved", record.id)
    db.commit()
    return _dossier_dict(record, db, user)


@router.get("/dossiers")
def dossiers(site_id: str = "", user: User = Depends(administrator), db: Session = Depends(get_db)):
    q = select(JavieraLocalDossier).where(JavieraLocalDossier.org_id == user.org_id)
    if site_id:
        by_org(db, Worksite, site_id, user.org_id)
        q = q.where(JavieraLocalDossier.site_id == site_id)
    records = db.scalars(q.order_by(JavieraLocalDossier.updated_at.desc()).limit(100)).all()
    return [_dossier_dict(r, db, user) for r in records]


@router.get("/dossiers/lookup")
def lookup_dossier(site_id: str, company_id: str, person_id: str | None = None,
                   user: User = Depends(administrator), db: Session = Depends(get_db)):
    """Read-only recovery of the last exact worker dossier for the guided UI.

    No automatic identity creation, no operational writes and no cross-site
    fallback: a previous person's IRL must never populate another worker.
    """
    site = by_org(db, Worksite, site_id, user.org_id)
    company = _company(db, user, company_id)
    if company.site_id != site.id:
        raise HTTPException(422, "La empresa no corresponde a la obra seleccionada")
    if person_id and _person(db, user, person_id).company_id != company.id:
        raise HTTPException(422, "El trabajador no corresponde a esta empresa")
    latest = db.scalar(select(JavieraLocalDossier).where(
        JavieraLocalDossier.org_id == user.org_id,
        JavieraLocalDossier.site_id == site.id,
        JavieraLocalDossier.company_id == company.id,
        JavieraLocalDossier.person_id == person_id,
    ).order_by(JavieraLocalDossier.updated_at.desc()).limit(1))
    if latest is None:
        # An earlier GALANT dossier can prefill the screen without copying an
        # old operational identity, assigning a worker or issuing anything.
        if company.source_contractor_id:
            person = _person(db, user, person_id) if person_id else None
            worker_source = person.source_worker_id if person else None
            legacy = db.scalar(select(JavieraDossier).where(
                JavieraDossier.org_id == user.org_id,
                JavieraDossier.site_id == site.id,
                JavieraDossier.employer_id == company.source_contractor_id,
                JavieraDossier.worker_id == worker_source,
            ).order_by(JavieraDossier.updated_at.desc()).limit(1))
            if legacy and isinstance(legacy.data, dict):
                permitted = ("role", "contract", "event", "extra", "employment_type")
                return {"found": False, "dossier": None, "legacy_shared": {
                    key: legacy.data[key] for key in permitted if key in legacy.data
                }}
        return {"found": False, "dossier": None, "legacy_shared": None}
    return {"found": True, "dossier": _dossier_dict(latest, db, user),
            "legacy_shared": None}


@router.get("/dossiers/{ident}")
def get_dossier(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    return _dossier_dict(_dossier(db, user, ident), db, user)


@router.get("/dossiers/{ident}/eligibility")
def evaluate(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = _dossier(db, user, ident)
    docs = []
    for code in record.selected_codes:
        item, data, previous = _status(db, user, record, code)
        result = {**item, "requires_reissue_reason": bool(previous and item["can_issue"]),
                  "last_issue_id": previous.id if previous else None}
        docs.append(result)
    return {"documents": docs, "revision": record.revision}


@router.post("/dossiers/{ident}/preflight")
def preflight(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db),
              expected_revision: int | None = None, code: str | None = None):
    """Verify the actual PDF for each selected document before enabling actions."""
    record = _locked_dossier(db, user, ident)
    _assert_revision(record, expected_revision)
    if code is not None and code not in record.selected_codes:
        raise HTTPException(422, "El documento no pertenece a la selección del expediente")
    docs = []
    for code in ([code] if code else record.selected_codes):
        started = time.perf_counter()
        item, data, previous = _status(db, user, record, code)
        row = {**item, "requires_reissue_reason": bool(previous and item["can_issue"]),
               "last_issue_id": previous.id if previous else None}
        if row["can_issue"]:
            try:
                metrics = {}
                raw, template_revision, engine = _build_pdf(db, user, record, code, data, preview=False, metrics=metrics)
                row["template_revision"] = template_revision
                row["engine"] = engine
                row["workbook_sha256"] = metrics.get("workbook_sha256")
                row["quality"] = metrics.get("quality") or inspect_pdf(raw)
            except (HTTPException, LayoutError) as error:
                detail = error.detail if isinstance(error, HTTPException) else str(error)
                reason = detail if isinstance(detail, str) else str(
                    detail.get("reason") or detail.get("error") or "Error de plantilla")
                row.update(status="BLOQUEADO_PLANTILLA", can_issue=False,
                           can_preview=False, reason=reason,
                           blocking_errors=[reason])
            except Exception:
                row.update(status="ERROR_TEMPORAL", can_issue=False,
                           can_preview=False,
                           reason="No se pudo verificar el PDF. Intenta nuevamente o consulta al administrador.")
        row["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        docs.append(row)
    check = JavieraQualityCheck(org_id=user.org_id, dossier_id=record.id,
                                dossier_revision=record.revision, documents=docs, checked_by=user.id)
    db.add(check)
    db.commit()
    return {"documents": docs, "revision": record.revision, "check_id": check.id}


@router.get("/dossiers/{ident}/quality-history")
def quality_history(ident: str, limit: int = 20, offset: int = 0,
                    user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = _dossier(db, user, ident)
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(422, "Paginación inválida")
    checks = db.scalars(select(JavieraQualityCheck).where(
        JavieraQualityCheck.org_id == user.org_id, JavieraQualityCheck.dossier_id == record.id
    ).order_by(JavieraQualityCheck.created_at.desc(), JavieraQualityCheck.id.desc())
      .limit(limit).offset(offset)).all()
    return {"checks": [{"id": item.id, "revision": item.dossier_revision,
                         "created_at": item.created_at.replace(tzinfo=item.created_at.tzinfo or timezone.utc).isoformat(),
                         "documents": item.documents}
                        for item in checks]}


def _check_irl_pdf(code: str, raw: bytes) -> None:
    if code == "irl":
        try:
            verify_irl_print_layout(raw)
        except LayoutError as error:
            raise HTTPException(409, {"reason": str(error), "document": code}) from None


def _build_pdf(db, user, record, code, data, preview=False, metrics=None):
    # Único motor Excel publicado para el flujo documental y el sistema:
    # IRL paginado sin sobrescribir encabezados y sin usar filas heredadas.
    master = active_workbook(db, user.org_id, published=True, code=code)
    if master:
        try:
            pdf, report = cached_pdf(raw_for(master), code, data, user.org_id,
                                      root_for(user.org_id) / "pdf-cache", preview,
                                      reference=original_for(db, master),
                                      dossier_id=record.id, template_revision=master.revision)
            if metrics is not None:
                metrics.update(report)
                metrics["workbook_sha256"] = master.sha256
        except LayoutError as error:
            raise HTTPException(409, {"reason": str(error), "document": code,
                                      "cargo": str(data.get("role") or "")}) from None
        return pdf, master.revision, "workbook"
    layout = latest_layout(db, user.org_id, code)
    if layout:
        pdf = make_pdf(db, user, layout, data, preview=preview)
        _check_irl_pdf(code, pdf)
        return pdf, layout.revision, "excel"
    template = db.scalar(select(JavieraTemplate).where(
        JavieraTemplate.org_id == user.org_id, JavieraTemplate.code == code))
    if not template or template.published_version <= 0 or not template.body:
        raise HTTPException(409, "Plantilla no aprobada")
    output = render_tokens(template.body, data)
    if code in {"pts", "irl", "pts_receipt"}:
        kind = "IRL" if code == "irl" else "PTS"
        cargo = normalize_cargo(data.get("role"))
        matrix = latest_approved_matrix(db, user.org_id, kind, cargo)
        if not matrix:
            raise HTTPException(409, "Matriz preventiva no aprobada")
        if code != "pts_receipt":
            output += "\n\n" + kind + " · " + matrix.cargo + " · Revisión " + str(matrix.revision)
            for index, section in enumerate(matrix.sections, 1):
                output += "\n\n" + str(index) + ". " + str(section)
    pdf = pdf_for(template.title, output, preview, template.layout)
    _check_irl_pdf(code, pdf)
    return pdf, template.published_version, "structured"


@router.post("/preview")
def preview(payload: PreviewInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = _locked_dossier(db, user, payload.dossier_id)
    _assert_revision(record, payload.expected_revision)
    if payload.code not in record.selected_codes:
        raise HTTPException(422, "Selecciona el documento primero")
    item, data, _ = _status(db, user, record, payload.code)
    if not item["can_issue"]:
        raise HTTPException(409, {"reason": item["reason"], "missing_fields": item["missing_fields"],
                                  "errors": item["blocking_errors"], "status": item["status"]})
    started = time.perf_counter()
    metrics = {}
    raw, _, _ = _build_pdf(db, user, record, payload.code, data, preview=True, metrics=metrics)
    return Response(content=raw, media_type="application/pdf",
                    headers={"Cache-Control": "no-store",
                             "X-Galant-Cache": "hit" if metrics.get("cache_hit") or metrics.get("preview_source_cache_hit") else "miss",
                             "X-Galant-Elapsed-Ms": str(round((time.perf_counter()-started)*1000, 2))})


def _store(db, user, record, code, reason="", expected_revision=None):
    record = _locked_dossier(db, user, record.id)
    _assert_revision(record, expected_revision)
    if code not in record.selected_codes:
        raise HTTPException(409, "El documento ya no está seleccionado. Vuelve a verificar.")
    item, data, previous = _status(db, user, record, code)
    if not item["can_issue"]:
        return {"code": code, "ok": False, "reason": item["reason"] or item["status"],
                "missing_fields": item["missing_fields"], "errors": item["blocking_errors"]}
    layout = latest_layout(db, user.org_id, code)
    template = template_data(db, user.org_id).get(code) or {}
    master = active_workbook(db, user.org_id, published=True, code=code)
    revision = master.revision if master else (
        layout.revision if layout else template.get("published_version", 0))
    source = "workbook" if master else "excel" if layout else "structured"
    # El hash incluye la fuente exacta, no solo el número de revisión del
    # editor viejo. Así una corrección del Excel no devuelve un PDF obsoleto.
    source_hash = master.sha256 if master else (
        layout.workbook_sha256 if layout else
        hashlib.sha256(str(template).encode("utf-8")).hexdigest())
    signature = hashlib.sha256(json.dumps(
        {"data": data, "template": revision, "source": source,
         "source_hash": source_hash,
         "engine_revision": IRL_PDF_ENGINE_REVISION if code == "irl" else None},
        ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    all_issued = db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id,
        JavieraLocalIssue.dossier_id == record.id,
        JavieraLocalIssue.code == code).order_by(JavieraLocalIssue.issued_at.desc())).all()
    for old in all_issued:
        if old.snapshot.get("signature") == signature and (old.snapshot.get("conversion") or {}).get("quality_revision") == QUALITY_REVISION:
            _file(db, user, old.id)
            return {"code": code, "ok": True, "id": old.id, "reused": True,
                    "cache_hit": True}
    if all_issued and len(reason.strip()) < 20:
        # No pedir una aprobación adicional para una regeneración cuyo
        # fingerprint ya demuestra datos o formato publicado distintos.
        # El motivo técnico queda registrado sin fingir una firma nueva.
        reason = "Nueva generación por cambios en datos o versión de plantilla publicada"
    metrics = {}
    raw, revision, source = _build_pdf(db, user, record, code, data,
                                       preview=False, metrics=metrics)
    try:
        quality = metrics.get("quality") or inspect_pdf(raw)
    except LayoutError as exc:
        raise HTTPException(409, str(exc)) from None
    folder = settings().document_dir / user.org_id / "javiera-v166" / record.id
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError:
        raise HTTPException(
            503, "No se puede preparar el almacenamiento privado de PDF. "
                 "Revisar permisos o espacio disponible en el servidor."
        ) from None
    ident = str(uuid4())
    path = folder / (ident + ".pdf")
    try:
        with path.open("xb") as writer:
            writer.write(raw)
        path.chmod(0o600)
        row = JavieraLocalIssue(id=ident, org_id=user.org_id,
            dossier_id=record.id, code=code, dossier_revision=record.revision,
            template_revision=revision,
            snapshot={"data": data, "signature": signature, "source": source,
                      "conversion": {"cache_hit": metrics.get("cache_hit"),
                                     "elapsed_ms": metrics.get("elapsed_ms"),
                                     "engine": metrics.get("engine"),
                                     "quality_revision": QUALITY_REVISION,
                                     "quality": quality}},
            sha256=hashlib.sha256(raw).hexdigest(), storage_path=str(path),
            issued_by=user.id, reissue_reason=reason.strip() or None)
        db.add(row)
        audit(db, user, "javiera.local_pdf_issued", ident)
        db.commit()
        return {"code": code, "ok": True, "id": ident, "reused": False,
                "cache_hit": bool(metrics.get("cache_hit"))}
    except OSError:
        db.rollback()
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(
            503, "No se pudo guardar el PDF en el almacenamiento privado. "
                 "Revisar permisos o capacidad del servidor."
        ) from None
    except Exception:
        db.rollback()
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _file(db, user, ident):
    row = by_org(db, JavieraLocalIssue, ident, user.org_id)
    safe = (settings().document_dir / user.org_id / "javiera-v166").resolve()
    path = Path(row.storage_path).resolve()
    if not path.is_relative_to(safe) or not path.is_file():
        raise HTTPException(404, "PDF privado no disponible")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row.sha256:
        raise HTTPException(409, "El PDF histórico cambió; revisar integridad antes de descargar")
    return row, path


@router.post("/issue")
def issue_one(payload: PreviewInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = _dossier(db, user, payload.dossier_id)
    if payload.code not in record.selected_codes:
        raise HTTPException(422, "Selecciona el documento primero")
    result = _store(db, user, record, payload.code, expected_revision=payload.expected_revision)
    if not result["ok"]:
        raise HTTPException(409, {"reason": result["reason"],
                                  "missing_fields": result.get("missing_fields", []),
                                  "errors": result.get("errors", [])})
    return result


def _page_fingerprints(document):
    """Ordered page signatures: paper, text, rotation and rendered appearance."""
    signatures = []
    for page in document:
        rect = page.rect
        pixmap = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5), colorspace=fitz.csRGB, alpha=False)
        signatures.append((round(rect.width, 3), round(rect.height, 3), page.rotation,
                           hashlib.sha256(page.get_text().encode("utf-8")).hexdigest(),
                           pixmap.width, pixmap.height, hashlib.sha256(pixmap.samples).hexdigest()))
    return signatures


def _package_fingerprints(db, user, dossier_id, results):
    expected = []
    for result in results:
        if not result.get("ok"):
            continue
        issue, path = _file(db, user, result["id"])
        if issue.dossier_id != dossier_id or issue.code != result["code"]:
            raise LayoutError("El documento individual no corresponde al paquete")
        source = path.read_bytes()
        if hashlib.sha256(source).hexdigest() != issue.sha256:
            raise LayoutError("El PDF individual no coincide con su huella")
        with fitz.open(stream=source, filetype="pdf") as original:
            expected.extend(_page_fingerprints(original))
    return expected


@router.post("/issue/batch")
def issue_batch(payload: BatchInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    record = _dossier(db, user, payload.dossier_id)
    _only_codes(payload.codes)
    _assert_revision(record, payload.expected_revision)
    if any(c not in record.selected_codes for c in payload.codes):
        raise HTTPException(422, "Los documentos deben estar seleccionados en el expediente")
    results = []
    for code in payload.codes:
        try:
            results.append(_store(db, user, record, code, payload.reissue_reasons.get(code, ""),
                                  expected_revision=payload.expected_revision))
        except HTTPException as exc:
            db.rollback()
            result = exc.detail if isinstance(exc.detail, str) else exc.detail.get("reason", "Documento bloqueado")
            results.append({"code": code, "ok": False, "reason": result})
        except Exception:
            db.rollback()
            results.append({"code": code, "ok": False, "reason": "Error técnico de emisión. Revisar logs del servidor."})
    batch = JavieraLocalBatch(org_id=user.org_id, dossier_id=record.id,
        codes=payload.codes, results=results, created_by=user.id)
    db.add(batch)
    db.flush()
    success = [r["id"] for r in results if r["ok"]]
    package_error = None
    if success:
        filename = None
        try:
            output = fitz.open()
            try:
                expected = []
                for ident in success:
                    issue, path = _file(db, user, ident)
                    source_bytes = path.read_bytes()
                    if hashlib.sha256(source_bytes).hexdigest() != issue.sha256:
                        raise LayoutError("El PDF individual no coincide con su huella")
                    if issue.dossier_id != record.id:
                        raise LayoutError("El documento individual no corresponde al expediente")
                    with fitz.open(stream=source_bytes, filetype="pdf") as original:
                        expected.extend(_page_fingerprints(original))
                        output.insert_pdf(original)
                folder = settings().document_dir / user.org_id / "javiera-v166" / record.id
                folder.mkdir(parents=True, exist_ok=True, mode=0o700)
                filename = folder / ("paquete-" + batch.id + ".pdf")
                package = output.tobytes(garbage=4, deflate=True)
                with fitz.open(stream=package, filetype="pdf") as checked:
                    if _page_fingerprints(checked) != expected:
                        raise LayoutError("El paquete PDF difiere de sus documentos originales")
                with filename.open("xb") as writer:
                    writer.write(package)
                filename.chmod(0o600)
                batch.storage_path = str(filename)
                # Persist the exact package digest in existing JSON metadata; no schema migration.
                first = next(i for i, result in enumerate(results) if result["ok"])
                batch.results = [{**result, "package_sha256": hashlib.sha256(package).hexdigest()}
                                 if index == first else dict(result)
                                 for index, result in enumerate(results)]
            finally:
                output.close()
        except Exception:
            if filename is not None:
                filename.unlink(missing_ok=True)
            package_error = ("Los documentos individuales quedaron guardados, pero no fue "
                             "posible combinar el paquete PDF. Descárgalos por separado.")
    audit(db, user, "javiera.local_batch_created", batch.id)
    db.commit()
    return {"id": batch.id, "results": results, "total": len(results),
            "issued": len(success), "failed": len(results) - len(success),
            "package_error": package_error,
            "pdf_url": ("/api/v1/javiera/v166/batches/" + batch.id + "/pdf")
                       if batch.storage_path else None}


@router.get("/batches/{ident}/pdf")
def batch_pdf(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = by_org(db, JavieraLocalBatch, ident, user.org_id)
    safe = (settings().document_dir / user.org_id / "javiera-v166").resolve()
    path = Path(row.storage_path).resolve() if row.storage_path else None
    if not path or not path.is_relative_to(safe) or not path.is_file():
        raise HTTPException(404, "Paquete PDF no disponible")
    try:
        raw = path.read_bytes()
        digest = next((r.get("package_sha256") for r in row.results if r.get("package_sha256")), None)
        if digest:
            if hashlib.sha256(raw).hexdigest() != digest:
                raise LayoutError("El paquete PDF cambió")
        else:
            # Older packages have no digest. Verify their ordered pages against
            # immutable issued documents rather than trust the file name.
            expected = _package_fingerprints(db, user, row.dossier_id, row.results)
            with fitz.open(stream=raw, filetype="pdf") as package:
                if not expected or _page_fingerprints(package) != expected:
                    raise LayoutError("El paquete histórico difiere de sus documentos originales")
    except (LayoutError, OSError, RuntimeError, ValueError, KeyError, HTTPException):
        raise HTTPException(409, "No se pudo comprobar la integridad del paquete. Revisa los documentos individuales.") from None
    first = next((r.get("id") for r in row.results if r.get("ok") and r.get("id")), None)
    individual = db.get(JavieraLocalIssue, first) if first else None
    content = (individual.snapshot or {}).get("content") if individual and individual.org_id == user.org_id else {}
    dossier = _dossier(db, user, row.dossier_id)
    name = _dossier_dict(dossier, db, user)
    filename = document_filename("", content, batch=True, fallback=name["person_name"] or name["company_name"])
    return Response(content=raw, media_type="application/pdf",
                    headers={"Content-Disposition": inline_disposition(filename),
                             "Cache-Control": "no-store"})


@router.get("/issues/{ident}/pdf")
def issued_pdf(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row, path = _file(db, user, ident)
    if row.code == "irl":
        try:
            verify_irl_print_layout(path.read_bytes())
        except LayoutError as error:
            raise HTTPException(409, "El IRL histórico necesita regenerarse. " + str(error)) from None
    doc = (row.snapshot or {}).get("content") or {}
    name = _dossier_dict(_dossier(db, user, row.dossier_id), db, user)
    return FileResponse(path, media_type="application/pdf",
                        filename=document_filename(row.code, doc, fallback=name["person_name"] or name["company_name"]),
                        content_disposition_type="inline", headers={"Cache-Control": "no-store"})


def history_identity(snapshot: dict | None) -> dict:
    """Identify the PDF from its immutable snapshot, never from the current worker profile."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    content = snapshot.get("content") or {}
    content = content if isinstance(content, dict) else {}
    values = content.get("values") or {}
    values = values if isinstance(values, dict) else {}
    data = snapshot.get("data") or {}
    data = data if isinstance(data, dict) else {}

    def field(key: str) -> str:
        section, name = key.split(".", 1)
        nested = data.get(section)
        value = values.get(key) or (nested.get(name) if isinstance(nested, dict) else "")
        return value.strip() if isinstance(value, str) else ""

    return {"person_name": field("worker.name"), "person_rut": field("worker.rut"),
            "company_name": field("employer.name"), "company_rut": field("employer.rut"),
            "site_name": field("site.name")}


@router.get("/history")
def history(dossier_id: str = "", page: int = 1, user: User = Depends(administrator),
            db: Session = Depends(get_db)):
    if page < 1 or page > 100000:
        raise HTTPException(422, "Página inválida")
    size = 100
    offset = (page - 1) * size
    query = select(JavieraLocalIssue).where(JavieraLocalIssue.org_id == user.org_id)
    batches = select(JavieraLocalBatch).where(JavieraLocalBatch.org_id == user.org_id)
    if dossier_id:
        _dossier(db, user, dossier_id)
        query = query.where(JavieraLocalIssue.dossier_id == dossier_id)
        batches = batches.where(JavieraLocalBatch.dossier_id == dossier_id)
    issues = db.scalars(query.order_by(JavieraLocalIssue.issued_at.desc(), JavieraLocalIssue.id.desc()).offset(offset).limit(size + 1)).all()
    groups = db.scalars(batches.order_by(JavieraLocalBatch.created_at.desc(), JavieraLocalBatch.id.desc()).offset(offset).limit(size + 1)).all()
    legacy = [] if dossier_id else db.scalars(select(JavieraIssue).where(
        JavieraIssue.org_id == user.org_id
    ).order_by(JavieraIssue.issued_at.desc(), JavieraIssue.id.desc()).offset(offset).limit(size + 1)).all()
    more = any(len(rows) > size for rows in (issues, groups, legacy))
    issues, groups, legacy = issues[:size], groups[:size], legacy[:size]
    first_ids = {b.id: next((r.get("id") for r in b.results if r.get("ok") and r.get("id")), None)
                 for b in groups}
    batch_issue_ids = {ident for ident in first_ids.values() if ident}
    batch_issues = {i.id: i for i in db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id, JavieraLocalIssue.id.in_(batch_issue_ids))).all()} if batch_issue_ids else {}
    return {"has_more": more, "page": page, "legacy_issues": [
        {"id": item.id, "code": item.code, "issued_at": item.issued_at.isoformat(),
         "sha256": item.sha256, **history_identity(item.snapshot)} for item in legacy
    ],
            "issues": [{"id": r.id, "dossier_id": r.dossier_id, "code": r.code,
                         "issued_at": r.issued_at.isoformat(), "sha256": r.sha256,
                         "template_revision": r.template_revision, "issued_by": r.issued_by,
                         "reissue_reason": r.reissue_reason, **history_identity(r.snapshot)} for r in issues],
            "batches": [{"id": b.id, "dossier_id": b.dossier_id,
                         "codes": b.codes, "results": b.results,
                         "created_at": b.created_at.isoformat(),
                         "has_pdf": bool(b.storage_path),
                         **history_identity(batch_issues[first_ids[b.id]].snapshot
                                            if first_ids[b.id] in batch_issues else None)} for b in groups]}
