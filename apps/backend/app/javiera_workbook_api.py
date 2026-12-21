"""Private Excel workspace, immutable revisions and reversible Javiera reset."""
from __future__ import annotations
import io
import json
import shutil
import time
import tempfile
from typing import Literal
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .javiera_excel import DOC_SHEETS, MAX_FILE, LayoutError
from .javiera_models import (JavieraDossier, JavieraIssue, JavieraHistory, JavieraTemplate,
    JavieraRevision, JavieraMatrix, JavieraExcelLayout, JavieraSignoff, JavieraReviewerAuthorization)
from .javiera_workbook import (MATRIX_SHEETS, cached_pdf, convert_pdf, digest, edit_workbook,
    inventory, read_sheet, resolve_sheet, roles, audit_preventive_master, repair_master, clean_master, run_calc, CONVERSIONS, fill_workbook)
from .javiera_workbook_models import (JavieraWorkbook, JavieraWorkbookHead,
    JavieraWorkbookValidation, JavieraReset, JavieraArchive)
from .models import AuditEvent, User, utcnow
from .security import administrator
from .xlsx_package import compatible_package
from .javiera_repair_catalog import proposed_repairs

router = APIRouter(prefix="/api/v1/javiera/workbook", tags=["Javiera · Excel maestro"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CellFormat(Strict):
    bold: bool | None = None
    italic: bool | None = None
    font_size: float | None = Field(default=None, ge=6, le=72)
    fill_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    align: Literal["left", "center", "right", "justify"] | None = None
    wrap: bool | None = None


class CellEdit(Strict):
    cell: str = Field(pattern=r"^[A-Z]{1,3}[1-9]\d{0,5}$")
    value: str | float | None = Field(default=None)
    formula: str | None = Field(default=None, max_length=15000)
    style_from: str | None = Field(default=None, pattern=r"^[A-Z]{1,3}[1-9]\d{0,5}$")
    row_height: float | None = Field(default=None, ge=10, le=409)
    format: CellFormat | None = None


class RevisionInput(Strict):
    expected_revision: int = Field(ge=1)
    sheet: str = Field(max_length=120)
    reason: str = Field(min_length=10, max_length=800)
    edits: list[CellEdit] = Field(min_length=1, max_length=500)


class RestoreInput(Strict):
    expected_revision: int = Field(ge=1)
    reason: str = Field(min_length=10, max_length=800)


class PreviewInput(Strict):
    code: str
    dossier_id: str


class CalculationInput(Strict):
    sheet: str = Field(max_length=120)
    start: int = Field(default=1, ge=1)
    count: int = Field(default=55, ge=1, le=100)
    dossier_id: str | None = None


class PublishInput(Strict):
    expected_revision: int = Field(ge=1)
    codes: list[str] = Field(min_length=1, max_length=10)


class ResetInput(Strict):
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=10, max_length=800)


def audit(db, user, action, ident):
    db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action=action, resource_id=ident))


def root_for(org_id: str) -> Path:
    return settings().document_dir / org_id / "javiera"


def workbook(db, user, ident: str) -> JavieraWorkbook:
    obj = db.get(JavieraWorkbook, ident)
    if not obj or obj.org_id != user.org_id: raise HTTPException(404, "Revisión Excel no encontrada")
    return obj


def raw_for(obj: JavieraWorkbook) -> bytes:
    path = Path(obj.path).resolve(); root = (root_for(obj.org_id) / "workbooks").resolve()
    if not path.is_relative_to(root) or not path.is_file(): raise HTTPException(404, "Excel privado no disponible")
    raw = path.read_bytes()
    if digest(raw) != obj.sha256: raise HTTPException(409, "La integridad del Excel cambió; restaura una revisión verificada")
    return raw


def original_for(db, obj: JavieraWorkbook) -> bytes:
    original = db.scalar(select(JavieraWorkbook).where(JavieraWorkbook.org_id == obj.org_id,
        JavieraWorkbook.sha256 == obj.original_sha256).order_by(JavieraWorkbook.revision.asc()))
    if not original:raise HTTPException(409,'No se encuentra el original inmutable para comprobar identidades')
    return raw_for(original)


def head_for(db, org_id: str):
    return db.get(JavieraWorkbookHead, org_id)


def _available_codes(obj: JavieraWorkbook | None) -> dict[str, str]:
    """Published source compatibility for a master already on the VPS."""
    if obj is None:
        return {}
    sheets = {item["name"].strip(): item for item in obj.inventory.get("sheets", [])}
    return {code: obj.id for code, sheet in DOC_SHEETS.items()
            if sheet in sheets and sheets[sheet].get("print_areas")}


