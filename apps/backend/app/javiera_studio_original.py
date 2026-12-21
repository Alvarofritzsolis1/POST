"""Read-only preview of a published workbook with linked fields from a saved draft."""
from __future__ import annotations

from copy import deepcopy
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .javiera_excel import DOC_SHEETS, SOURCE_FIELDS, LayoutError
from .javiera_logic import normalize_cargo, validate_requirements
from .javiera_studio import Content, required_fields
from .javiera_studio_api import owned, source_conflict
from .javiera_studio_models import JavieraStudioDraft
from .javiera_v166_api import _locked_dossier, _status
from .javiera_workbook import cached_pdf, digest
from .javiera_workbook_api import original_for, raw_for, root_for
from .javiera_workbook_models import JavieraWorkbook, JavieraWorkbookHead
from .models import User
from .security import administrator

router = APIRouter(prefix="/api/v1/javiera/studio", tags=["Javiera centro nativo"])


class OriginalPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(strict=True, ge=1)


# fill_workbook also writes these fields outside the shared sheet.
_SPECIAL = {
    "extension_addendum": {"contract.new_end"},
    "sworn_declaration": {"extra.principal_company", "extra.representative_nationality"},
    "induction": {"extra.principal_company"},
    "ppe_delivery": {"event.epp_items"},
}


def _project(code: str, base: dict, values: dict[str, str]) -> dict:
    """Never feed blocks, arbitrary field names or document flags to Calc."""
    data = deepcopy(base)
    linked = set(SOURCE_FIELDS.values()) | _SPECIAL.get(code, set())
    fields = [key for key in required_fields(code) if key in linked]
    for key in fields:
        value = values.get(key, "").strip()
        if key == "role":
            if normalize_cargo(value) != normalize_cargo(base.get("role")):
                raise HTTPException(409, "El cargo difiere del expediente. Actualízalo y crea otro borrador.")
            data[key] = value
        else:
            group, name = key.split(".", 1)
            if not isinstance(data.get(group), dict):
                data[group] = {}
            data[group][name] = value
    missing, errors = validate_requirements(data, fields)
    if missing or errors:
        raise HTTPException(422, "Revisa los datos obligatorios del borrador antes de ver el formato publicado.")
    return data


def _publication(db, user, code):
    # active_workbook may return an unpublished legacy source. Require the
    # specific document publication, pinned while _status consults the head.
    head = db.scalar(select(JavieraWorkbookHead).where(
        JavieraWorkbookHead.org_id == user.org_id
    ).with_for_update(read=True))
    ident = (head.publications or {}).get(code) if head else None
    if not ident:
        raise HTTPException(409, "No hay un formato publicado para este documento.")
    return owned(db, JavieraWorkbook, ident, user)


@router.post("/drafts/{ident}/original-pdf")
def original_pdf(ident: str, payload: OriginalPreview, user: User = Depends(administrator),
                 db: Session = Depends(get_db)):
    draft = db.scalar(select(JavieraStudioDraft).where(
        JavieraStudioDraft.id == ident, JavieraStudioDraft.org_id == user.org_id
    ).with_for_update(read=True))
    if draft is None:
        raise HTTPException(404, "Borrador no encontrado.")
    if draft.revision != payload.expected_revision:
        raise HTTPException(409, "El borrador cambió. Recarga antes de continuar.")
    dossier = _locked_dossier(db, user, draft.dossier_id)
    provenance = draft.provenance or {}
    if dossier.revision != provenance.get("dossier_revision"):
        raise HTTPException(409, "El expediente cambió. Prepara otro borrador con los datos actuales.")
    code = draft.code
    if code not in DOC_SHEETS or code not in dossier.selected_codes:
        raise HTTPException(409, "Selecciona el documento en el expediente antes de preparar el borrador.")
    master = _publication(db, user, code)
    reference = provenance.get("reference") or {}
    if reference.get("revision") is not None and (
        reference["revision"] != master.revision or reference.get("sha256") != master.sha256
    ):
        raise HTTPException(409, "Las matrices del borrador y del formato publicado difieren. Prepara otro borrador.")
    try:
        content = Content.model_validate(draft.content)
        conflict = source_conflict(provenance, content)
        if conflict:
            raise HTTPException(409, conflict)
        item, base, _ = _status(db, user, dossier, code)
        if not item["can_issue"]:
            raise HTTPException(409, "Revisa los pendientes del expediente y de su formato publicado.")
        data = _project(code, base, content.values)
        # raw_for and original_for verify ownership paths and SHA-256 before conversion.
        raw = raw_for(master)
        original = original_for(db, master)
        pdf, report = cached_pdf(
            raw, code, data, user.org_id, root_for(user.org_id) / "pdf-cache", preview=True,
            reference=original, dossier_id=dossier.id, template_revision=master.revision,
        )
        if not report.get("preview_source_sha256") or report.get("sha256") != digest(pdf):
            raise HTTPException(409, "No se pudo verificar la integridad de la vista previa.")
    except (LayoutError, ValueError, OSError, RuntimeError, BadZipFile, KeyError, OverflowError):
        raise HTTPException(422, "No se pudo generar la vista previa. Revisa los datos y la plantilla publicada.") from None
    return Response(content=pdf, media_type="application/pdf", headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'inline; filename="JAVIERA-formato-publicado-borrador.pdf"',
        "X-Javiera-Preview": "published-fields-only",
        "X-Javiera-Draft-Revision": str(draft.revision),
        "X-Javiera-Workbook-Revision": str(master.revision),
        "X-Javiera-Workbook-SHA256": master.sha256,
    })
