"""Guided native drafts. Existing files and operational identities are not modified."""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .db import get_db
from .javiera_contractor_induction_api import router as contractor_induction_router, site_document_context, configured_worksite
from .javiera_logic import DOCUMENT_BY_CODE, field, normalize_cargo, rut_valid
from .javiera_formats import initial, integrate
from .javiera_pts_profiles import REVISION as PTS_PROFILE_REVISION, apply_profile, technical_profile
from .javiera_pts_activities import activity_catalog, activity_profile
from .javiera_studio import (
    Content, PTS_RECEIPT_DERIVED, catalog, document_fields, import_reference, reference_warnings, render_draft,
    seed_content, status, studio_role, validate_design,
)
from .javiera_studio_models import JavieraStudioDraft, JavieraStudioFormatRevision
from .javiera_filenames import document_filename, inline_disposition
from .javiera_studio_catalog import catalog_reference, reference_row_provenance
from .javiera_native_matrix_source import overlay_native_catalog
from .javiera_v166_models import (JavieraLocalCompany, JavieraLocalDossier, JavieraLocalIssue,
                                 JavieraLocalPerson, JavieraLocalBatch, JavieraQualityCheck)
from .models import AuditEvent, User, utcnow
from .ops_models import Worksite, Contractor, ContractorWorksite, WorkerAssignment
from .platform_models import ContractorDetails
from .control_models import ContractRegister
from .security import javiera_access, javiera_catalog_reader
from .javiera_document_scope import draft_scope, private_scope

router = APIRouter(prefix="/api/v1/javiera/studio", tags=["Javiera centro nativo"])
router.include_router(contractor_induction_router)


def owned(db, cls, ident, user):
    query = select(cls).where(cls.id == ident, cls.org_id == user.org_id)
    if cls is JavieraStudioDraft:
        query = query.where(draft_scope(user))
    row = db.scalar(query)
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
    explicit_extra = dict(data.get("extra")) if isinstance(data.get("extra"), dict) else {}
    data["extra"] = {**(company.details or {}), **(person.details or {} if person else {}),
                     **(data.get("extra") if isinstance(data.get("extra"), dict) else {})}
    # Recover imported contractor records and exact active employment episode.
    # Source data are never inferred from a similar name, another site or a
    # company specialty masquerading as the worker's occupation.
    if company.source_contractor_id:
        operational = db.scalar(select(Contractor).where(
            Contractor.id == company.source_contractor_id, Contractor.org_id == user.org_id))
        association = db.scalar(select(ContractorWorksite).where(
            ContractorWorksite.org_id == user.org_id,
            ContractorWorksite.worksite_id == site.id,
            ContractorWorksite.contractor_id == company.source_contractor_id))
        if operational and association:
            imported = db.get(ContractorDetails, operational.id)
            if imported and isinstance(imported.values, dict):
                raw = imported.values
                scopes = raw.get("worksites") or {}
                scoped = scopes.get(site.id, {}) if isinstance(scopes, dict) else {}
                for target, origin in {
                    "employer_phone": "phone", "employer_email": "email",
                    "employer_address": "address", "employer_city": "city",
                    "employer_commune": "commune",
                    "representative_name": "legal_representative",
                    "representative_rut": "legal_representative_rut",
                    "specialty": "specialty",
                }.items():
                    value = (scoped.get(origin) if isinstance(scoped, dict) else None) or raw.get(origin)
                    if not data["extra"].get(target) and isinstance(value, str) and value.strip():
                        data["extra"][target] = value.strip()
            if person and person.source_worker_id and code in {"labor_contract", "extension_addendum"}:
                assignment = db.scalar(select(WorkerAssignment).where(
                    WorkerAssignment.org_id == user.org_id,
                    WorkerAssignment.worksite_id == site.id,
                    WorkerAssignment.contractor_id == operational.id,
                    WorkerAssignment.worker_id == person.source_worker_id,
                    WorkerAssignment.active.is_(True)))
                if assignment:
                    today = datetime.now(ZoneInfo("America/Santiago")).date()
                    episodes = db.scalars(select(ContractRegister).where(
                        ContractRegister.org_id == user.org_id,
                        ContractRegister.association_id == association.id,
                        ContractRegister.worker_assignment_id == assignment.id,
                        ContractRegister.status == "active",
                        ContractRegister.start_date <= today,
                        (ContractRegister.end_date.is_(None) | (ContractRegister.end_date >= today))
                    ).limit(2)).all()
                    if len(episodes) == 1:
                        episode = episodes[0]
                        contract = data.get("contract")
                        contract = dict(contract) if isinstance(contract, dict) else {}
                        recovered = {"start": episode.start_date.isoformat(),
                                     "end": episode.end_date.isoformat() if episode.end_date else "",
                                     "kind": {"fixed_term": "plazo_fijo", "indefinite": "indefinido",
                                              "project": "obra_faena"}.get(episode.contract_type, "")}
                        for key, value in recovered.items():
                            if value and not contract.get(key):
                                contract[key] = value
                        data["contract"] = contract
    # Reuse only explicitly configured, stable details of the exact worksite.
    # Never overwrite explicit dossier details or infer event facts.
    central = configured_worksite(db, user.org_id, site.id)
    for key, value in site_document_context(db, user, site).items():
        # An explicitly configured empty value also supersedes inherited stale
        # company/person defaults. An explicit dossier override is distinct.
        if not explicit_extra.get(key) and (central is not None or value):
            data["extra"][key] = value
    if person and not str(data.get("role") or "").strip():
        role = (person.details or {}).get("role")
        if isinstance(role, str) and role.strip():
            data["role"] = role
    if dossier.relationship == "subcontractor":
        data["extra"]["direct_contractor"] = dossier.parent_name or ""
    else:
        data["extra"].pop("direct_contractor", None)
        data["extra"].pop("direct_contractor_rut", None)
    return data


PERSON_IDENTITY = ("employer.name", "employer.rut", "site.name", "worker.name", "worker.rut")
IDENTITY_FIELDS = (*PERSON_IDENTITY, "extra.direct_contractor")


def party_errors(content, relationship):
    values = content.values
    errors = []
    if relationship == "subcontractor":
        for key in ("extra.principal_company", "extra.principal_rut", "extra.direct_contractor",
                    "extra.direct_contractor_rut"):
            if not values.get(key, "").strip():
                errors.append(key + ": identifica esta empresa en la cadena de subcontratación")
        ruts = [
            re.sub(r"[^0-9K]", "", values[key].upper()) for key in
            ("employer.rut", "extra.principal_rut", "extra.direct_contractor_rut") if values.get(key)
        ]
        if len(set(ruts)) != len(ruts):
            errors.append("Usa el RUT correspondiente a cada una de las tres empresas de la subcontratación.")
    elif relationship == "contractor" and any(values.get(key, "").strip() for key in
                                              ("extra.direct_contractor", "extra.direct_contractor_rut")):
        errors.append("La ficha es de contratación directa por el mandante. Revisa los datos del contratista intermedio.")
    return errors


def check_identity(code, content, data):
    if code == "pts" and not data.get("worker") and any(content.values.get(key, "").strip() for key in ("worker.name", "worker.rut")):
        raise HTTPException(422, "Un PTS de empresa no contiene identidad de trabajador.")
    for key in IDENTITY_FIELDS:
        actual = field(data, key)
        if actual and key in document_fields(code) and field_from_values(content, key) != str(actual).strip():
            raise HTTPException(409, "La empresa, obra o persona no coincide con el expediente. Crea un borrador con sus datos vigentes.")


def field_from_values(content, key):
    value = content.values.get(key, "").strip()
    if key.endswith(".rut"):
        return field({key.split(".")[0]: {"rut": value}}, key) or ""
    return value


def linked_pts_fields(issue, receipt, *, company_scope=False):
    def identity_value(values, key):
        value = str(values.get(key) or "").strip()
        # Historic records may contain a RUT with or without dots/hyphen.
        # IDs still scope the query to the exact company and worksite.
        return re.sub(r"[^0-9K]", "", value.upper()) if key.endswith(".rut") else value

    source = (issue.snapshot.get("content") or {}) if issue else {}
    values = source.get("values") or {}
    if (
        not values.get("event.pts_code") or not values.get("event.pts_version")
        or not source.get("title") or not values.get("event.date")
        or studio_role(values.get("role", "")) != studio_role(receipt.get("role", ""))
        or any(not identity_value(values, key) or identity_value(values, key) != identity_value(receipt, key)
               for key in (PERSON_IDENTITY[:3] if company_scope else PERSON_IDENTITY))
    ):
        return None
    return dict(zip(PTS_RECEIPT_DERIVED, (values["event.pts_code"], values["event.pts_version"], source["title"])))