def active_workbook(db, org_id: str, published: bool = False, code: str | None = None):
    head = head_for(db, org_id)
    if not head:
        return None
    ident = (head.publications.get(code) if published and code
             else head.published_id if published else head.current_id)
    if ident:
        return db.get(JavieraWorkbook, ident)
    # Legacy source was already imported but lacked an explicit publication.
    # Read-only fallback: no new approval, no DB mutation, no reupload.
    if published and code and head.current_id:
        current = db.get(JavieraWorkbook, head.current_id)
        return current if code in _available_codes(current) else None
    return None


def unarchived(model, org_id: str, kind: str):
    return ~model.id.in_(select(JavieraArchive.resource_id).where(
        JavieraArchive.org_id == org_id, JavieraArchive.kind == kind))


def check_print_areas(report: dict, codes: list[str] | None = None) -> None:
    """No permitir documentos sin sus límites aprobados para impresión.

    Se ejecuta al importar, guardar revisiones y publicar; un XLSX exportado
    por un editor que pierde definedNames ya no puede generar PDFs inválidos.
    """
    wanted = {DOC_SHEETS[code] for code in (codes or list(DOC_SHEETS))}
    missing = [row["name"] for row in report["sheets"]
               if row["name"].strip() in wanted and not row.get("print_areas")]
    if missing:
        raise LayoutError(
            "El Excel perdió el área de impresión de: " +
            ", ".join(sorted(missing)) +
            ". Recupera las áreas desde la plantilla original antes de importar."
        )


def write_revision(db, user, raw, reason, expected: int, parent: JavieraWorkbook | None = None, *, commit: bool = True):
    report = inventory(raw)
    check_print_areas(report)
    if parent is not None:
        old = parent.inventory
        if report["media"] != old.get("media", []):
            raise LayoutError("Una imagen original se perdió o cambió; restaura la plantilla y repite la edición.")
        old_prints = {row["name"]: row["print_areas"] for row in old["sheets"] if row.get("print_areas")}
        new_prints = {row["name"]: row["print_areas"] for row in report["sheets"] if row.get("print_areas")}
        if old_prints != new_prints:
            raise LayoutError("Las áreas de impresión cambiaron o desaparecieron; conserva las del Excel aprobado.")
    ident = str(uuid4()); revision = expected + 1
    head = head_for(db, user.org_id)
    if head is None:
        if expected != 0: raise HTTPException(409, "El libro cambió; recarga antes de guardar")
        head = JavieraWorkbookHead(org_id=user.org_id, revision=0, publications={})
        db.add(head)
        try: db.flush()
        except IntegrityError:
            db.rollback(); raise HTTPException(409, "Otro administrador importó el Excel; recarga") from None
    # Files supplied by the organization are existing templates, not new
    # approval requests. Register usable document sheets at each immutable
    # revision; the PDF generator still checks the chosen worker/role and
    # rejects incomplete or invalid outputs at issue time.
    sheets = {entry["name"].strip(): entry for entry in report["sheets"]}
    available = {code: ident for code, name in DOC_SHEETS.items()
                 if name in sheets and sheets[name].get("print_areas")}
    publications = {**(head.publications or {}), **available}
    changed = db.execute(update(JavieraWorkbookHead).where(
        JavieraWorkbookHead.org_id == user.org_id, JavieraWorkbookHead.revision == expected
    ).values(revision=revision, current_id=ident,
             publications=publications,
             published_id=ident if available else head.published_id),
        execution_options={"synchronize_session": False})
    if changed.rowcount != 1:
        db.rollback(); raise HTTPException(409, "Otro administrador guardó una revisión. Recarga y conserva tus cambios")
    folder = root_for(user.org_id) / "workbooks"; folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / (ident + ".xlsx")
    try:
        with path.open("xb") as f: f.write(raw)
        path.chmod(0o400)
        obj = JavieraWorkbook(id=ident, org_id=user.org_id, revision=revision,
            parent_id=parent.id if parent else None, path=str(path), sha256=digest(raw),
            original_sha256=parent.original_sha256 if parent else digest(raw), inventory=report,
            reason=reason, author_id=user.id)
        db.add(obj)
        audit(db, user, "javiera.workbook_saved", ident)
        if available:
            audit(db, user, "javiera.existing_source_registered", ident)
        if commit: db.commit()
        else: db.flush()
    except Exception:
        db.rollback(); path.unlink(missing_ok=True); raise
    if commit: db.expire_all()
    return obj


