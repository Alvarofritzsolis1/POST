"""Contractor-only induction; never create or infer a worker or signed event."""
from datetime import date, datetime
from hashlib import sha256
from uuid import uuid4
import re
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .config import settings
from .javiera_filenames import document_filename, inline_disposition
from .javiera_contractor_induction import FIELDS, InductionDataError, render_contractor_induction
from .javiera_logic import rut_valid
from .javiera_v166_models import JavieraLocalCompany, JavieraLocalDossier, JavieraLocalIssue
from .models import AuditEvent, Organization, User, utcnow
from .javiera_studio_models import JavieraWorksiteSettings
from .ops_models import Contractor, ContractorWorksite, Worksite
from .platform_models import ContractorDetails
from .security import administrator, javiera_access

router = APIRouter(prefix="/contractor-induction")


def get_site(db, user, ident):
    site = db.scalar(select(Worksite).where(Worksite.id == ident, Worksite.org_id == user.org_id))
    if site is None:
        raise HTTPException(404, "Obra no encontrada.")
    return site


def linked_contractors(db, user, site):
    return select(Contractor).join(ContractorWorksite,
        ContractorWorksite.contractor_id == Contractor.id).where(
        Contractor.org_id == user.org_id, ContractorWorksite.org_id == user.org_id,
        ContractorWorksite.worksite_id == site.id)


def get_contractor(db, user, site, ident):
    contractor = db.scalar(linked_contractors(db, user, site).where(Contractor.id == ident))
    if contractor is None:
        raise HTTPException(404, "Contratista no vinculado a esta obra.")
    return contractor


def local_companies(db, user, site):
    return db.scalars(select(JavieraLocalCompany).where(
        JavieraLocalCompany.org_id == user.org_id, JavieraLocalCompany.site_id == site.id)).all()


def as_dict(value):
    return value if isinstance(value, dict) else {}


def clean(value):
    return value.strip() if isinstance(value, str) else ""


def documentary_address(db, user, site):
    # Worksite.public_area is a broad recruitment area, NOT a street address.
    # Reuse only a unique, explicitly saved exact-site document address.
    values = set()
    for row in local_companies(db, user, site):
        details = as_dict(row.details)
        defaults = as_dict(details.get("javiera_document_defaults"))
        for value in (details.get("site_address"), defaults.get("extra.site_address")):
            if clean(value):
                values.add(clean(value))
    return next(iter(values)) if len(values) == 1 else ""


def configured_worksite(db, org_id, site_id):
    return db.scalar(select(JavieraWorksiteSettings).where(
        JavieraWorksiteSettings.site_id == site_id, JavieraWorksiteSettings.org_id == org_id))


def worksite_document_defaults(db, org_id, site_id):
    row = configured_worksite(db, org_id, site_id)
    if row is None:
        return {}
    return {"site_address": row.address, "principal_company": row.principal_company,
            "principal_rut": row.principal_rut}


def site_document_context(db, user, site):
    """Canonical, organization-scoped context for every new JAVIERA document."""
    row = configured_worksite(db, user.org_id, site.id)
    return {"site_address": row.address if row is not None else documentary_address(db, user, site),
            "principal_company": row.principal_company if row is not None else "",
            "principal_rut": row.principal_rut if row is not None else ""}


def saved_address(db, user, site):
    return site_document_context(db, user, site)["site_address"]

def induction_issue(context):
    if not context.get("site_address"):
        return "Configura la dirección exacta de la obra en JAVIERA antes de generar la inducción."
    principal = context.get("principal_company", "")
    # The approved 13-page master identifies PEHUENCHE as the mandante in
    # its legal wording and logo. A different mandante requires its own master.
    normalized = re.sub(r"[^a-z0-9]+", "", principal.lower())
    if not normalized:
        return "Confirma el mandante en Configuración de JAVIERA antes de emitir la inducción."
    if normalized not in {
        "constructorapehuenchelimitada", "constructorapehuencheltda",
        "pehuenchelimitada", "pehuencheltda", "constructorapehuenche", "pehuenche"
    }:
        return "El formato de inducción 2026 corresponde a Constructora Pehuenche. Revisa el mandante configurado de la obra."
    return ""