def eligible_pts(db, dossier, user):
    """Company PTS are scoped to the exact organization, contractor and worksite.
    Historical individual PTS remain visible only to their original dossier.
    """
    return select(JavieraLocalIssue, JavieraLocalDossier.person_id).join(
        JavieraLocalDossier, JavieraLocalIssue.dossier_id == JavieraLocalDossier.id
    ).where(
        JavieraLocalIssue.org_id == dossier.org_id,
        JavieraLocalDossier.org_id == dossier.org_id,
        JavieraLocalDossier.company_id == dossier.company_id,
        JavieraLocalDossier.site_id == dossier.site_id,
        JavieraLocalIssue.code == "pts", private_scope(user, JavieraLocalIssue.issued_by),
        (JavieraLocalDossier.person_id.is_(None) | (JavieraLocalDossier.id == dossier.id)),
    )


def pts_receipt_values(db, user, dossier_id, content):
    # New receipts may contain several UUIDs separated by newlines. Historical
    # receipts with a single UUID keep the same fields and output.
    folios = [v.strip() for v in content.values.get("event.pts_folio", "").splitlines() if v.strip()]
    if not folios:
        # A contractor may have its own PTS. The printed receipt identifies
        # them before signature; no GALANT issuance or invented folio.
        return {key: "" for key in PTS_RECEIPT_DERIVED}
    if len(folios) > 20 or len(set(folios)) != len(folios):
        raise HTTPException(422, "Selecciona entre uno y veinte PTS emitidos, sin repetir.")
    dossier = db.get(JavieraLocalDossier, dossier_id)
    matches = dict()
    if dossier and dossier.org_id == user.org_id:
        matches = {issue.id: (issue, person_id) for issue, person_id in db.execute(
            eligible_pts(db, dossier, user).where(JavieraLocalIssue.id.in_(folios)))}
    lines = []
    for folio in folios:
        issue, person_id = matches.get(folio, (None, None))
        derived = linked_pts_fields(issue, content.values, company_scope=person_id is None)
        if derived is None:
            raise HTTPException(422, "Selecciona PTS emitidos para la misma empresa, obra y cargo.")
        receipt_date = content.values.get("event.date", "")
        source = issue.snapshot["content"]["values"]
        if receipt_date and receipt_date < source["event.date"]:
            raise HTTPException(422, "La recepción no puede ser anterior a la fecha del PTS.")
        if len(folios) > 1 and source.get("extra.activity"):
            derived["event.pts_title"] = source["extra.activity"]
        lines.append(derived)
    return {key: "\n".join(line[key] for line in lines) for key in PTS_RECEIPT_DERIVED}


def source_conflict(provenance, content):
    """A draft must never silently switch the source of its preventive content."""
    reference = provenance.get("reference") or {}
    design = provenance.get("format") or {}
    role = studio_role(content.values.get("role", ""))
    for source in (reference, design):
        if source.get("role") and studio_role(source["role"]) != role:
            return "El cargo difiere de las referencias o del diseño. Crea otro borrador con el cargo correcto."
    activity = content.values.get("extra.activity", "").strip().casefold()
    if (design.get("activity") and design["activity"].strip().casefold() != activity) or (reference.get("activity") and reference["activity"].strip().casefold() != activity):
        return "La actividad difiere del diseño. Crea otro PTS para esa actividad."
    return None


def prepared_content(row):
    content = Content.model_validate(row.content)
    if row.code == "irl":
        from .javiera_irl_dpr import prepare_products
        prepare_products(content, row.provenance.get("hds_suggestion"))
    return content


def serialize(row):
    content = prepared_content(row)
    result = status(row.code, content)
    result["warnings"] = row.provenance.get("reference_warnings", [])
    if row.code == "pts_receipt" and content.values.get("event.pts_folio") and not all(
        content.values.get(key) for key in PTS_RECEIPT_DERIVED
    ):
        result["errors"].append("event.pts_folio: guarda un vínculo verificable al PTS emitido")
    result["locked_fields"] = row.provenance.get("locked_fields", [])
    result["errors"].extend(party_errors(content, row.provenance.get("relationship")))
    if row.code == "irl":
        from .javiera_irl_dpr import components_result, PRODUCT
        # The existing source explicitly contains a single incomplete risk
        # row. Offer the checked-in corrective proposal only for the
        # exact source task; never silently fill or approve it.
        if studio_role(content.values.get("role")) == "CARPINTERO":
            from .javiera_irl_corrective_drafts import CARPINTERO_ROW40_DRAFT
            task = "Inspección, mantención y almacenamiento de EPP y extensiones eléctricas"
            hazard = "Cables eléctricos en el suelo expuestos al tránsito, enchufes dañados y EPP en mal estado."
            if any(len(r) == 4 and r[0] == task and r[1] == hazard and not r[2].strip() and not r[3].strip()
                   for b in content.blocks if b.kind == "table" for r in b.rows[1:]):
                result["corrective_suggestion"] = {
                    "task": task, "hazard": hazard,
                    "risk": CARPINTERO_ROW40_DRAFT["risk_suggestion"],
                    "control": CARPINTERO_ROW40_DRAFT["controls_suggestion"],
                }
        # A source HDS suggestion is not evidence of products actually used.
        suggestion = row.provenance.get("hds_suggestion")
        if suggestion:
            from .javiera_studio import SECTIONS
            section = next((b for b in content.blocks if b.section == SECTIONS["irl"][3]), None)
            if section:
                from .javiera_irl_dpr import _split
                try:
                    _split(section.text, PRODUCT)
                except ValueError:
                    if not section.text.strip().casefold().startswith("sin productos ni sustancias aplicables:"):
                        result["hds_suggestion"] = suggestion
        from .javiera_irl_dpr import HDS_PAPER_MARKER
        product = next((b for b in content.blocks if b.section == "Productos, sustancias y fichas de seguridad"), None)
        if product and (HDS_PAPER_MARKER in product.text or not content.values.get("event.hds_reference", "").strip()):
            result["warnings"] = [*result["warnings"], "Productos y HDS: referencia técnica, no acreditación de verificación. Identificar y contrastar los productos reales antes de informar y firmar."]
        parts, validation_message = components_result(content)
        if validation_message:
            # Link product validation to the same guided control as its provenance.
            from .javiera_studio import SECTIONS
            if any(label in validation_message for label in PRODUCT) or SECTIONS["irl"][3] in validation_message:
                result["errors"].append("event.hds_reference: " + validation_message)
            else:
                result["errors"].append(validation_message)
        else:
            _, substances, rows, _ = parts
            from .javiera_preventive_audit import irl_document_issues
            result["errors"].extend(irl_document_issues(
                content.values.get("role", ""), rows, substances,
                content.values.get("event.hds_reference", ""),
                work_front=content.values.get("event.work_front", ""),
                unchanged_catalog=bool(product and suggestion and product.text.strip() == suggestion.strip() and not any(
                    rev.get("kind") == "SUSTANCIAS" for rev in (row.provenance.get("reference") or {}).get("native_matrix_revisions", [])
                )),
            ))
            if content.values.get("event.hds_reference", "").strip() and product and HDS_PAPER_MARKER not in product.text:
                result["warnings"] = [w for w in result["warnings"]
                                      if not w.startswith("HDS pendiente de validación:")]
            source = (row.provenance.get("reference") or {}).get("source_rows", [])
            expected = sum(item["kind"] == "IRL" for item in source)
            if row.provenance.get("technical_draft_revision"):
                from .javiera_irl_role_drafts import proposal_for
                baseline = proposal_for(studio_role(content.values.get("role", "")))
                expected = row.provenance.get("technical_draft_row_count") or (len(baseline["sections"]) if baseline else expected)
            required_tasks = row.provenance.get("technical_draft_required_tasks", [])
            if required_tasks:
                from .javiera_irl_coverage import missing_coverage_tasks
                missing = missing_coverage_tasks(required_tasks, rows)
                if missing:
                    result["errors"].append("Cobertura IRL incompleta: faltan tareas o condiciones de revisión de la propuesta: " + "; ".join(missing) + ". Conservar los rótulos de cobertura y adecuar las medidas o justificar la no exposición según MIPER del frente.")
            if len(rows) < expected:
                result["errors"].append(f"La matriz debe conservar al menos las {expected} filas de referencia del cargo; revisar alcance y controles antes de emitir.")
    conflict = source_conflict(row.provenance, content)
    if conflict:
        result["errors"].append(conflict)
    reusable = {*COMPANY_DEFAULT_KEYS, *PERSONAL_DEFAULT_KEYS, *(CONTRACT_DEFAULT_KEYS if row.code == "labor_contract" else ())}
    invalid_keys = {error.split(":", 1)[0] for error in result["errors"]}
    result["reusable_count"] = sum(1 for key in reusable if key not in invalid_keys and content.values.get(key, "").strip())
    result["can_issue"] = result["can_issue"] and not result["errors"]
    return {"id": row.id, "code": row.code, "revision": row.revision, "content": content.model_dump(),
            "provenance": row.provenance, "status": result}


class CreateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    activity: str = Field(default="", max_length=180)
    include_reference: bool = False
    guided: bool = False
    use_contract_profile: bool = False
    role: str = Field(default="", max_length=160)


class UpdateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    content: Content


def scope(code, role, activity):
    if code not in DOCUMENT_BY_CODE:
        raise HTTPException(404, "Tipo documental desconocido")
    role = normalize_cargo(role)
    activity = activity.strip().casefold() if code == "pts" else ""
    if activity and not role:
        raise HTTPException(422, "Indica el cargo para configurar una actividad")
    if len(role) > 160 or len(activity) > 180:
        raise HTTPException(422, "Cargo o actividad demasiado extensos")
    return role, activity


def format_candidates(role, activity):
    alias = studio_role(role)
    return list(dict.fromkeys([(role, activity), (alias, activity), (role, ""), (alias, ""), ("", "")]))


def check_design(code, content):
    try:
        validate_design(code, content)
    except ValueError:
        raise HTTPException(422, "No se pudo validar el documento; revisa los campos y el formato.") from None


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
                "revision": row.revision, "content": row.layout, "requires_review": False}
    default = initial(code, {}).model_dump()
    default["values"] = {}
    return {"code": code, "role": role, "activity": activity,
            "revision": 0, "content": default, "requires_review": False}


class FormatUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(default="", max_length=160)
    activity: str = Field(default="", max_length=180)
    expected_revision: int = Field(ge=0)
    content: Content


@router.get("/formats/{code}")
def get_format(code: str, role: str = "", activity: str = "", base: bool = False,
               user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    role, activity = scope(code, role, activity)
    row = latest_format(db, user, code, role, activity)
    result = format_response(code, role, activity, None if base else row)
    if role and not base and not row:
        for candidate, act in format_candidates(role, activity)[1:]:
            parent = latest_format(db, user, code, candidate, act)
            if parent:
                result.update(content=parent.layout, inherited=candidate or "General")
                break
    if code == "ppe_delivery":
        from .javiera_epp import paper_equipment, suggested_equipment
        result["suggestions"] = paper_equipment(suggested_equipment(studio_role(role)))
    if base and row:
        result["revision"] = row.revision
    return result


@router.post("/formats/{code}/preview")
def preview_format(code: str, content: Content, user: User = Depends(javiera_access)):
    scope(code, "", "")
    check_design(code, content)
    if content.values:
        raise HTTPException(422, "La vista del formato solo admite una plantilla sin datos personales.")
    try:
        # Draft preview can show incomplete IRL layout with the normal watermark.
        if code == "ppe_delivery":
            from .javiera_epp import suggested_equipment
            content.values["event.epp_items"] = ("\n".join("[ ] " + item for item in content.equipment)
                                                 or suggested_equipment(""))
        raw = render_draft(code, content)
    except (ValueError, RuntimeError):
        raise HTTPException(422, "No se pudo validar el documento; revisa los campos y el formato.") from None
    return Response(raw, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@router.put("/formats/{code}")
def save_format(code: str, payload: FormatUpdate, user: User = Depends(javiera_access),
                db: Session = Depends(get_db)):
    role, activity = scope(code, payload.role, payload.activity)
    check_design(code, payload.content)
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


class BulkFormatTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    role: str = Field(default="", max_length=160)
    activity: str = Field(default="", max_length=180)
    expected_revision: int = Field(ge=0)


class BulkFormatDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")
    targets: list[BulkFormatTarget] = Field(min_length=1, max_length=40)
    style: dict = Field(default_factory=dict)
    header: str = Field(default="", max_length=300)
    footer: str = Field(default="", max_length=300)


@router.post("/formats/bulk-design")
def bulk_format_design(payload: BulkFormatDesign, user: User = Depends(javiera_access),
                       db: Session = Depends(get_db)):
    """Propagate only shared appearance; never copy risks, clauses or identities."""
    from .javiera_studio import PrintStyle
    try:
        style = PrintStyle.model_validate(payload.style)
    except ValueError as exc:
        raise HTTPException(422, "Revisa el estilo seleccionado.") from exc
    scopes = [(target.code, *scope(target.code, target.role, target.activity)) for target in payload.targets]
    if len(set(scopes)) != len(scopes):
        raise HTTPException(422, "La selección tiene formatos repetidos.")
    rows = []
    for target, (code, role, activity) in zip(payload.targets, scopes):
        previous = latest_format(db, user, code, role, activity)
        revision = previous.revision if previous else 0
        if revision != target.expected_revision:
            raise HTTPException(409, "Un formato cambió. Recarga la selección.")
        if not previous:
            for parent_role, parent_activity in format_candidates(role, activity)[1:]:
                parent = latest_format(db, user, code, parent_role, parent_activity)
                if parent:
                    previous = parent
                    break
        layout = Content.model_validate(previous.layout) if previous else initial(code, {})
        layout.values = {}
        layout.style, layout.header, layout.footer = style, payload.header, payload.footer
        check_design(code, layout)
        row = JavieraStudioFormatRevision(
            org_id=user.org_id, code=code, role_scope=role, activity_scope=activity,
            revision=revision+1, layout=layout.model_dump(), created_by=user.id)
        rows.append(row)
    try:
        db.add_all(rows)
        db.flush()
        for row in rows:
            db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                              action="javiera.studio.bulk_format_design", resource_id=row.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Otro usuario modificó un formato. No se guardó la selección.") from exc
    return {"updated": len(rows)}


@router.get("/catalog")
def get_catalog(user: User = Depends(javiera_catalog_reader), db: Session = Depends(get_db)):
    roles = {}
    revision = JavieraStudioFormatRevision
    for code, role in db.execute(select(revision.code, revision.role_scope).where(
        revision.org_id == user.org_id, revision.role_scope != ""
    ).distinct().order_by(revision.role_scope)):
        roles.setdefault(code, []).append(role)
    # Include every source occupation, even without a custom format.
    reference = catalog_reference()
    for kind, code in (("IRL", "irl"), ("PTS", "pts")):
        canonical = {studio_role(row["cargo"]) for row in reference["matrices"] if row["kind"] == kind}
        if code == "irl":
            roles[code] = sorted(canonical)
        else:
            roles[code] = sorted(canonical | set(roles.get(code, [])))
    return [dict(item, roles=roles.get(item["code"], []), **({"activities": activity_catalog()} if item["code"] == "pts" else {})) for item in catalog()]


@router.get("/dossiers/{ident}/issued-pts")
def issued_pts(ident: str, details: bool = False, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    dossier = owned(db, JavieraLocalDossier, ident, user)
    issues = db.execute(eligible_pts(db, dossier, user).order_by(
        JavieraLocalIssue.issued_at.desc(), JavieraLocalIssue.id.desc()))
    result = []
    for issue, _ in issues:
        content = issue.snapshot.get("content") or {}
        values = content.get("values") or {}
        if values.get("event.pts_code") and values.get("event.pts_version"):
            activity = values.get("extra.activity") or content.get("title", "PTS")
            row = {"folio": issue.id, "label": " · ".join([
                values["event.pts_code"], "rev. " + values["event.pts_version"], activity])}
            if details:
                row.update(role=studio_role(values.get("role", "")), activity=activity,
                           date=values.get("event.date", ""))
            result.append(row)
    return result


@router.get("/dossiers/{ident}/drafts")
def get_drafts(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db),
               offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100)):
    owned(db, JavieraLocalDossier, ident, user)
    rows = db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == ident, draft_scope(user)
    ).order_by(JavieraStudioDraft.updated_at.desc(), JavieraStudioDraft.id.desc())
      .offset(offset).limit(limit)).all()
    issued_drafts = {}
    for issue in db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id, JavieraLocalIssue.dossier_id == ident,
        private_scope(user, JavieraLocalIssue.issued_by)
    ).order_by(JavieraLocalIssue.issued_at.desc(), JavieraLocalIssue.id.desc())):
        draft_id = (issue.snapshot or {}).get("draft")
        if draft_id:
            issued_drafts.setdefault(draft_id, issue.id)
    result = []
    for row in rows:
        document = serialize(row)
        if row.code == "pts_receipt" and row.id not in issued_drafts and document["content"]["values"].get("event.pts_folio"):
            try:
                pts_receipt_values(db, user, ident, Content.model_validate(document["content"]))
            except HTTPException as exc:
                document["status"]["errors"].append("event.pts_folio: " + str(exc.detail))
                document["status"]["can_issue"] = False
        document["status"]["is_issued"] = row.id in issued_drafts
        document["status"]["issued_folio"] = issued_drafts.get(row.id)
        result.append(document)
    return result