def summary(obj):
    return {"id": obj.id, "revision": obj.revision, "sha256": obj.sha256,
        "original_sha256": obj.original_sha256, "author_id": obj.author_id,
        "reason": obj.reason, "created_at": obj.created_at.isoformat(), "inventory": obj.inventory}


@router.get("")
def status(user: User = Depends(administrator), db: Session = Depends(get_db)):
    current = active_workbook(db, user.org_id); head = head_for(db, user.org_id)
    return {"current": summary(current) if current else None,
        "publications": {**(head.publications if head else {}),
                         **{code: ident for code, ident in _available_codes(current).items()
                            if not head or not head.publications.get(code)}},
        "engine": {"name": "LibreOffice Calc", "available": bool(settings().javiera_calc_url or shutil.which("libreoffice") or shutil.which("soffice")),
                   "warm": bool(settings().javiera_calc_url),
                   "max_parallel": 2},
        "documents": [{"code": code, "sheet": name} for code, name in DOC_SHEETS.items()]}


@router.post("/import")
async def import_workbook(expected_revision: int = 0, file: UploadFile = File(...),
                          user: User = Depends(administrator), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(422, "Selecciona un archivo .xlsx sin macros")
    raw = await file.read(MAX_FILE + 1)
    created = []
    try:
        report = inventory(raw)
        names = {s["name"].strip() for s in report["sheets"]}
        required = {"Datos Contrato", "MATRIZ IRL", "MATRIZ PTS", "Matriz IRL Optimizada", *DOC_SHEETS.values()}
        missing = required - names
        if missing:
            raise LayoutError("El Excel maestro está incompleto. Faltan hojas IRL/PTS o documentos: " + ", ".join(sorted(missing)))
        check_print_areas(report)
        # Finish both packages before making either revision active.
        repaired, notes = repair_master(raw)
        repaired = clean_master(repaired)
        inventory(repaired)
        obj = write_revision(db, user, raw, "Importación íntegra del Excel maestro original", expected_revision, commit=False)
        created.append(Path(obj.path))
        obj = write_revision(db, user, repaired,
            "Datos de ejemplo vaciados; original conservado. " + "; ".join(notes)[:730], obj.revision, obj, commit=False)
        created.append(Path(obj.path))
        db.commit(); db.expire_all()
    except Exception as exc:
        db.rollback()
        for path in created: path.unlink(missing_ok=True)
        if isinstance(exc, LayoutError): raise HTTPException(422, str(exc)) from None
        raise
    return summary(obj)


class KnownRepairInput(Strict):
    expected_revision: int = Field(ge=1)
    confirmation: Literal["CREAR_BORRADOR_PREVENTIVO"]


@router.post("/{ident}/repair-known-gaps")
def repair_known_gaps(ident: str, payload: KnownRepairInput,
                      user: User = Depends(administrator),
                      db: Session = Depends(get_db)):
    """Create a new draft from verified source fixes; keep original immutable."""
    obj = workbook(db, user, ident)
    head = db.scalar(select(JavieraWorkbookHead).where(
        JavieraWorkbookHead.org_id == user.org_id).with_for_update())
    if not head or head.current_id != obj.id or obj.revision != payload.expected_revision:
        raise HTTPException(409, "El Excel cambió. Abre la revisión actual antes de reparar")
    raw = compatible_package(raw_for(obj), original_for(db, obj))
    try:
        changes, details = proposed_repairs(raw)
        if not changes:
            raise HTTPException(409, "No existen reparaciones verificadas pendientes")
        for sheet, edits in changes.items():
            raw = edit_workbook(raw, sheet, edits)
        corrected = write_revision(
            db, user, raw,
            "Reparación técnica de datos existentes, declarada por administrador: " +
            ", ".join(details)[:520],
            obj.revision, obj,
        )
    except LayoutError as exc:
        raise HTTPException(422, str(exc)) from None
    return {
        **summary(corrected), "corrected_cells": details,
        "ready_without_approval_step": True,
    }


@router.get("/revisions")
def revisions(user: User = Depends(administrator), db: Session = Depends(get_db)):
    return [summary(obj) for obj in db.scalars(select(JavieraWorkbook).where(
        JavieraWorkbook.org_id == user.org_id).order_by(JavieraWorkbook.revision.desc()).limit(100))]


@router.get("/{ident}/sheet")
def get_sheet(ident: str, name: str, start: int = 1, count: int = 60,
              user: User = Depends(administrator), db: Session = Depends(get_db)):
    if start < 1 or not 1 <= count <= 100: raise HTTPException(422, "Rango de hoja fuera del límite")
    try: return read_sheet(raw_for(workbook(db, user, ident)), name, start, count)
    except LayoutError as e: raise HTTPException(422, str(e)) from None


@router.get("/{ident}/roles")
def get_roles(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    return roles(raw_for(workbook(db, user, ident)))


@router.get("/{ident}/audit/preventive")
def audit_preventive(ident: str, user: User = Depends(administrator),
                     db: Session = Depends(get_db)):
    obj = workbook(db, user, ident)
    raw = raw_for(obj)
    report = audit_preventive_master(raw)
    # The user's corrected workbook already supplied these exact values.
    # Expose a guarded recovery option; no approval or fresh import required.
    repairs, cells = proposed_repairs(raw)
    report["recovery"] = {"available": bool(repairs), "cells": cells}
    return report


@router.post("/{ident}/calculate-sheet")
def calculate_sheet(ident: str, payload: CalculationInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    raw = raw_for(workbook(db, user, ident))
    if payload.dossier_id:raw = fill_workbook(raw,dossier_data(db,user,payload.dossier_id),'labor_contract')
    if not CONVERSIONS.acquire(timeout=15): raise HTTPException(503, "El motor está ocupado; vuelve a intentarlo")
    try:
        with tempfile.TemporaryDirectory(prefix="galant-recalculate-") as temp:
            calculated = run_calc(raw, Path(temp))
            return read_sheet(calculated, payload.sheet, payload.start, payload.count)
    except LayoutError as exc: raise HTTPException(422, str(exc)) from None
    finally: CONVERSIONS.release()


@router.get("/{ident}/download")
def download(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    obj = workbook(db, user, ident); raw = raw_for(obj)
    raw = compatible_package(raw, original_for(db, obj))
    return Response(raw, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="GALANT_Maestro_r{obj.revision}.xlsx"',
                             "Cache-Control": "no-store", "X-Content-SHA256": digest(raw)})


@router.post("/{ident}/edit")
def edit(ident: str, payload: RevisionInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    obj = workbook(db, user, ident); head = head_for(db, user.org_id)
    if head.current_id != obj.id or obj.revision != payload.expected_revision:
        raise HTTPException(409, "Abre la revisión actual antes de guardar")
    try:
        changes = [e.model_dump(exclude_unset=True) for e in payload.edits]
        for change in changes:
            if change.get("format"):
                change["format"] = {k:v for k,v in change["format"].items() if v is not None}
        if len(json.dumps(changes)) > 1_000_000: raise LayoutError("La edición supera el tamaño permitido")
        raw = edit_workbook(compatible_package(raw_for(obj), original_for(db, obj)), payload.sheet, changes)
        return summary(write_revision(db, user, raw, payload.reason, payload.expected_revision, obj))
    except LayoutError as e: raise HTTPException(422, str(e)) from None


@router.post("/{ident}/restore")
def restore(ident: str, payload: RestoreInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    obj = workbook(db, user, ident)
    return summary(write_revision(db, user, raw_for(obj), payload.reason, payload.expected_revision, obj))


def dossier_data(db, user, ident):
    from .javiera_api import dossier
    return dossier(db, user, ident).data


@router.post("/{ident}/preview")
def preview(ident: str, payload: PreviewInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    obj = workbook(db, user, ident)
    if payload.code not in DOC_SHEETS: raise HTTPException(404, "Documento desconocido")
    data = dossier_data(db, user, payload.dossier_id)
    from .javiera_api import evaluated
    check = next(item for item in evaluated(db, user, data, payload.dossier_id) if item['code'] == payload.code)
    if not check['can_preview']:
        from .javiera_studio import LABELS
        missing = [LABELS.get(key, key) for key in check["missing_fields"]]
        errors = [LABELS.get(key, key) + separator + detail
                  for key, separator, detail in (error.partition(":") for error in check["blocking_errors"])]
        raise HTTPException(409, {
            "reason": check["reason"] or "Revisa los antecedentes del expediente.",
            "missing": missing,
            "errors": errors,
        })
    try:
        raw, report = cached_pdf(raw_for(obj), payload.code, data, user.org_id,
                                root_for(user.org_id) / "pdf-cache", True,
                                reference=original_for(db,obj), dossier_id=payload.dossier_id,
                                template_revision=obj.revision)
    except LayoutError as e: raise HTTPException(422, str(e)) from None
    existing = db.scalar(select(JavieraWorkbookValidation).where(
        JavieraWorkbookValidation.workbook_id == obj.id, JavieraWorkbookValidation.code == payload.code))
    if existing: existing.result = report
    else: db.add(JavieraWorkbookValidation(org_id=user.org_id, workbook_id=obj.id, code=payload.code, result=report))
    audit(db, user, "javiera.workbook_preview_checked", obj.id); db.commit()
    return Response(raw, media_type="application/pdf", headers={
        "X-Galant-Cache": "hit" if report["cache_hit"] else "miss",
        "X-Galant-Conversion-Ms": str(report["elapsed_ms"]),
        "Content-Disposition": 'inline; filename="GALANT_Borrador.pdf"'})


@router.get("/{ident}/validations")
def validations(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    workbook(db, user, ident)
    return [{"code": v.code, "result": v.result} for v in db.scalars(select(JavieraWorkbookValidation).where(
        JavieraWorkbookValidation.org_id == user.org_id, JavieraWorkbookValidation.workbook_id == ident))]


@router.post("/{ident}/publish")
def publish(ident: str, payload: PublishInput, user: User = Depends(administrator),
            db: Session = Depends(get_db)):
    """Compatibility endpoint: no extra signoff or manual approval checkbox."""
    obj = workbook(db, user, ident)
    head = db.scalar(select(JavieraWorkbookHead).where(
        JavieraWorkbookHead.org_id == user.org_id).with_for_update())
    if not head or obj.id != head.current_id or obj.revision != payload.expected_revision:
        raise HTTPException(409, "La revisión actual cambió")
    for code in payload.codes:
        if code not in DOC_SHEETS:
            raise HTTPException(422, "Documento desconocido")
        check_print_areas(obj.inventory, [code])
    new_publications = {**head.publications, **{code: obj.id for code in payload.codes}}
    changed = db.execute(update(JavieraWorkbookHead).where(
        JavieraWorkbookHead.org_id == user.org_id,
        JavieraWorkbookHead.revision == payload.expected_revision,
        JavieraWorkbookHead.current_id == ident).values(
            publications=new_publications, published_id=obj.id))
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "La revisión cambió durante la actualización")
    audit(db, user, "javiera.existing_source_registered", obj.id)
    db.commit()
    return {"revision": obj.revision, "codes": payload.codes, "ready": True}


def reset_plan(db, user):
    rows = {}
    for kind, model in (("dossier", JavieraDossier), ("issue", JavieraIssue), ("history", JavieraHistory)):
        rows[kind] = sorted(db.scalars(select(model.id).where(model.org_id == user.org_id, unarchived(model, user.org_id, kind))).all())
    head = head_for(db, user.org_id)
    versions = [(r.id, r.revision, r.updated_at.isoformat()) for r in db.scalars(select(JavieraDossier).where(
        JavieraDossier.org_id == user.org_id, unarchived(JavieraDossier, user.org_id, "dossier")))]
    plan = {"records": rows, "record_versions": sorted(versions), "current_id": head.current_id if head else None,
            "published_id": head.published_id if head else None, "publications": head.publications if head else {},
            "legacy_disabled": head.legacy_disabled if head else False,
            "mode": "archivo_reversible", "scope": "solo_javiera"}
    return {**plan, "sha256": digest(json.dumps(plan, sort_keys=True).encode()),
            "counts": {k: len(v) for k, v in rows.items()}}


@router.get("/reset/plan")
def plan_reset(user: User = Depends(administrator), db: Session = Depends(get_db)):
    return reset_plan(db, user)


@router.post("/reset/execute")
def execute_reset(payload: ResetInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    # Organization row lock serializes reset with itself. PostgreSQL dossier issue
    # locks and immutable files ensure the archive is never a destructive operation.
    head = db.scalar(select(JavieraWorkbookHead).where(JavieraWorkbookHead.org_id == user.org_id).with_for_update())
    plan = reset_plan(db, user)
    if plan["sha256"] != payload.plan_sha256: raise HTTPException(409, "Los datos cambiaron; revisa un nuevo plan de limpieza")
    if not head: raise HTTPException(409, "Importa primero el nuevo Excel maestro")
    ident = str(uuid4()); root = root_for(user.org_id).resolve(); folder = root / "reset-backups"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700); path = folder / (ident + ".zip")
    manifest = {"plan": plan, "reason": payload.reason, "files": {}, "rows": {}}
    for model in (JavieraDossier, JavieraIssue, JavieraHistory, JavieraTemplate, JavieraRevision, JavieraMatrix,
                  JavieraExcelLayout, JavieraSignoff, JavieraReviewerAuthorization, JavieraWorkbook,
                  JavieraWorkbookHead, JavieraWorkbookValidation, JavieraArchive):
        manifest["rows"][model.__tablename__] = [
            {col.name: getattr(obj, col.name).isoformat() if isinstance(getattr(obj, col.name), datetime)
             else getattr(obj, col.name) for col in model.__table__.columns}
            for obj in db.scalars(select(model).where(model.org_id == user.org_id))]
    try:
        with ZipFile(path, "x", ZIP_DEFLATED) as z:
            for f in sorted(root.rglob("*")):
                if not f.is_file() or f.is_symlink() or f.is_relative_to(folder): continue
                if not f.resolve().is_relative_to(root): raise HTTPException(409, "Archivo fuera del alcance privado")
                raw = f.read_bytes(); name = f.relative_to(root).as_posix()
                manifest["files"][name] = digest(raw); z.writestr("files/" + name, raw)
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, default=str))
        path.chmod(0o600)
        with ZipFile(path) as z:
            if z.testzip(): raise HTTPException(500, "No se pudo verificar el respaldo")
            for name, sha in manifest["files"].items():
                if digest(z.read("files/" + name)) != sha: raise HTTPException(500, "Respaldo inconsistente")
        sha = digest(path.read_bytes())
        db.add(JavieraReset(id=ident, org_id=user.org_id, path=str(path), sha256=sha, manifest=plan, author_id=user.id)); db.flush()
        for kind, ids in plan["records"].items():
            for resource in ids: db.add(JavieraArchive(org_id=user.org_id, reset_id=ident, kind=kind, resource_id=resource))
        # Keep issued records and originals under retention; remove them from the new workspace.
        head.publications = {}; head.published_id = None; head.legacy_disabled = True
        audit(db, user, "javiera.reset_archived", ident); db.commit()
    except Exception:
        db.rollback(); path.unlink(missing_ok=True); raise
    shutil.rmtree(root / "pdf-cache", ignore_errors=True)
    return {"id": ident, "backup_sha256": sha, "archived": plan["counts"], "reversible": True}


@router.get("/reset/history")
def reset_history(user: User = Depends(administrator), db: Session = Depends(get_db)):
    return [{"id": r.id, "sha256": r.sha256, "counts": r.manifest["counts"],
             "created_at": r.created_at.isoformat(), "restored": bool(r.restored_at)}
            for r in db.scalars(select(JavieraReset).where(JavieraReset.org_id == user.org_id).order_by(JavieraReset.created_at.desc()))]


@router.post("/reset/{ident}/restore")
def restore_reset(ident: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    obj = db.get(JavieraReset, ident)
    if not obj or obj.org_id != user.org_id: raise HTTPException(404, "Respaldo no encontrado")
    path = Path(obj.path).resolve()
    if not path.is_relative_to((root_for(user.org_id) / "reset-backups").resolve()) or not path.is_file():
        raise HTTPException(404, "Respaldo privado no disponible")
    if digest(path.read_bytes()) != obj.sha256: raise HTTPException(409, "El respaldo no supera la verificación SHA256")
    if obj.restored_at: raise HTTPException(409, "Este reinicio ya fue restaurado")
    newer = db.scalar(select(JavieraReset).where(JavieraReset.org_id == user.org_id,
        JavieraReset.created_at > obj.created_at, JavieraReset.restored_at.is_(None)))
    if newer: raise HTTPException(409, "Restaura primero el reinicio más reciente")
    db.execute(delete(JavieraArchive).where(JavieraArchive.org_id == user.org_id, JavieraArchive.reset_id == obj.id))
    head = head_for(db, user.org_id)
    if head:
        head.publications = obj.manifest["publications"]; head.published_id = obj.manifest["published_id"]
        head.legacy_disabled = obj.manifest.get("legacy_disabled", False)
    obj.restored_at = utcnow(); audit(db, user, "javiera.reset_restored", obj.id); db.commit()
    return {"id": obj.id, "restored": True}
