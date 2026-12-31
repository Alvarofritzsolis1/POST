"""GALANT JAVIERA v16.6 - separate documentary workflow.

Only reads operational companies and workers. All writes stay in
javiera_local_* tables; a documentary person never joins the active workforce.
"""
from __future__ import annotations

import hashlib
import time
from datetime import timezone
from .javiera_document_quality import LayoutError, verify_irl_print_layout
import json
from pathlib import Path
from tempfile import SpooledTemporaryFile
from zipfile import ZipFile, ZIP_STORED

import fitz
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .javiera_logic import DOCUMENT_BY_CODE
from .javiera_filenames import snapshot_filename, inline_disposition
from .javiera_models import JavieraIssue, JavieraDossier
from .models import AuditEvent
from .db import get_db
from .javiera_document_scope import author_allowed, draft_scope, private_scope
from .javiera_v166_models import (
    JavieraLocalCompany, JavieraLocalPerson, JavieraLocalDossier,
    JavieraLocalIssue, JavieraLocalBatch, JavieraQualityCheck,
)
from .models import User, utcnow
from .ops_models import Contractor, ContractorWorksite, Worker, WorkerAssignment, Worksite
from .security import javiera_access

router = APIRouter(prefix="/api/v1/javiera/v166", tags=["Javiera · Expedientes"])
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
            user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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