def guided_document_links(db, dossier, code, values, user):
    if code not in {"pts_receipt", "transfer_addendum", "extension_addendum"}:
        return
    if code == "pts_receipt":
        matches = []
        for issue, person_id in db.execute(eligible_pts(db, dossier, user)):
            source = (issue.snapshot.get("content") or {}).get("values") or {}
            linked = linked_pts_fields(issue, values, company_scope=person_id is None)
            if linked and source["event.date"] <= values["event.date"]:
                matches.append({**linked, "event.pts_folio": issue.id})
        if len(matches) == 1:
            values.update(matches[0])
        return

    # A transfer may have a new site/dossier. Only recover from an exact
    # employer + worker RUT in the same organization and visible archive.
    # Neither printed documents nor an empty history prove a signed renewal.
    employer_rut, worker_rut = values.get("employer.rut"), values.get("worker.rut")
    if not (rut_valid(employer_rut) and rut_valid(worker_rut)):
        return
    query = select(JavieraLocalIssue, JavieraLocalDossier).join(
        JavieraLocalDossier, JavieraLocalDossier.id == JavieraLocalIssue.dossier_id
    ).join(JavieraLocalCompany, JavieraLocalCompany.id == JavieraLocalDossier.company_id
    ).join(JavieraLocalPerson, JavieraLocalPerson.id == JavieraLocalDossier.person_id
    ).where(
        JavieraLocalIssue.org_id == dossier.org_id, JavieraLocalDossier.org_id == dossier.org_id,
        JavieraLocalCompany.org_id == dossier.org_id, JavieraLocalPerson.org_id == dossier.org_id,
        func.upper(func.replace(func.replace(func.replace(JavieraLocalCompany.rut, ".", ""), "-", ""), " ", "")) == re.sub(r"[^0-9K]", "", employer_rut.upper()),
        func.upper(func.replace(func.replace(func.replace(JavieraLocalPerson.rut, ".", ""), "-", ""), " ", "")) == re.sub(r"[^0-9K]", "", worker_rut.upper()),
        JavieraLocalIssue.code == "labor_contract", private_scope(user, JavieraLocalIssue.issued_by),
    )
    if code == "extension_addendum":
        query = query.where(JavieraLocalDossier.site_id == dossier.site_id)
    else:
        query = query.where(JavieraLocalDossier.site_id != dossier.site_id)
    matches = []
    for issue, origin in db.execute(query):
        source = (issue.snapshot.get("content") or {}).get("values") or {}
        if source.get("employer.rut") != employer_rut or source.get("worker.rut") != worker_rut:
            continue
        signed_on = source.get("event.date", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", signed_on) or signed_on > values["event.date"]:
            continue
        if code == "extension_addendum" and source.get("contract.kind") != "plazo_fijo":
            continue
        # Do not match expired contracts or silently choose among histories.
        if source.get("contract.end") and source["contract.end"] < values["event.date"]:
            continue
        if code == "transfer_addendum" and not source.get("site.name"):
            continue
        linked = {"contract.original_ref": f"Contrato del {signed_on} · folio {issue.id}"}
        if code == "transfer_addendum":
            linked["contract.origin"] = " · ".join(dict.fromkeys(
                v for v in (source.get("site.name"), source.get("extra.site_address")) if v))
        else:
            linked.update({key: source.get(key, "") for key in ("contract.start", "contract.end")})
        matches.append(linked)
        if len(matches) > 1:
            return
    if matches:
        for key, value in matches[0].items():
            if not values.get(key, "").strip():
                values[key] = value


def guided_defaults(db, dossier, code, content, user, *, use_contract_profile=False):
    """Reuse only stable fields. Never infer an attendance, receipt or signature."""
    today = datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
    values = content.values
    values["event.date"] = today
    # Suggested planned date for a new IRL; a real date already recorded is
    # preserved, and the existing chronological validation remains in force.
    # Do not infer the actual start of work from the draft date.
    if code == "sworn_declaration" and not values.get("contract.declaration_reason"):
        # The native instrument already concerns absence of personnel.
        # This describes the purpose only; actual period and reviewed records
        # remain mandatory and the legal representative signs the declaration.
        values["contract.declaration_reason"] = "Dejar constancia de la ausencia de personal en el período declarado."
    if code == "transfer_addendum" and not values.get("contract.transfer_date"):
        values["contract.transfer_date"] = today
    if code == "pts" and not values.get("event.pts_code"):
        # A newly assigned unique document ID is metadata, never a technical approval.
        values["event.pts_code"] = "PTS-" + uuid4().hex[:12].upper()
        values["event.pts_version"] = "1"
    if code == "labor_contract":
        if not values["employment_type"]:
            values["employment_type"] = "dependiente"
        # Contract commencement is an agreed fact, not the emission date.
    if code == "pts_receipt":
        for key in ("event.pts_folio", *PTS_RECEIPT_DERIVED):
            values[key] = ""
    guided_document_links(db, dossier, code, values, user)
    if code == "ppe_delivery":
        for key in ("event.epp_reason", "event.epp_specs", "event.epp_delivered_by"):
            values[key] = ""
        from .javiera_epp import suggested_equipment
        values["event.epp_items"] = ("\n".join("[ ] " + name for name in content.equipment)
                                     or suggested_equipment(studio_role(values.get("role"))))
    # Reusable prevention context is explicitly saved per company/site/role.
    # Never reuse an event date, signature, attendance or effective start.
    # An explicitly configured instructor is a suggested responsible person, not proof of attendance.
    if code in {"irl", "pts", "induction", "pts_receipt"}:
        company = db.get(JavieraLocalCompany, dossier.company_id)
        if company and company.org_id == dossier.org_id and company.site_id == dossier.site_id:
            profiles = (company.details or {}).get("javiera_prevention_profiles", {})
            profile = profiles.get(studio_role(values.get("role")), {}) if isinstance(profiles, dict) else {}
            if (isinstance(profile, dict)
                    and (not values.get("event.work_front") or
                         values["event.work_front"] == profile.get("event.work_front"))):
                for key in PREVENTION_CONTEXT_KEYS:
                    previous = profile.get(key)
                    if key in values and not values[key] and isinstance(previous, str) and previous.strip():
                        values[key] = previous
                if code == "irl" and not values.get("event.instructor"):
                    instructor = profile.get("event.instructor")
                    if isinstance(instructor, str) and instructor.strip():
                        values["event.instructor"] = instructor
            if code == "irl" and not values.get("event.instructor"):
                instructor = (company.details or {}).get("javiera_irl_instructor")
                if isinstance(instructor, str) and instructor.strip():
                    values["event.instructor"] = instructor
    # The worksite is the broad area, not an invented floor or sector. A
    # saved specific front (or explicit dossier value) always takes precedence.
    if code in {"irl", "pts"} and not values.get("event.work_front"):
        values["event.work_front"] = values.get("site.name", "")
    if code == "irl" and not values.get("event.emergency_plan") and values.get("event.work_front"):
        company = db.get(JavieraLocalCompany, dossier.company_id)
        if company and company.org_id == dossier.org_id and company.site_id == dossier.site_id:
            profiles = (company.details or {}).get("javiera_prevention_profiles", {})
            if isinstance(profiles, dict):
                plans = {profile["event.emergency_plan"] for profile in profiles.values()
                         if isinstance(profile, dict)
                         and profile.get("event.work_front") == values["event.work_front"]
                         and isinstance(profile.get("event.emergency_plan"), str)
                         and profile["event.emergency_plan"].strip()}
                if len(plans) == 1:
                    values["event.emergency_plan"] = plans.pop()
    common = {"extra.employer_address", "extra.employer_city", "extra.employer_commune",
              "extra.employer_phone", "extra.employer_email", "extra.site_address",
              "extra.representative_name", "extra.representative_rut", "extra.representative_nationality",
              "extra.principal_company", "extra.principal_rut"}
    personal = {"extra.worker_birthdate", "extra.worker_nationality", "extra.worker_address",
                "extra.worker_commune", "extra.worker_email", "extra.worker_phone", "extra.worker_marital_status",
                "extra.afp", "extra.health_provider"}
    # Reuse only explicitly saved current regulation and exact worker contract
    # defaults; no event-specific fact is copied across documents.
    company = db.get(JavieraLocalCompany, dossier.company_id)
    if company and company.org_id == dossier.org_id and company.site_id == dossier.site_id:
        known = (company.details or {}).get("javiera_document_defaults", {})
        for key in COMPANY_DEFAULT_KEYS:
            value = known.get(key) if isinstance(known, dict) else None
            if key in values and not values[key] and isinstance(value, str) and value.strip():
                values[key] = value
    if code == "internal_rules_receipt" and not values.get("extra.regulation_reference"):
        issued = db.scalars(select(JavieraLocalIssue).join(
            JavieraLocalDossier, JavieraLocalDossier.id == JavieraLocalIssue.dossier_id
        ).where(JavieraLocalIssue.org_id == dossier.org_id,
                JavieraLocalDossier.org_id == dossier.org_id,
                JavieraLocalDossier.company_id == dossier.company_id,
                JavieraLocalDossier.site_id == dossier.site_id,
                JavieraLocalDossier.person_id.is_(None),
                JavieraLocalIssue.code == "company_regulation",
                private_scope(user, JavieraLocalIssue.issued_by))).all()
        candidates = [(item.snapshot.get("content") or {}).get("values") or {} for item in issued]
        if len(candidates) == 1 and candidates[0].get("extra.regulation_type") and candidates[0].get("extra.regulation_reference"):
            for key in ("extra.regulation_type", "extra.regulation_reference"):
                if not values.get(key):
                    values[key] = candidates[0][key]
    if dossier.person_id:
        person = db.get(JavieraLocalPerson, dossier.person_id)
        if person and person.org_id == dossier.org_id and person.company_id == dossier.company_id:
            known = (person.details or {}).get("javiera_document_defaults", {})
            personal_values = known.get("personal", {}) if isinstance(known, dict) else {}
            contract = known.get("contracts", {}).get(dossier.id, {}) if isinstance(known, dict) else {}
            for key in PERSONAL_DEFAULT_KEYS:
                value = personal_values.get(key) if isinstance(personal_values, dict) else None
                if key in values and not values[key] and isinstance(value, str) and value.strip():
                    values[key] = value
            if code in {"labor_contract", "transfer_addendum", "extension_addendum"}:
                for key in CONTRACT_DEFAULT_KEYS:
                    value = contract.get(key) if isinstance(contract, dict) else None
                    if key in values and not values[key] and isinstance(value, str) and value.strip():
                        values[key] = value
    if code == "labor_contract" and use_contract_profile and company:
        profiles = (company.details or {}).get("javiera_contract_profiles", {})
        profile = profiles.get(studio_role(values.get("role")), {}) if isinstance(profiles, dict) else {}
        if isinstance(profile, dict):
            for key in CONTRACT_DEFAULT_KEYS:
                if key in values and not values[key] and isinstance(profile.get(key), str):
                    values[key] = profile[key]
    for keys, scope_filter in ((personal, JavieraStudioDraft.dossier_id == dossier.id),
                               (common, JavieraLocalDossier.company_id == dossier.company_id)):
        pending = {k for k in keys if k in values and not values[k]}
        if not pending:
            continue
        prior = db.scalars(select(JavieraStudioDraft.content).join(JavieraLocalDossier).where(
            JavieraStudioDraft.org_id == dossier.org_id, JavieraLocalDossier.org_id == dossier.org_id,
            JavieraLocalDossier.site_id == dossier.site_id, scope_filter,
            JavieraStudioDraft.revision > 1, draft_scope(user),
        ).order_by(JavieraStudioDraft.updated_at.desc()).limit(20))
        for draft in prior:
            for key in tuple(pending):
                value = draft.get("values", {}).get(key)
                if isinstance(value, str) and value.strip():
                    values[key] = value
                    pending.remove(key)
            if not pending:
                break


# These details concern the same worksite, employer and role. The user must
# explicitly confirm that they are reusable. Event facts are excluded.
PREVENTION_CONTEXT_KEYS = ("event.risk_matrix", "event.preventive_program",
                           "event.work_front", "event.emergency_plan",
                           "event.hds_reference")


COMPANY_DEFAULT_KEYS = (
    "extra.employer_address", "extra.employer_city", "extra.employer_commune",
    "extra.employer_phone", "extra.employer_email", "extra.site_address",
    "extra.representative_name", "extra.representative_rut", "extra.representative_nationality",
    "extra.principal_company", "extra.principal_rut", "extra.specialty",
    "extra.regulation_type", "extra.regulation_version", "extra.regulation_effective_date",
    "extra.regulation_reference", "extra.contract_city",
)
PERSONAL_DEFAULT_KEYS = (
    "extra.worker_birthdate", "extra.worker_nationality", "extra.worker_address",
    "extra.worker_commune", "extra.worker_email", "extra.worker_phone",
    "extra.worker_marital_status", "extra.afp", "extra.health_provider",
)
CONTRACT_DEFAULT_KEYS = (
    "employment_type", "contract.kind", "contract.service", "contract.hours",
    "contract.salary", "contract.schedule", "contract.payment_method",
    "extra.payment_frequency",
)


class PreventionContextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)