def worksite_settings_dict(db, user, site, row):
    return {"id": site.id, "name": site.name,
            "address": row.address if row else "",
            "principal_company": row.principal_company if row else "",
            "principal_rut": row.principal_rut if row else "",
            "suggested_address": documentary_address(db, user, site) if row is None else "",
            "revision": row.revision if row else 0}


@router.get("/worksites")
def worksites(user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id)
                       .order_by(Worksite.name)).all()
    return [worksite_settings_dict(db, user, site, configured_worksite(db, user.org_id, site.id))
            for site in sites]


class WorksiteDetailsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    address: str = Field(default="", max_length=240)
    principal_company: str = Field(default="", max_length=180)
    principal_rut: str = Field(default="", max_length=14)

    @field_validator("principal_rut")
    @classmethod
    def valid_principal_rut(cls, value):
        if value and not rut_valid(value):
            raise ValueError("RUT del mandante inválido.")
        return value

    @field_validator("address", "principal_company")
    @classmethod
    def single_line(cls, value):
        if any(ch in value for ch in ("\n", "\r", "\t")):
            raise ValueError("El dato debe ocupar una sola línea.")
        return value


class WorksiteSettingsInput(WorksiteDetailsInput):
    expected_revision: int = Field(ge=0)


class WorksiteCreateInput(WorksiteDetailsInput):
    name: str = Field(min_length=2, max_length=180)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value):
        if any(ch in value for ch in ("\n", "\r", "\t")):
            raise ValueError("El nombre de la obra debe ocupar una sola línea.")
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Indica un nombre de obra.")
        return value


@router.post("/worksites", status_code=201)
def create_worksite(payload: WorksiteCreateInput, user: User = Depends(administrator),
                    db: Session = Depends(get_db)):
    # Create one canonical operational worksite, never a parallel JAVIERA catalog.
    # Serialize registrations in this organization (PostgreSQL) so names that
    # differ only by capitalization cannot race the duplicate check.
    db.scalar(select(Organization.id).where(Organization.id == user.org_id).with_for_update())
    if db.scalar(select(Worksite.id).where(Worksite.org_id == user.org_id,
                                          func.lower(Worksite.name) == payload.name.lower())):
        raise HTTPException(409, "Ya existe una obra con este nombre. Selecciónala para editar sus datos.")
    try:
        site = Worksite(org_id=user.org_id, name=payload.name)
        db.add(site)
        db.flush()
        row = JavieraWorksiteSettings(site_id=site.id, org_id=user.org_id, revision=1,
                                      updated_by=user.id, address=payload.address,
                                      principal_company=payload.principal_company,
                                      principal_rut=payload.principal_rut)
        db.add(row)
        db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                          action="javiera.worksite_created", resource_id=site.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "La obra ya existe o fue creada por otro usuario. Recarga la configuración.") from exc
    return worksite_settings_dict(db, user, site, row)


