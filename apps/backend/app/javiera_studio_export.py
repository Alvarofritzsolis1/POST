"""Administrator-only export of JAVIERA for offline review, scoped to one organization."""
import json
from pathlib import Path
from tempfile import SpooledTemporaryFile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from .db import get_db
from .javiera_models import (JavieraDossier, JavieraExcelLayout, JavieraHistory, JavieraIssue,
                             JavieraMatrix, JavieraRevision, JavieraTemplate)
from .javiera_studio import catalog, studio_role
from .javiera_studio_api import serialize
from .javiera_studio_archive import example, write_archive
from .javiera_studio_models import JavieraStudioDraft, JavieraStudioFormatRevision
from .javiera_studio_sources import workbook_matrices
from .javiera_v166_models import (JavieraLocalCompany, JavieraLocalDossier, JavieraLocalPerson,
                                  JavieraLocalIssue, JavieraLocalBatch, JavieraQualityCheck)
from .javiera_workbook_api import active_workbook, head_for, raw_for
from .javiera_workbook_models import JavieraWorkbook, JavieraWorkbookValidation
from .models import AuditEvent, User
from .security import administrator

router = APIRouter(prefix="/api/v1/javiera/studio", tags=["Javiera centro nativo"])


def _fields(row, keys):
    return {key: getattr(row, key) for key in keys.split()}


def _sources(db, org, role, warnings):
    source = json.loads((Path(__file__).parent / "data" / "javiera_25_cargos_related_matrices.json")
                        .read_text(encoding="utf-8"))
    records = [dict(r, origin="Referencia sin aprobar", sha256=source["source_sha256"])
               for r in source["matrices"]]
    books = {}
    head = head_for(db, org)
    for code in (None, "irl", "pts"):
        if code and not (head and (head.publications or {}).get(code)):
            continue
        book = active_workbook(db, org, published=bool(code), code=code)
        if book and book.org_id == org:
            books.setdefault(book.id, (book, []))[1].append("Publicado " + code.upper() if code else "Actual")
    if not books:
        warnings.append("Sin libro activo. Las referencias de catálogo no incluyen la matriz IRL de riesgos.")
    for book, origins in books.values():
        try:
            matrices = workbook_matrices(raw_for(book))
        except (HTTPException, ValueError, OSError):
            warnings.append(f"No se pudieron verificar las matrices del libro, revisión {book.revision}.")
            continue
        records.extend(dict(r, origin=", ".join(origins), revision=book.revision, sha256=book.sha256)
                       for r in matrices)
    grouped = {}
    for item in records:
        cargo = studio_role(item["cargo"])
        if not role or cargo == role:
            grouped.setdefault(cargo, []).append(item)
    return grouped, source["columns"]