class DocumentDefaultsInput(PreventionContextInput):
    save_role_profile: bool = False


class BulkTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    revision: int = Field(ge=1)


class BulkCommonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: BulkTarget
    targets: list[BulkTarget] = Field(min_length=1, max_length=9)
    overwrite: bool = False


@router.post("/dossiers/{ident}/drafts/bulk-common")
def bulk_common(ident: str, payload: BulkCommonInput,
                user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    """Apply permanent fields within the exact dossier as one transaction."""
    dossier = owned(db, JavieraLocalDossier, ident, user)
    revisions = {item.id: item.revision for item in [payload.source, *payload.targets]}
    if len(revisions) != len(payload.targets) + 1:
        raise HTTPException(422, "No repitas un documento en la selección.")
    rows = {row.id: row for row in db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == dossier.id,
        JavieraStudioDraft.id.in_(list(revisions)), draft_scope(user)).order_by(JavieraStudioDraft.id).with_for_update())}
    if set(rows) != set(revisions):
        raise HTTPException(404, "Un documento no pertenece al expediente.")
    if any(row.revision != revisions[ident] for ident, row in rows.items()):
        raise HTTPException(409, "Un documento cambió. Recarga toda la selección antes de modificar.")
    source_row = rows[payload.source.id]
    source = Content.model_validate(source_row.content)
    invalid = {error.split(":",1)[0] for error in status(source_row.code, source)["errors"]}
    keys = {*COMPANY_DEFAULT_KEYS, *PERSONAL_DEFAULT_KEYS}
    if source_row.code == "labor_contract":
        keys.update(CONTRACT_DEFAULT_KEYS)
    values = {key: source.values[key] for key in keys
              if key not in invalid and source.values.get(key, "").strip()}
    touched = 0
    result = []
    for target in payload.targets:
        row = rows[target.id]
        content = Content.model_validate(row.content)
        allowed = set(document_fields(row.code))
        changes = {key: value for key, value in values.items()
                   if key in allowed and key in content.values and content.values[key] != value
                   and (payload.overwrite or not content.values[key].strip())}
        if changes:
            content.values.update(changes)
            check_design(row.code, content)
            check_identity(row.code, content, snapshot(db, user, dossier, row.code))
            conflict = source_conflict(row.provenance, content)
            if conflict:
                raise HTTPException(409, conflict)
            row.content = content.model_dump()
            row.revision += 1
            row.updated_by, row.updated_at = user.id, utcnow()
            db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                              action="javiera.studio.bulk_common", resource_id=row.id))
            touched += len(changes)
        result.append(serialize(row))
    db.commit()
    return {"changed_fields": touched, "drafts": result}