@router.put("/worksites/{site_id}")
def save_worksite(site_id: str, payload: WorksiteSettingsInput,
                  user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    site = get_site(db, user, site_id)
    row = db.scalar(select(JavieraWorksiteSettings).where(
        JavieraWorksiteSettings.site_id == site.id, JavieraWorksiteSettings.org_id == user.org_id
    ).with_for_update())
    if (row.revision if row else 0) != payload.expected_revision:
        raise HTTPException(409, "Otro usuario modificó la obra. Recarga la configuración.")
    if row is None:
        row = JavieraWorksiteSettings(site_id=site.id, org_id=user.org_id, revision=1, updated_by=user.id)
        db.add(row)
    else:
        row.revision += 1
    row.address, row.principal_company, row.principal_rut = (
        payload.address, payload.principal_company, payload.principal_rut)
    row.updated_by, row.updated_at = user.id, utcnow()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                      action="javiera.worksite_document_defaults_saved", resource_id=site.id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Otro usuario modificó la obra. Recarga la configuración.") from exc
    return worksite_settings_dict(db, user, site, row)


def contractor_data(db, user, site, contractor):
    imported = db.get(ContractorDetails, contractor.id)
    raw = imported.values if imported and isinstance(imported.values, dict) else {}
    scopes = raw.get("worksites") or {}
    scoped = scopes.get(site.id, {}) if isinstance(scopes, dict) else {}
    scoped = scoped if isinstance(scoped, dict) else {}
    local = [c for c in local_companies(db, user, site) if c.source_contractor_id == contractor.id]
    details = as_dict(local[0].details) if len(local) == 1 else {}
    defaults = as_dict(details.get("javiera_document_defaults"))
    aliases = {
        "representative_name": ("legal_representative", "representative_name"),
        "representative_rut": ("legal_representative_rut", "representative_rut"),
        "address": ("address", "employer_address"),
        "email": ("email", "employer_email"),
        "phone": ("phone", "employer_phone"),
        "specialty": ("specialty", "specialty"),
        "administrator": ("administrator", "administrator"),
        "complaint_contact": ("complaint_contact", "complaint_contact"),
    }
    values = {"name": contractor.name, "rut": contractor.rut or ""}
    for field, (key, local_key) in aliases.items():
        values[field] = (clean(scoped.get(key)) or clean(raw.get(key)) or
                         clean(details.get(local_key)) or clean(defaults.get("extra." + local_key)))
    # Only an explicitly recorded date/designation for this contractor and
    # exact worksite is authoritative; creation timestamps and worker dates
    # are not a contractor's start date. Missing data remains manual.
    for source in (scoped, details):
        raw_start = clean(source.get("contract_start_date"))
        if raw_start and "contract_start_date" not in values:
            try:
                values["contract_start_date"] = date.fromisoformat(raw_start).isoformat()
            except ValueError:
                pass
        special_name=clean(source.get("special_representative_name"))
        special_rut=clean(source.get("special_representative_rut"))
        if special_name and rut_valid(special_rut) and "special_representative" not in values:
            values.update(special_representative="different",special_name=special_name,
                          special_rut=special_rut)
    return values


@router.get("/sources")
def sources(site_id: str = "", user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id)
                       .order_by(Worksite.name)).all()
    site = get_site(db, user, site_id) if site_id else None
    contractors = db.scalars(linked_contractors(db, user, site).order_by(Contractor.name)).all() if site else []
    context = site_document_context(db, user, site) if site else {}
    setting = configured_worksite(db, user.org_id, site.id) if site else None
    return {"sites": [{"id": s.id, "name": s.name} for s in sites],
            "site_address": context.get("site_address", ""),
            "site_context": context, "induction_issue": induction_issue(context) if site else "",
            "worksite_settings": worksite_settings_dict(db, user, site, setting) if site else None,
            "contractors": [{"id": c.id, "name": c.name, "rut": c.rut or ""} for c in contractors]}


@router.get("/defaults")
def defaults(site_id: str, contractor_id: str = "", documentary_company_id: str = "",
             user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    site = get_site(db, user, site_id)
    if contractor_id:
        contractor = get_contractor(db, user, site, contractor_id)
        return contractor_data(db, user, site, contractor)
    local = db.scalar(select(JavieraLocalCompany).where(
        JavieraLocalCompany.id == documentary_company_id, JavieraLocalCompany.org_id == user.org_id,
        JavieraLocalCompany.site_id == site.id, JavieraLocalCompany.source_contractor_id.is_(None)))
    if not local:
        raise HTTPException(404, "Empresa documental no encontrada.")
    details = as_dict(local.details)
    known = as_dict(details.get("javiera_document_defaults"))
    fields = {"representative_name":"representative_name", "representative_rut":"representative_rut",
              "address":"employer_address", "email":"employer_email", "phone":"employer_phone",
              "specialty":"specialty", "administrator":"administrator", "complaint_contact":"complaint_contact"}
    return {"name":local.name, "rut":local.rut or "", **{key: clean(details.get(source)) or
             clean(known.get("extra." + source)) for key, source in fields.items()}}


class InductionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site_id: str = Field(min_length=1, max_length=36)
    contractor_id: str | None = Field(default=None, max_length=36)
    documentary_company_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=240)
    rut: str = Field(min_length=1, max_length=14)
    representative_name: str = Field(min_length=2, max_length=180)
    representative_rut: str = Field(min_length=1, max_length=14)
    address: str = Field(min_length=2, max_length=240)
    email: str = Field(min_length=3, max_length=180)
    phone: str = Field(min_length=5, max_length=35)
    specialty: str = Field(min_length=2, max_length=180)
    # Shared defaults include this regulation-only data. Accept it for
    # backwards-compatible round trips; the induction master remains untouched.
    administrator: str = Field(default="", max_length=240)
    complaint_contact: str = Field(default="", max_length=120)
    contract_start_date: date | None = None
    special_representative: Literal["same", "different", "manual"] = "manual"
    special_name: str = Field(default="", max_length=180)
    special_rut: str = Field(default="", max_length=14)


    @field_validator("rut", "representative_rut")
    @classmethod
    def valid_rut(cls, value):
        if not rut_valid(value):
            raise ValueError("RUT inválido.")
        return value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        from email_validator import validate_email, EmailNotValidError
        try:
            validate_email(value, check_deliverability=False)
        except EmailNotValidError as exc:
            raise ValueError("Correo electrónico inválido.") from exc
        return value

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, value):
        if not 7 <= sum(c.isdigit() for c in value) <= 15 or any(c not in "0123456789+()- " for c in value):
            raise ValueError("Número telefónico inválido.")
        return value


class ContractorRegulationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site_id: str = Field(min_length=1, max_length=36)
    contractor_id: str | None = Field(default=None, max_length=36)
    documentary_company_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=240)
    rut: str = Field(min_length=1, max_length=14)
    specialty: str = Field(min_length=2, max_length=240)
    address: str = Field(min_length=2, max_length=240)
    email: str = Field(min_length=3, max_length=240)
    administrator: str = Field(min_length=2, max_length=240)
    complaint_contact: str = Field(min_length=2, max_length=120)
    other_measures: str = Field(min_length=2, max_length=60)
    fewer_than_ten: bool = False


def assert_contractor_identity(db, user, site, contractor_id, company):
    if contractor_id:
        contractor = get_contractor(db, user, site, contractor_id)
        if company["name"] != contractor.name.strip() or (contractor.rut and
                company["rut"].replace(".", "").replace("-", "").upper() !=
                contractor.rut.replace(".", "").replace("-", "").upper()):
            raise HTTPException(409, "Los datos de identidad del contratista cambiaron. Vuelve a seleccionarlo.")
        return contractor
    return None


def archive_company_pdf(db, user, site, company, company_id, contractor_id, code, title, raw):
    """Persist only an explicit documentary company selection, never a worker or operational record."""
    if not company_id:
        return None
    local = db.scalar(select(JavieraLocalCompany).where(
        JavieraLocalCompany.id == company_id, JavieraLocalCompany.org_id == user.org_id,
        JavieraLocalCompany.site_id == site.id).with_for_update())
    if local is None:
        raise HTTPException(404, "Empresa documental no encontrada en la obra.")
    normalize_rut = lambda value: (value or "").replace(".", "").replace("-", "").upper().strip()
    if (company["name"].strip() != local.name.strip() or
        (local.rut and normalize_rut(local.rut) != normalize_rut(company["rut"])) or
        (local.source_contractor_id or None) != (contractor_id or None)):
        raise HTTPException(409, "La identidad de empresa cambió. Selecciónala nuevamente.")
    dossier = db.scalar(select(JavieraLocalDossier).where(
        JavieraLocalDossier.org_id == user.org_id, JavieraLocalDossier.site_id == site.id,
        JavieraLocalDossier.company_id == local.id, JavieraLocalDossier.person_id.is_(None),
        JavieraLocalDossier.relationship == "contractor"
    ).order_by(JavieraLocalDossier.updated_at.desc()).limit(1).with_for_update())
    path = None
    created = False
    try:
        if dossier is None:
            dossier = JavieraLocalDossier(org_id=user.org_id, site_id=site.id, company_id=local.id,
                person_id=None, relationship="contractor", shared={}, document_data={},
                selected_codes=[], updated_by=user.id)
            db.add(dossier)
            db.flush()
        folder = settings().document_dir / user.org_id / "javiera-v166" / dossier.id
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        ident = str(uuid4())
        path = folder / (ident + ".pdf")
        with path.open("xb") as target:
            created = True
            path.chmod(0o600)
            target.write(raw)
        # Stable business inputs were explicitly supplied to generate this
        # company document. Retain the exact company/site values for next use.
        details = dict(local.details or {})
        for source, key in {"address":"employer_address", "email":"employer_email", "phone":"employer_phone",
                            "specialty":"specialty", "representative_name":"representative_name",
                            "representative_rut":"representative_rut", "administrator":"administrator",
                            "complaint_contact":"complaint_contact"}.items():
            if clean(company.get(source)):
                details[key] = clean(company[source])
        local.details = details
        values = {"employer.name":company["name"],"employer.rut":company["rut"],"site.name":site.name}
        if code == "company_regulation":
            # Generated exemplar, not a claim of effective date or actual delivery.
            values.update({"extra.regulation_type":"RIHS", "extra.regulation_reference":"Folio " + ident, "extra.other_measures": company["other_measures"],
                           "extra.complaint_contact": company["complaint_contact"]})
        db.add(JavieraLocalIssue(id=ident, org_id=user.org_id, dossier_id=dossier.id,
            code=code, dossier_revision=dossier.revision, template_revision=1,
            snapshot={"source":"company-native","content":{"title":title,"values":values}},
            sha256=sha256(raw).hexdigest(), storage_path=str(path), issued_by=user.id))
        db.add(AuditEvent(org_id=user.org_id,user_id=user.id,action="javiera.company_pdf_issued",resource_id=ident))
        db.commit()
    except Exception as exc:
        db.rollback()
        if created and path is not None:
            path.unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise HTTPException(503, "No se pudo guardar el PDF privado.") from exc
        raise
    return ident