@router.post("/companies")
def save_company(payload: CompanyInput, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
def save_person(payload: PersonInput, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
                    user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
                   user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
def refresh_company_source(ident: str, user: User = Depends(javiera_access),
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
def refresh_person_source(ident: str, user: User = Depends(javiera_access),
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
def save_dossier(payload: DossierInput, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
def dossiers(site_id: str = "", user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    q = select(JavieraLocalDossier).where(JavieraLocalDossier.org_id == user.org_id)
    if site_id:
        by_org(db, Worksite, site_id, user.org_id)
        q = q.where(JavieraLocalDossier.site_id == site_id)
    records = db.scalars(q.order_by(JavieraLocalDossier.updated_at.desc()).limit(100)).all()
    return [_dossier_dict(r, db, user) for r in records]


@router.get("/dossiers/lookup")
def lookup_dossier(site_id: str, company_id: str, person_id: str | None = None,
                   user: User = Depends(javiera_access), db: Session = Depends(get_db)):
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
def get_dossier(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    return _dossier_dict(_dossier(db, user, ident), db, user)


def _file(db, user, ident):
    row = by_org(db, JavieraLocalIssue, ident, user.org_id)
    if not author_allowed(user, row.issued_by):
        raise HTTPException(404, "Registro no encontrado")
    safe = (settings().document_dir / user.org_id / "javiera-v166").resolve()
    path = Path(row.storage_path).resolve()
    if not path.is_relative_to(safe) or not path.is_file():
        raise HTTPException(404, "PDF privado no disponible")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row.sha256:
        raise HTTPException(409, "El PDF histórico cambió; revisar integridad antes de descargar")
    return row, path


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
            raise ValueError("El documento individual no corresponde al paquete")
        source = path.read_bytes()
        if hashlib.sha256(source).hexdigest() != issue.sha256:
            raise ValueError("El PDF individual no coincide con su huella")
        with fitz.open(stream=source, filetype="pdf") as original:
            expected.extend(_page_fingerprints(original))
    return expected


def _batch_allowed(db, user, row):
    if user.role == "admin":
        return True
    if row.created_by != user.id:
        return False
    ids = {r.get("id") for r in row.results if r.get("ok")}
    if not ids:
        return False
    allowed = set(db.scalars(select(JavieraLocalIssue.id).where(
        JavieraLocalIssue.org_id == user.org_id, JavieraLocalIssue.dossier_id == row.dossier_id,
        JavieraLocalIssue.issued_by == user.id, JavieraLocalIssue.id.in_(ids)
    )))
    return ids == allowed


@router.get("/batches/{ident}/pdf")
def batch_pdf(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    row = by_org(db, JavieraLocalBatch, ident, user.org_id)
    if not _batch_allowed(db, user, row):
        raise HTTPException(404, "Registro no encontrado")
    safe = (settings().document_dir / user.org_id / "javiera-v166").resolve()
    path = Path(row.storage_path).resolve() if row.storage_path else None
    if not path or not path.is_relative_to(safe) or not path.is_file():
        raise HTTPException(404, "Paquete PDF no disponible")
    try:
        raw = path.read_bytes()
        digest = next((r.get("package_sha256") for r in row.results if r.get("package_sha256")), None)
        if digest:
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("El paquete PDF cambió")
        else:
            # Older packages have no digest. Verify their ordered pages against
            # immutable issued documents rather than trust the file name.
            expected = _package_fingerprints(db, user, row.dossier_id, row.results)
            with fitz.open(stream=raw, filetype="pdf") as package:
                if not expected or _page_fingerprints(package) != expected:
                    raise ValueError("El paquete histórico difiere de sus documentos originales")
    except (ValueError, OSError, RuntimeError, KeyError, HTTPException):
        raise HTTPException(409, "No se pudo comprobar la integridad del paquete. Revisa los documentos individuales.") from None
    first = next((r for r in row.results if r.get("ok") and r.get("id")), None)
    individual = db.scalar(select(JavieraLocalIssue).where(
        JavieraLocalIssue.id == first["id"], JavieraLocalIssue.org_id == user.org_id,
        JavieraLocalIssue.dossier_id == row.dossier_id, JavieraLocalIssue.code == first.get("code")
    )) if first else None
    filename = snapshot_filename("", individual.snapshot if individual else {}, batch=True)
    return Response(content=raw, media_type="application/pdf",
                    headers={"Content-Disposition": inline_disposition(filename),
                             "Cache-Control": "no-store"})


@router.get("/issues/{ident}/pdf")
def issued_pdf(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    row, path = _file(db, user, ident)
    if row.code == "irl" and (row.snapshot or {}).get("source") != "native":
        try:
            verify_irl_print_layout(path.read_bytes())
        except LayoutError as error:
            raise HTTPException(409, "El IRL histórico necesita regenerarse. " + str(error)) from None
    return FileResponse(path, media_type="application/pdf",
                        filename=snapshot_filename(row.code, row.snapshot),
                        content_disposition_type="inline", headers={"Cache-Control": "no-store"})


class DownloadIssues(Strict):
    ids: list[str] = Field(min_length=1, max_length=300)
    format: str = Field(default="zip", pattern="^(zip|pdf)$")


@router.post("/issues/download")
def download_issues(payload: DownloadIssues, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    """Download only explicitly authorized immutable individual PDFs, across dossiers."""
    if len(set(payload.ids)) != len(payload.ids) or any(not ident or len(ident) > 100 for ident in payload.ids):
        raise HTTPException(422, "Selecciona documentos distintos y válidos.")
    if payload.format == "pdf":
        return _combined_issue_pdf(payload.ids, db, user)
    archive = SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    total = 0
    try:
        with ZipFile(archive, mode="w", compression=ZIP_STORED) as bundle:
            for index, ident in enumerate(payload.ids, 1):
                row, path = _file(db, user, ident)
                total += path.stat().st_size
                if total > 512 * 1024 * 1024:
                    raise HTTPException(413, "El paquete supera 512 MB. Descarga los documentos en grupos más pequeños.")
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != row.sha256:
                    raise HTTPException(409, "Un PDF histórico cambió. No se generó el paquete.")
                if row.code == "irl" and (row.snapshot or {}).get("source") != "native":
                    try:
                        verify_irl_print_layout(raw)
                    except LayoutError as error:
                        raise HTTPException(409, "Un IRL histórico necesita regenerarse.") from error
                # Numbered, server-generated safe names prevent duplicates and path traversal.
                name = Path(snapshot_filename(row.code, row.snapshot)).name.replace("\\", "_")
                bundle.writestr(f"{index:03d} - {name}", raw)
        size = archive.tell()
        archive.seek(0)
    except BaseException:
        archive.close()
        raise

    def chunks():
        try:
            while chunk := archive.read(65536):
                yield chunk
        finally:
            archive.close()

    return StreamingResponse(chunks(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="JAVIERA-documentos.zip"',
        "Content-Length": str(size), "Cache-Control": "no-store",
    })


def _combined_issue_pdf(ids, db, user):
    """Preserve all immutable pages in selection order, with the same scope and hash guard as ZIP."""
    import fitz
    total = 0
    with fitz.open() as combined:
        for ident in ids:
            row, path = _file(db, user, ident)
            total += path.stat().st_size
            if total > 512 * 1024 * 1024:
                raise HTTPException(413, "Imprime los documentos en grupos más pequeños.")
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != row.sha256:
                raise HTTPException(409, "Un PDF histórico cambió.")
            if row.code == "irl" and (row.snapshot or {}).get("source") != "native":
                try:
                    verify_irl_print_layout(raw)
                except LayoutError as error:
                    raise HTTPException(409, "Un IRL histórico necesita regenerarse.") from error
            try:
                with fitz.open(stream=raw, filetype="pdf") as part:
                    if not part.page_count or part.needs_pass:
                        raise ValueError("PDF vacío o protegido")
                    if combined.page_count + part.page_count > 3000:
                        raise HTTPException(413, "Imprime en grupos de hasta 3000 páginas.")
                    combined.insert_pdf(part)
            except (ValueError, RuntimeError) as error:
                raise HTTPException(409, "Un PDF histórico no se puede abrir.") from error
        data = combined.tobytes(garbage=3, deflate=True)
    return Response(content=data, media_type="application/pdf", headers={
        "Content-Disposition": 'inline; filename="JAVIERA-impresion.pdf"',
        "Cache-Control": "no-store",
    })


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
def history(dossier_id: str = "", page: int = 1, user: User = Depends(javiera_access),
            db: Session = Depends(get_db)):
    if page < 1 or page > 100000:
        raise HTTPException(422, "Página inválida")
    size = 100
    offset = (page - 1) * size
    query = select(JavieraLocalIssue).where(JavieraLocalIssue.org_id == user.org_id, private_scope(user, JavieraLocalIssue.issued_by))
    batches = select(JavieraLocalBatch).where(JavieraLocalBatch.org_id == user.org_id, private_scope(user, JavieraLocalBatch.created_by))
    if dossier_id:
        _dossier(db, user, dossier_id)
        query = query.where(JavieraLocalIssue.dossier_id == dossier_id)
        batches = batches.where(JavieraLocalBatch.dossier_id == dossier_id)
    issues = db.scalars(query.order_by(JavieraLocalIssue.issued_at.desc(), JavieraLocalIssue.id.desc()).offset(offset).limit(size + 1)).all()
    groups = db.scalars(batches.order_by(JavieraLocalBatch.created_at.desc(), JavieraLocalBatch.id.desc()).offset(offset).limit(size + 1)).all()
    legacy = [] if dossier_id else db.scalars(select(JavieraIssue).where(
        JavieraIssue.org_id == user.org_id, private_scope(user, JavieraIssue.issued_by)
    ).order_by(JavieraIssue.issued_at.desc(), JavieraIssue.id.desc()).offset(offset).limit(size + 1)).all()
    more = any(len(rows) > size for rows in (issues, groups, legacy))
    issues, groups, legacy = issues[:size], groups[:size], legacy[:size]
    groups = [b for b in groups if _batch_allowed(db, user, b)]
    actor_ids = {r.issued_by for r in [*issues, *legacy]} | {b.created_by for b in groups}
    actors = {u.id: u.email for u in db.scalars(select(User).where(
        User.org_id == user.org_id, User.id.in_(actor_ids)
    ))} if actor_ids and user.role == "admin" else {}

    def actor(ident):
        return {"issued_by": ident, "issued_by_name": actors.get(ident, "")}

    first_ids = {b.id: next((r.get("id") for r in b.results if r.get("ok") and r.get("id")), None)
                 for b in groups}
    batch_issue_ids = {ident for ident in first_ids.values() if ident}
    batch_issues = {i.id: i for i in db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id, JavieraLocalIssue.id.in_(batch_issue_ids))).all()} if batch_issue_ids else {}
    return {"scope": "all" if user.role == "admin" else "mine", "has_more": more, "page": page, "legacy_issues": [
        {"id": item.id, "code": item.code, "issued_at": item.issued_at.isoformat(),
         "sha256": item.sha256, **actor(item.issued_by), **history_identity(item.snapshot)} for item in legacy
    ],
            "issues": [{"id": r.id, "dossier_id": r.dossier_id, "code": r.code,
                         "issued_at": r.issued_at.isoformat(), "sha256": r.sha256,
                         "template_revision": r.template_revision, **actor(r.issued_by),
                         "reissue_reason": r.reissue_reason, **history_identity(r.snapshot)} for r in issues],
            "batches": [{"id": b.id, "dossier_id": b.dossier_id,
                         "codes": b.codes, "results": b.results,
                         "created_at": b.created_at.isoformat(),
                         "has_pdf": bool(b.storage_path), **actor(b.created_by),
                         **history_identity(batch_issues[first_ids[b.id]].snapshot
                                            if first_ids[b.id] in batch_issues else None)} for b in groups]}


def audit(db: Session, user: User, action: str, resource: str):
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                      action=action, resource_id=resource))


def by_org(db: Session, cls, ident: str, org: str):
    result = db.get(cls, ident)
    if result is None or result.org_id != org:
        raise HTTPException(404, "Registro no encontrado")
    return result



archive = APIRouter(prefix="/api/v1/javiera")


@archive.get("/issued/{issue_id}/pdf")
def archived_pdf(issue_id: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    item = by_org(db, JavieraIssue, issue_id, user.org_id)
    if not author_allowed(user, item.issued_by):
        raise HTTPException(404, "Registro no encontrado")
    path = Path(item.storage_path)
    allowed = (settings().document_dir / user.org_id / "javiera").resolve()
    if not path.resolve().is_relative_to(allowed) or not path.is_file():
        raise HTTPException(404, "PDF no disponible")
    return FileResponse(path, media_type="application/pdf",
                        filename="GALANT-JAVIERA-" + item.code + ".pdf",
                        content_disposition_type="inline",
                        headers={"Cache-Control": "no-store"})

def _availability(db, user, record, code, *, print_check=False):
    from .javiera_studio_models import JavieraStudioDraft
    from .javiera_emission import validate
    from .javiera_studio import render_draft

    draft = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == record.id,
        JavieraStudioDraft.code == code, draft_scope(user)).order_by(JavieraStudioDraft.updated_at.desc(), JavieraStudioDraft.id.desc()))
    item = {"code": code, "can_issue": False, "can_preview": False}
    if not draft:
        item["reason"] = ("Falta documentar la ausencia de trabajadores." if code == "sworn_declaration"
                          else "Prepara el documento en el expediente.")
        return item
    item.update(draft_id=draft.id, revision=draft.revision)
    try:
        content = validate(db, user, draft, record)
        if print_check:
            render_draft(code, content)
    except HTTPException as exc:
        item["reason"] = str(exc.detail)
    except (ValueError, RuntimeError):
        item["reason"] = "No se pudo imprimir el contenido completo."
    else:
        item.update(can_issue=True, can_preview=True, reason="")
    return item


@router.get("/dossiers/{ident}/eligibility")
def evaluate(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    record = _dossier(db, user, ident)
    return {"documents": [_availability(db, user, record, code) for code in record.selected_codes],
            "revision": record.revision}


@router.post("/dossiers/{ident}/preflight")
def preflight(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db),
              expected_revision: int | None = None, code: str | None = None):
    """Verify the actual PDF for each selected document before enabling actions."""
    record = _locked_dossier(db, user, ident)
    _assert_revision(record, expected_revision)
    if code is not None and code not in record.selected_codes:
        raise HTTPException(422, "El documento no pertenece a la selección del expediente")
    docs = []
    for code in ([code] if code else record.selected_codes):
        started = time.perf_counter()
        row = _availability(db, user, record, code, print_check=True)
        row["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        docs.append(row)
    check = JavieraQualityCheck(org_id=user.org_id, dossier_id=record.id,
                                dossier_revision=record.revision, documents=docs, checked_by=user.id)
    db.add(check)
    db.commit()
    return {"documents": docs, "revision": record.revision, "check_id": check.id}


@router.get("/dossiers/{ident}/quality-history")
def quality_history(ident: str, limit: int = 20, offset: int = 0,
                    user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    record = _dossier(db, user, ident)
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(422, "Paginación inválida")
    checks = db.scalars(select(JavieraQualityCheck).where(
        JavieraQualityCheck.org_id == user.org_id, JavieraQualityCheck.dossier_id == record.id,
        private_scope(user, JavieraQualityCheck.checked_by)
    ).order_by(JavieraQualityCheck.created_at.desc(), JavieraQualityCheck.id.desc())
      .limit(limit).offset(offset)).all()
    return {"checks": [{"id": item.id, "revision": item.dossier_revision,
                         "created_at": item.created_at.replace(tzinfo=item.created_at.tzinfo or timezone.utc).isoformat(),
                         "documents": item.documents}
                        for item in checks]}