@router.post("/drafts/{ident}/document-defaults")
def save_document_defaults(ident: str, payload: DocumentDefaultsInput,
                           user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    draft = owned(db, JavieraStudioDraft, ident, user)
    if draft.revision != payload.expected_revision:
        raise HTTPException(409, "Guarda la revisión actual antes de guardar datos reutilizables.")
    dossier = owned(db, JavieraLocalDossier, draft.dossier_id, user)
    company = db.scalar(select(JavieraLocalCompany).where(
        JavieraLocalCompany.id == dossier.company_id, JavieraLocalCompany.org_id == user.org_id,
        JavieraLocalCompany.site_id == dossier.site_id).with_for_update())
    if not company:
        raise HTTPException(404, "Empresa no encontrada")
    content = Content.model_validate(draft.content)
    values = content.values
    invalid_fields = {error.split(":", 1)[0] for error in status(draft.code, content)["errors"]}
    def selected(keys):
        return {key: values[key].strip() for key in keys if key not in invalid_fields
                and values.get(key, "").strip()}
    common = selected(COMPANY_DEFAULT_KEYS)
    personal = selected(PERSONAL_DEFAULT_KEYS)
    contract = selected(CONTRACT_DEFAULT_KEYS) if draft.code == "labor_contract" else {}
    if not common and not personal and not contract:
        raise HTTPException(422, "Este documento no contiene datos permanentes nuevos para reutilizar.")
    details = dict(company.details or {})
    if payload.save_role_profile:
        role = studio_role(values.get("role"))
        if (draft.code != "labor_contract" or not role or not status(draft.code, content)["can_issue"]
                or not all(key in contract for key in CONTRACT_DEFAULT_KEYS)):
            raise HTTPException(422, "Completa y revisa el contrato antes de guardar sus condiciones como perfil del cargo.")
        profiles = dict(details.get("javiera_contract_profiles") or {})
        profiles[role] = contract
        details["javiera_contract_profiles"] = profiles
    details["javiera_document_defaults"] = {**(details.get("javiera_document_defaults") or {}), **common}
    company.details = details
    if dossier.person_id and (personal or contract):
        person = db.scalar(select(JavieraLocalPerson).where(
            JavieraLocalPerson.id == dossier.person_id,
            JavieraLocalPerson.org_id == user.org_id,
            JavieraLocalPerson.company_id == company.id).with_for_update())
        if not person:
            raise HTTPException(404, "Trabajador no encontrado")
        details = dict(person.details or {})
        known = dict(details.get("javiera_document_defaults") or {})
        known["personal"] = {**(known.get("personal") or {}), **personal}
        contracts = dict(known.get("contracts") or {})
        if contract:
            contracts[dossier.id] = {**(contracts.get(dossier.id) or {}), **contract}
        known["contracts"] = contracts
        details["javiera_document_defaults"] = known
        person.details = details
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                      action="javiera.document_defaults_saved", resource_id=dossier.id))
    db.commit()
    return {"saved": len(common) + len(personal) + len(contract)}


@router.post("/drafts/{ident}/prevention-context")
def save_prevention_context(ident: str, payload: PreventionContextInput,
                            user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    draft = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.id == ident, JavieraStudioDraft.org_id == user.org_id, draft_scope(user)
    ).with_for_update().execution_options(populate_existing=True))
    if draft is None:
        raise HTTPException(404, "Borrador no encontrado")
    if draft.revision != payload.expected_revision:
        raise HTTPException(409, "El borrador cambió. Guarda antes de reutilizar datos.")
    if draft.code != "irl":
        raise HTTPException(422, "Guarda el contexto preventivo desde un IRL.")
    dossier = owned(db, JavieraLocalDossier, draft.dossier_id, user)
    company = db.scalar(select(JavieraLocalCompany).where(
        JavieraLocalCompany.id == dossier.company_id,
        JavieraLocalCompany.org_id == user.org_id,
        JavieraLocalCompany.site_id == dossier.site_id,
    ).with_for_update())
    if company is None:
        raise HTTPException(404, "Empresa de esta obra no encontrada")
    content = Content.model_validate(draft.content)
    values = content.values
    role = studio_role(values.get("role"))
    if not role:
        raise HTTPException(422, "Selecciona el cargo del IRL.")
    profile = {key: values[key].strip() for key in (*PREVENTION_CONTEXT_KEYS, "event.instructor")
               if values.get(key, "").strip()}
    if not profile:
        raise HTTPException(422, "Completa los datos preventivos que quieras reutilizar.")
    details = dict(company.details or {})
    stored = details.get("javiera_prevention_profiles", {})
    profiles = dict(stored) if isinstance(stored, dict) else {}
    profiles[role] = profile
    details["javiera_prevention_profiles"] = profiles
    if profile.get("event.instructor"):
        details["javiera_irl_instructor"] = profile["event.instructor"]
    from .javiera_irl_dpr import PRODUCT, _split, HDS_PAPER_MARKER
    from .javiera_studio import SECTIONS
    section = next((b for b in content.blocks if b.section == SECTIONS["irl"][3]), None)
    hds_profiles = dict(details.get("javiera_hds_profiles") or {})
    hds_profiles.pop(role, None)
    approved_chemical = any(rev.get("kind") == "SUSTANCIAS" for rev in (draft.provenance.get("reference") or {}).get("native_matrix_revisions", []))
    if section and HDS_PAPER_MARKER not in section.text and (section.text != draft.provenance.get("hds_suggestion") or approved_chemical) and values.get("event.hds_reference","").strip() and values.get("event.work_front","").strip():
        from .javiera_preventive_audit import hds_issues, hds_reference_issues
        substances = []
        try:
            substances = _split(section.text, PRODUCT)
        except ValueError:
            prefix, sep, reason = section.text.strip().partition(":")
            if sep and reason.strip() and prefix.casefold() == "sin productos ni sustancias aplicables":
                substances = [reason.strip()] + ["No aplica"] * (len(PRODUCT) - 1)
        if substances and not hds_issues(substances) and not hds_reference_issues(substances, values["event.hds_reference"], work_front=values["event.work_front"]):
            hds_profiles[role] = {"text": section.text, "front": values["event.work_front"],
                                  "reference": values["event.hds_reference"],
                                  "sha256": (draft.provenance.get("reference") or {}).get("sha256")}
    if role not in hds_profiles:
        profile.pop("event.hds_reference", None)
    details["javiera_hds_profiles"] = hds_profiles
    company.details = details
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id,
                      action="javiera.prevention_context_saved", resource_id=company.id))
    db.commit()
    return {"saved": len(profile), "role": role}


def locked_dossier(db, user, ident):
    row = db.scalar(select(JavieraLocalDossier).where(
        JavieraLocalDossier.id == ident, JavieraLocalDossier.org_id == user.org_id
    ).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "Ingreso no encontrado")
    return row


@router.delete("/drafts/{ident}")
def delete_draft(ident: str, expected_revision: int = Query(..., ge=1),
                 user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    row = owned(db, JavieraStudioDraft, ident, user)
    locked_dossier(db, user, row.dossier_id)
    row = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.id == ident, JavieraStudioDraft.org_id == user.org_id, draft_scope(user)
    ).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "Borrador no encontrado")
    if row.revision != expected_revision:
        raise HTTPException(409, "El borrador cambió. Recarga antes de eliminar.")
    issues = db.scalars(select(JavieraLocalIssue).where(
        JavieraLocalIssue.org_id == user.org_id, JavieraLocalIssue.dossier_id == row.dossier_id))
    if any((issue.snapshot or {}).get("draft") == row.id for issue in issues):
        raise HTTPException(409, "Este documento ya tiene una emisión. Se conserva su historial.")
    db.delete(row)
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.deleted", resource_id=ident))
    db.commit()
    return {"deleted": True}


@router.delete("/dossiers/{ident}")
def delete_dossier(ident: str, expected_revision: int = Query(..., ge=1),
                   user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    dossier = locked_dossier(db, user, ident)
    if dossier.revision != expected_revision:
        raise HTTPException(409, "El ingreso cambió. Recarga antes de eliminar.")
    if user.role != "admin":
        raise HTTPException(403, "Solo administración puede eliminar un expediente compartido. Elimina tus propios borradores individualmente.")
    # Do not erase immutable issues, packages, quality history or operational identities.
    for model in (JavieraLocalIssue, JavieraLocalBatch, JavieraQualityCheck):
        if db.scalar(select(model.id).where(model.org_id == user.org_id,
                     model.dossier_id == ident).limit(1)):
            raise HTTPException(409, "Este ingreso tiene historial. No se puede eliminar.")
    drafts = db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == ident
    ).order_by(JavieraStudioDraft.id).with_for_update()).all()
    for row in drafts:
        db.delete(row)
    person_id = dossier.person_id
    db.delete(dossier)
    db.flush()
    # A newly created documentary person with no other dossier can be removed.
    # An imported worker is never removed and no operational table is written.
    if person_id:
        person = db.scalar(select(JavieraLocalPerson).where(
            JavieraLocalPerson.id == person_id, JavieraLocalPerson.org_id == user.org_id
        ).with_for_update())
        if person and not person.source_worker_id and not db.scalar(
            select(JavieraLocalDossier.id).where(JavieraLocalDossier.org_id == user.org_id,
                JavieraLocalDossier.person_id == person_id).limit(1)):
            db.delete(person)
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.dossier_deleted", resource_id=ident))
    db.commit()
    return {"deleted": True}