def _package(target, db, org, role, full):
    warnings = []
    grouped, columns = _sources(db, org, role, warnings)

    def rows(model):
        query = select(model).where(model.org_id == org).order_by(model.id).execution_options(yield_per=100)
        return db.scalars(query)

    def project(model, fields, private="", include=lambda row: True):
        keys = fields + (" " + private if full else "")
        return (_fields(row, keys) for row in rows(model) if include(row))

    local, legacy, companies, people = {}, {}, set(), set()

    def dossiers(model, mapping):
        for record in rows(model):
            old = model is JavieraDossier
            data = (record.data if old else record.shared) or {}
            cargo = studio_role(str(data.get("role") or ""))
            if role and role != cargo:
                continue
            mapping[record.id] = len(mapping) + 1
            item = dict(expediente=mapping[record.id], cargo=cargo, revision=record.revision,
                        relacion=record.relationship)
            if not old:
                item["documentos"] = record.selected_codes
                companies.add(record.company_id)
                people.add(record.person_id)
            if full:
                item.update(_fields(record, "id site_id"))
                item.update(_fields(record, "data" if old else "company_id person_id parent_name shared document_data"))
            yield item

    def drafts():
        for draft in rows(JavieraStudioDraft):
            cargo = studio_role(str((draft.content.get("values") or {}).get("role") or ""))
            if role and ((cargo and cargo != role) or (not cargo and draft.dossier_id not in local)):
                continue
            item = _fields(draft, "code revision")
            item.update(expediente=local.get(draft.dossier_id), cargo=cargo)
            try:
                item["estado"] = serialize(draft)["status"]
            except (ValueError, KeyError, TypeError):
                item["estado"] = {"errors": ["Estructura de borrador inválida"]}
            if full:
                item.update(_fields(draft, "id dossier_id content provenance updated_at"))
            else:
                item["apartados"] = [{"tipo": b.get("kind"), "caracteres": len(b.get("text") or ""),
                                       "filas": len(b.get("rows") or [])}
                                      for b in draft.content.get("blocks", []) if isinstance(b, dict)]
            yield item

    def related(model, mapping, public, private=""):
        for row in rows(model):
            if row.dossier_id not in mapping:
                continue
            item = _fields(row, public)
            item["expediente"] = mapping[row.dossier_id]
            if full:
                item.update(_fields(row, "id dossier_id " + private))
            if model is JavieraQualityCheck and not full:
                item["documentos"] = [{k: d[k] for k in ("code", "status", "ok", "pages", "can_issue") if k in d}
                                      for d in (row.documents or []) if isinstance(d, dict)]
            yield item

    def matrices():
        for row in rows(JavieraMatrix):
            cargo = studio_role(row.cargo)
            if not role or role == cargo:
                if row.kind in {"IRL", "PTS", "PERFILES", "PUESTOS", "SUSTANCIAS"}:
                    grouped.setdefault(cargo, []).append({
                        "kind": row.kind, "cargo": cargo,
                        "origin": f"Matriz de la organización · revisión {row.revision} · {row.status}",
                        "sections": row.sections, "structured": False})
                yield _fields(row, "kind cargo revision status sections")

    def examples():
        for cargo, records in sorted(grouped.items()):
            yield cargo, [example(cargo, code, records, columns) for code in ("irl", "pts")]
        if role and not grouped:
            warnings.append("No se encontraron matrices para el cargo solicitado.")

    tables = {
        "catalogo": catalog(),
        "plantillas": project(JavieraTemplate, "id code area title body fields rule layout published_version"),
        "revisiones": project(JavieraRevision, "template_id revision state created_at", "contents reason"),
        "formatos": project(JavieraStudioFormatRevision, "code role_scope activity_scope revision layout",
                            include=lambda r: not role or not r.role_scope or studio_role(r.role_scope) == role),
        "matrices": matrices(),
        "fuentes": (r for records in grouped.values() for r in records),
        "libros": project(JavieraWorkbook, "id revision sha256 original_sha256 created_at", "inventory"),
        "validaciones": project(JavieraWorkbookValidation, "workbook_id code created_at", "result"),
        "diagramacion": project(JavieraExcelLayout, "code revision source_sheet workbook_sha256 state",
                                "inventory overrides"),
        # Materialize pseudonymous joins in order, without retaining all document bodies.
        "expedientes": dossiers(JavieraLocalDossier, local),
        "expedientes_anteriores": dossiers(JavieraDossier, legacy),
        "borradores": drafts(),
        "calidad": related(JavieraQualityCheck, local, "dossier_revision created_at", "documents"),
        "lotes": related(JavieraLocalBatch, local, "codes created_at", "results"),
        "emisiones": related(JavieraLocalIssue, local, "code dossier_revision template_revision issued_at", "sha256"),
        "emisiones_anteriores": related(JavieraIssue, legacy, "code dossier_revision template_revision state issued_at", "sha256"),
        "historial": related(JavieraHistory, legacy, "code evidence_state created_at", "comment sha256"),
    }
    if full:
        tables["empresas"] = project(JavieraLocalCompany, "id site_id name rut details",
                                     include=lambda r: not role or r.id in companies)
        tables["personas"] = project(JavieraLocalPerson, "id company_id name rut details",
                                     include=lambda r: not role or r.id in people)
    write_archive(target, full, role, tables, examples(), warnings)


@router.get("/export")
def export_project(role: str = Query("", max_length=160), full: bool = False, confirm: bool = False,
                   user: User = Depends(administrator), db: Session = Depends(get_db)):
    if full and not confirm:
        raise HTTPException(422, "Confirma que la copia con datos personales es para uso interno.")
    buffer = SpooledTemporaryFile(max_size=4 * 1024 * 1024, mode="w+b")
    mode = "interno" if full else "revision"
    try:
        _package(buffer, db, user.org_id, studio_role(role), full)
        size = buffer.tell()
        buffer.seek(0)
        db.add(AuditEvent(org_id=user.org_id, user_id=user.id, action="javiera.export." + mode,
                          resource_id=user.org_id))
        db.commit()
    except Exception:
        buffer.close()
        raise
    return StreamingResponse(iter(lambda: buffer.read(65536), b""), media_type="application/zip",
                             background=BackgroundTask(buffer.close), headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Length": str(size), "Content-Disposition": f'attachment; filename="javiera-{mode}.zip"'})
