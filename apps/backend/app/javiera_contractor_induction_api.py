"""Contractor-only induction; never create or infer a worker or signed event."""
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .javiera_contractor_induction import FIELDS, render_contractor_induction
from .javiera_logic import rut_valid
from .javiera_v166_models import JavieraLocalCompany
from .models import User
from .ops_models import Contractor, ContractorWorksite, Worksite
from .platform_models import ContractorDetails
from .security import administrator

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


def saved_address(db, user, site):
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
    }
    values = {"name": contractor.name, "rut": contractor.rut or ""}
    for field, (key, local_key) in aliases.items():
        values[field] = (clean(scoped.get(key)) or clean(raw.get(key)) or
                         clean(details.get(local_key)) or clean(defaults.get("extra." + local_key)))
    return values


@router.get("/sources")
def sources(site_id: str = "", user: User = Depends(administrator), db: Session = Depends(get_db)):
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id)
                       .order_by(Worksite.name)).all()
    site = get_site(db, user, site_id) if site_id else None
    contractors = db.scalars(linked_contractors(db, user, site).order_by(Contractor.name)).all() if site else []
    return {"sites": [{"id": s.id, "name": s.name} for s in sites],
            "site_address": saved_address(db, user, site) if site else "",
            "contractors": [{"id": c.id, "name": c.name, "rut": c.rut or ""} for c in contractors]}


@router.get("/defaults")
def defaults(site_id: str, contractor_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    site = get_site(db, user, site_id)
    contractor = get_contractor(db, user, site, contractor_id)
    return contractor_data(db, user, site, contractor)


class InductionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site_id: str = Field(min_length=1, max_length=36)
    contractor_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=240)
    rut: str = Field(min_length=1, max_length=14)
    representative_name: str = Field(min_length=2, max_length=180)
    representative_rut: str = Field(min_length=1, max_length=14)
    address: str = Field(min_length=2, max_length=240)
    email: str = Field(min_length=3, max_length=180)
    phone: str = Field(min_length=5, max_length=35)
    specialty: str = Field(min_length=2, max_length=180)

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


@router.post("/pdf")
def pdf(payload: InductionInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    site = get_site(db, user, payload.site_id)
    company = {key: getattr(payload, key) for key in FIELDS}
    if payload.contractor_id:
        contractor = get_contractor(db, user, site, payload.contractor_id)
        if company["name"] != contractor.name.strip() or (contractor.rut and
                company["rut"].replace(".", "").replace("-", "").upper() !=
                contractor.rut.replace(".", "").replace("-", "").upper()):
            raise HTTPException(409, "Los datos de identidad del contratista cambiaron. Vuelve a seleccionarlo.")
    try:
        result = render_contractor_induction(company, site.name, saved_address(db, user, site),
                                             datetime.now(ZoneInfo("America/Santiago")).date())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(content=result, media_type="application/pdf", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": 'inline; filename="JAVIERA-Induccion-Contratista-2026.pdf"'})