@router.post("/dossiers/{ident}/drafts")
def create(ident: str, payload: CreateDraft, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    if payload.code not in DOCUMENT_BY_CODE:
        raise HTTPException(422, "Tipo documental desconocido")
    dossier = locked_dossier(db, user, ident)
    if payload.code == "sworn_declaration" and dossier.person_id:
        raise HTTPException(422, "La declaración de empresa sin trabajador exige un expediente de empresa separado")
    if payload.code not in {"sworn_declaration", "pts"} and not dossier.person_id:
        raise HTTPException(422, "Selecciona un expediente individual para este documento")
    data = snapshot(db, user, dossier, payload.code)
    if payload.code == "pts" and not dossier.person_id and not payload.role.strip():
        raise HTTPException(422, "Selecciona el cargo para el PTS de empresa")
    if payload.role.strip():
        data["role"] = payload.role.strip()
    try:
        provenance = {
            "dossier_revision": dossier.revision, "format": None, "historical_template_revision": None,
            "reference": None, "relationship": dossier.relationship,
            "locked_fields": [key for key in IDENTITY_FIELDS if field(data, key)],
        }
        base_role = str(data.get("role") or "")
        role, act = scope(payload.code, base_role, payload.activity if normalize_cargo(base_role) else "")
        format_row = None
        # Preserve existing format keys. Prefer an exact match before using a
        # canonical alias, and an activity-specific format before a generic one.
        alias = studio_role(role)
        for candidate_role, candidate_act in format_candidates(role, act):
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
            content = initial(payload.code, data, payload.activity)
        if payload.guided:
            guided_defaults(db, dossier, payload.code, content, user,
                            use_contract_profile=payload.use_contract_profile)
            provenance["guided"] = True
            if payload.code == "labor_contract" and payload.use_contract_profile:
                provenance["reference_warnings"] = [
                    "Se solicitaron condiciones laborales guardadas del cargo. Confirma que coinciden con el acuerdo de este trabajador."
                ]
        # JAVIERA's native workflow is self-contained: no Excel upload,
        # workbook service, LibreOffice or private file is needed to prepare drafts.
        # Keep original catalog evidence intact; user-edited designs live in the DB.
        ref = (overlay_native_catalog(db, user.org_id, payload.code, base_role, catalog_reference())
               if payload.code in {"irl", "pts"} else None)
        use_reference = payload.include_reference or payload.guided
        specific = activity_profile(base_role, payload.activity) if payload.code == "pts" and use_reference else None
        profile = (specific or technical_profile(base_role)) if payload.code == "pts" and use_reference else None
        if profile and (specific or not (ref or {}).get("native_matrix_revisions")):
            apply_profile(content, profile, custom=bool(format_row))
            content = Content.model_validate(content.model_dump())
            provenance["reference"] = {
                "role": alias, "revision": PTS_PROFILE_REVISION, "status": "REFERENCE_PENDING_REVIEW",
                "source": "javiera_pts_por_actividad" if specific else "javiera_pts_por_cargo", "imported_sections": len(profile["stages"]),
                **({"activity": payload.activity, "activity_catalog_revision": "PTS-ACT-03"} if specific else {}),
            }
            if payload.guided and specific:
                if not format_row:
                    content.title = "PTS — " + payload.activity
                values = content.values
                suggestions = {
                    "event.work_front": values.get("site.name", ""),
                    "event.pts_scope": profile["scope"],
                    "event.control_references": profile["prerequisites"],
                    "event.stop_conditions": profile["stop"],
                    "event.work_closeout": profile["stages"][-1][-1],
                }
                # A proposal describes what to verify; it does not represent an
                # approved worksite plan, actual authorization or inspection.
                for key, value in suggestions.items():
                    if key != "event.work_front" or not values.get(key):
                        values[key] = value
                if not values.get("event.emergency_plan"):
                    values["event.emergency_plan"] = (
                        "Antes de iniciar, confirmar con la supervisión el plan de emergencia vigente, alarma, "
                        "ruta de evacuación, punto de encuentro y contacto del frente. No iniciar sin instrucción "
                        "sobre estos datos. Ante una emergencia, detener la tarea, dar aviso y aplicar el plan "
                        "de la obra; no intervenir fuera de la competencia y medios autorizados."
                    )
            provenance["reference_warnings"] = [
                ("Pauta técnica por actividad. Los controles son requisitos a comprobar; no acreditan autorización ni condiciones reales. " if specific else "Pauta técnica del cargo. ") + "Define las tareas incluidas y excluidas para este frente "
                "y adapta las etapas, controles y verificaciones antes de emitir."
            ]
        elif payload.code == "irl" or (use_reference and payload.code == "pts"):
            extra = import_reference(payload.code, base_role, ref)
            warnings = reference_warnings(payload.code, base_role, ref)
            if not extra and not warnings:
                warnings = ["No se encontraron referencias para este cargo. Verifica el cargo y prepara otro borrador."]
            provenance["reference_warnings"] = warnings
            if extra and (not format_row or payload.code == "irl"):
                integrate(content, payload.code, extra, source=ref)
                content = Content.model_validate(content.model_dump())
            elif extra:
                content = Content.model_validate({**content.model_dump(), "blocks":
                    [b.model_dump() for b in [*content.blocks, *extra]]})
            if payload.code == "irl":
                from .javiera_studio import _references
                from .javiera_irl_dpr import PRODUCT
                records, _ = _references("irl", base_role, ref)
                chemicals = [r["sections"] for r in records if r["kind"] == "SUSTANCIAS"]
                # Do not guess among multiple distinct source rows.
                if len(chemicals) == 1 and len(chemicals[0]) == len(PRODUCT) and all(str(v).strip() for v in chemicals[0]):
                    provenance["hds_suggestion"] = "\n\n".join(
                        f"{label}:\n{value}" for label, value in zip(PRODUCT, chemicals[0]))
                if payload.guided:
                    # Fill the one already-audited gap as an editable technical
                    # proposal, not as proof of the worksite's actual controls.
                    if studio_role(base_role) == "CARPINTERO":
                        from .javiera_irl_corrective_drafts import CARPINTERO_ROW40_DRAFT
                        task = "Inspección, mantención y almacenamiento de EPP y extensiones eléctricas"
                        hazard = "Cables eléctricos en el suelo expuestos al tránsito, enchufes dañados y EPP en mal estado."
                        for block in content.blocks:
                            if block.kind != "table":
                                continue
                            for risk in block.rows[1:]:
                                if len(risk) == 4 and risk[:2] == [task, hazard] and not risk[2].strip() and not risk[3].strip():
                                    risk[2] = CARPINTERO_ROW40_DRAFT["risk_suggestion"]
                                    risk[3] = CARPINTERO_ROW40_DRAFT["controls_suggestion"]
                                    provenance["reference_warnings"].append(
                                        "Fila 40 completada con una propuesta técnica editable. Confirma su aplicación a la faena."
                                    )
                    company = owned(db, JavieraLocalCompany, dossier.company_id, user)
                    saved_hds = (company.details or {}).get("javiera_hds_profiles", {})
                    saved_hds = saved_hds.get(studio_role(base_role), {}) if isinstance(saved_hds, dict) else {}
                    if (isinstance(saved_hds, dict) and saved_hds.get("sha256") == ref.get("source_sha256")
                            and saved_hds.get("front") == content.values.get("event.work_front")
                            and saved_hds.get("reference") == content.values.get("event.hds_reference")
                            and saved_hds.get("text")):
                        from .javiera_studio import SECTIONS
                        section = next((b for b in content.blocks if b.section == SECTIONS["irl"][3]), None)
                        if section:
                            section.text = saved_hds["text"]
                            provenance["prevention_reused"] = all(
                                content.values.get(key, "").strip()
                                for key in (*PREVENTION_CONTEXT_KEYS, "event.instructor"))
            evidence = reference_row_provenance(payload.code, base_role, ref)
            if extra or evidence:
                provenance["reference"] = {"role": studio_role(base_role), "revision": ref.get("revision"),
                    "sha256": ref.get("source_sha256"), "status": "REFERENCE_PENDING_REVIEW",
                    "imported_sections": len(extra), "source_rows": evidence,
                    "catalog_sha256": ref.get("catalog_sha256"), "source_status": ref.get("status"),
                    "source": "javiera_native_matrices" if ref.get("native_matrix_revisions") else "javiera_native_catalog",
                    "native_matrix_revisions": ref.get("native_matrix_revisions", [])}
    except (ValueError, OSError) as exc:
        raise HTTPException(422, "No se pudo preparar el contenido de origen; revisa la extensión y fuente.") from exc
    if payload.code == "irl":
        from .javiera_irl_dpr import prepare_products, WORK, COLUMNS
        if payload.guided and not (ref or {}).get("native_matrix_revisions"):
            from .javiera_irl_role_drafts import proposal_for
            from .javiera_role_scope_drafts import ROLE_SCOPE, ROLE_LIMITS
            from .javiera_preventive_audit import parse_risk
            from .javiera_studio import SECTIONS
            proposal = proposal_for(studio_role(base_role))
            if proposal:
                scope_data = ROLE_SCOPE[proposal["role"]]
                job = next((b for b in content.blocks if b.section == SECTIONS["irl"][0]), None)
                tables = [b for b in content.blocks if b.kind == "table" and b.rows and b.rows[0] == COLUMNS]
                if job and tables:
                    job.text = "\n\n".join(f"{label}:\n{value}" for label, value in zip(WORK, [scope_data[1] + " " + ROLE_LIMITS[proposal["role"]], *scope_data[2:]]))
                    tables[0].rows = [COLUMNS, *[list(parse_risk(section)) for section in proposal["sections"]]]
                    from .javiera_pts_role_drafts import pts_proposal
                    procedure = next((b for b in content.blocks if b.section == SECTIONS["irl"][2]), None)
                    if procedure:
                        pts = pts_proposal(proposal["role"], None)
                        procedure.text = pts["sections"][3] + "\n\n" + pts["sections"][7] + "\n\nAntes de empezar, verificar los controles de la matriz y los criterios del PTS específico asignado; detener ante cambios o controles críticos ausentes."
                    for table in tables[1:]:
                        content.blocks.remove(table)
                    provenance["technical_draft_revision"] = proposal["revision"]
                    provenance["technical_draft_row_count"] = len(proposal["sections"])
                    provenance["technical_draft_required_tasks"] = proposal["required_tasks"]
                    provenance["technical_draft_activity_coverage"] = proposal["activity_coverage"]
                    provenance["reference_warnings"].append(
                        "IRL diferenciado por oficio; conserva trazabilidad del catálogo histórico. Propuesta técnica: confirmar tareas, MIPER, condiciones y HDS reales antes de emitir."
                    )
        prepare_products(content, provenance.get("hds_suggestion"))
    row = JavieraStudioDraft(org_id=user.org_id, dossier_id=dossier.id, code=payload.code,
                            content=content.model_dump(), provenance=provenance, updated_by=user.id)
    db.add(row)
    db.flush()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.created", resource_id=row.id))
    db.commit()
    return serialize(row)


@router.put("/drafts/{ident}")
def save(ident: str, payload: UpdateDraft, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    row = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.id == ident, JavieraStudioDraft.org_id == user.org_id, draft_scope(user)
    ).with_for_update())
    if row is None:
        raise HTTPException(404, "Borrador no encontrado")
    if row.revision != payload.expected_revision:
        raise HTTPException(409, "El borrador cambió. Recarga antes de guardar.")
    check_design(row.code, payload.content)
    conflict = source_conflict(row.provenance, payload.content)
    if conflict:
        raise HTTPException(409, conflict)
    if any(not field.label.strip() for field in payload.content.extra_fields):
        raise HTTPException(422, "Completa los nombres de los datos adicionales.")
    dossier = owned(db, JavieraLocalDossier, row.dossier_id, user)
    data = snapshot(db, user, dossier, row.code)
    check_identity(row.code, payload.content, data)
    allowed = set(document_fields(row.code)) | {field.key for field in payload.content.extra_fields}
    if payload.content.values.keys() - allowed:
        raise HTTPException(422, "Hay datos que no pertenecen a este documento. Recarga el borrador.")
    if row.code == "pts_receipt":
        for key in PTS_RECEIPT_DERIVED:
            payload.content.values.pop(key, None)
        payload.content.values.update(pts_receipt_values(db, user, dossier.id, payload.content))
    if row.code == "irl":
        from .javiera_irl_dpr import prepare_products
        prepare_products(payload.content, row.provenance.get("hds_suggestion"))
    row.content = payload.content.model_dump()
    row.revision += 1
    row.updated_by, row.updated_at = user.id, utcnow()
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.studio.saved", resource_id=row.id))
    db.commit()
    return serialize(row)