@router.post("/regulation/pdf")
def contractor_regulation(payload: ContractorRegulationInput, user: User = Depends(javiera_access),
                          db: Session = Depends(get_db)):
    from .javiera_regulation import render_regulation
    site = get_site(db, user, payload.site_id)
    company = {key: getattr(payload, key) for key in
               ("name", "rut", "specialty", "address", "email", "administrator", "other_measures", "complaint_contact")}
    assert_contractor_identity(db, user, site, payload.contractor_id, company)
    try:
        result = render_regulation(company, fewer_than_ten=payload.fewer_than_ten)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    ident = archive_company_pdf(db, user, site, company, payload.documentary_company_id,
                               payload.contractor_id, "company_regulation", "Reglamento interno", result)
    headers = {"Cache-Control": "no-store",
        "Content-Disposition": inline_disposition(document_filename("", {"title": "Reglamento interno", "values": {"employer.name": company["name"]}}), "attachment")}
    if ident:
        headers["X-Javiera-Issue-Id"] = ident
    return Response(content=result, media_type="application/pdf", headers=headers)


@router.post("/pdf")
def pdf(payload: InductionInput, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    site = get_site(db, user, payload.site_id)
    company = {key: getattr(payload, key) for key in FIELDS}
    contractor = assert_contractor_identity(db, user, site, payload.contractor_id, company)
    saved = contractor_data(db, user, site, contractor) if contractor else {}
    contract_start = payload.contract_start_date
    if "contract_start_date" not in payload.model_fields_set and saved.get("contract_start_date"):
        contract_start = date.fromisoformat(saved["contract_start_date"])
    context = site_document_context(db, user, site)
    issue = induction_issue(context)
    if issue:
        raise HTTPException(422, issue)
    special_name, special_rut = "", ""
    if payload.special_representative == "same":
        special_name, special_rut = company["representative_name"], company["representative_rut"]
    elif payload.special_representative == "different":
        special_name, special_rut = payload.special_name, payload.special_rut
        if not special_name or not rut_valid(special_rut):
            raise HTTPException(422, "Indica el nombre y RUT válido del representante especial designado.")
    try:
        result = render_contractor_induction(company, site.name, context["site_address"],
                                             datetime.now(ZoneInfo("America/Santiago")).date(),
                                             special_name=special_name, special_rut=special_rut,
                                             contract_start=contract_start)
    except InductionDataError as exc:
        raise HTTPException(422, str(exc)) from None
    ident = archive_company_pdf(db, user, site, company, payload.documentary_company_id,
                               payload.contractor_id, "contractor_induction", "Inducción de empresa contratista", result)
    headers = {"Cache-Control": "no-store",
        "Content-Disposition": inline_disposition(document_filename("induction", {"title": "Inducción de empresa contratista", "values": {"employer.name": company["name"]}}))}
    if ident:
        headers["X-Javiera-Issue-Id"] = ident
    return Response(content=result, media_type="application/pdf", headers=headers)