@router.get("/drafts/{ident}/pdf")
def pdf(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db),
        expected_revision: int | None = Query(None, ge=1)):
    row = owned(db, JavieraStudioDraft, ident, user)
    if expected_revision is not None and row.revision != expected_revision:
        raise HTTPException(409, "El borrador cambió antes de previsualizar. Recarga la última revisión.")
    try:
        content = prepared_content(row)
        conflict = source_conflict(row.provenance, content)
        if conflict:
            raise HTTPException(409, conflict)
        if row.code == "pts_receipt":
            content.values.update(pts_receipt_values(db, user, row.dossier_id, content))
        if row.code == "irl":
            # A structurally complete IRL can be visually reviewed while its
            # HDS remains unverified. Do not emit it or render it as verified.
            from .javiera_irl_dpr import components_result
            parts, error = components_result(content)
            if error:
                raise HTTPException(422, error)
            errors = serialize(row)["status"]["errors"]
            non_hds = [e for e in errors if not e.startswith("event.hds_reference:")]
            if non_hds:
                raise HTTPException(422, non_hds[0])
            if errors:
                content.values["event.hds_reference"] = ""
        raw = render_draft(row.code, content)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(422, "No se pudo paginar el borrador; revisa la extensión y las tablas.") from exc
    return Response(content=raw, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "Content-Disposition": inline_disposition(document_filename(row.code, content.model_dump()))})


class RegulationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specialty: str = Field(default="", max_length=240)
    address: str = Field(default="", max_length=240)
    email: str = Field(default="", max_length=240)
    administrator: str = Field(default="", max_length=240)
    complaint_contact: str = Field(min_length=2, max_length=120)
    other_measures: str = Field(min_length=2, max_length=60)
    fewer_than_ten: bool = False


def regulation_defaults(db, user, ident):
    dossier = owned(db, JavieraLocalDossier, ident, user)
    data = snapshot(db, user, dossier, "internal_rules_receipt")
    company = owned(db, JavieraLocalCompany, dossier.company_id, user)
    if company.site_id != dossier.site_id:
        raise HTTPException(409, "La empresa no corresponde a la obra del expediente.")
    extra = data.get("extra", {})
    return {"name": company.name, "rut": company.rut or "",
            "specialty": extra.get("specialty") or "", "address": extra.get("employer_address") or "",
            "email": extra.get("employer_email") or "",
            "administrator": (company.details or {}).get("administrator") or (company.details or {}).get("risk_administrator") or "",
            "complaint_contact": (company.details or {}).get("complaint_contact") or ""}


@router.get("/dossiers/{ident}/regulation")
def get_regulation(ident: str, user: User = Depends(javiera_access), db: Session = Depends(get_db)):
    return regulation_defaults(db, user, ident)


@router.post("/dossiers/{ident}/regulation/pdf")
def regulation_pdf(ident: str, payload: RegulationInput, user: User = Depends(javiera_access),
                   db: Session = Depends(get_db)):
    from .javiera_regulation import render_regulation
    data = regulation_defaults(db, user, ident)
    for key in ("specialty", "address", "email", "administrator", "other_measures", "complaint_contact"):
        if getattr(payload, key).strip():
            data[key] = getattr(payload, key).strip()
    try:
        raw = render_regulation(data, fewer_than_ten=payload.fewer_than_ten)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(raw, media_type="application/pdf", headers={
        "Cache-Control": "no-store", "Content-Disposition": inline_disposition(document_filename("", {"title": "Reglamento interno", "values": {"employer.name": data["name"]}}), "attachment")})






