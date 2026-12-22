"""Emisión directa e inmutable de una selección de documentos del mismo expediente."""
from hashlib import sha256
from uuid import uuid4, uuid5, NAMESPACE_URL

import fitz
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .javiera_records import _file, _locked_dossier, audit
from .javiera_studio import Content, render_document, studio_role
from .javiera_studio_api import serialize
from .javiera_studio_models import JavieraStudioDraft
from .javiera_v166_models import JavieraLocalIssue, JavieraLocalBatch
from .models import User
from .security import administrator

router = APIRouter(prefix="/api/v1/javiera/studio")


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=36)
    revision: int = Field(ge=1)


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documents: list[Selection] = Field(min_length=1, max_length=10)


def validate(row, dossier):
    state = serialize(row)["status"]
    if not state["can_issue"]:
        raise HTTPException(422, f"{row.code.upper()} · Completa los datos y apartados señalados.")
    if row.provenance.get("dossier_revision") != dossier.revision:
        raise HTTPException(409, "El expediente cambió. Crea un documento con los datos vigentes.")
    content = Content.model_validate(row.content)
    if row.code in {"irl", "pts", "pts_receipt"}:
        role = studio_role((dossier.shared or {}).get("role"))
        if role and role != studio_role(content.values.get("role")):
            raise HTTPException(409, "El cargo no coincide con el expediente.")
        for kind in ("irl", "pts"):
            event = ((dossier.document_data or {}).get(kind) or {}).get("event") or {}
            if str(event.get(kind + "_manual_labor") or "").strip():
                raise HTTPException(409, "Falta vincular la labor manual a la matriz preventiva.")
    return content


@router.post("/dossiers/{ident}/issue")
def issue(ident: str, order: Order, user: User = Depends(administrator), db: Session = Depends(get_db)):
    dossier = _locked_dossier(db, user, ident)
    wanted = {item.id: item.revision for item in order.documents}
    if len(wanted) != len(order.documents):
        raise HTTPException(422, "Documento repetido.")
    rows = {row.id: row for row in db.scalars(select(JavieraStudioDraft).where(
        JavieraStudioDraft.org_id == user.org_id, JavieraStudioDraft.dossier_id == dossier.id,
        JavieraStudioDraft.id.in_(wanted)).order_by(JavieraStudioDraft.id).with_for_update())}
    if rows.keys() != wanted.keys():
        raise HTTPException(404, "Documento no encontrado en el expediente.")
    folder = settings().document_dir / user.org_id / "javiera-v166" / dossier.id
    created = []
    results = []

    def store(raw):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / (str(uuid4()) + ".pdf")
        with path.open("xb") as target:
            created.append(path)
            path.chmod(0o600)
            target.write(raw)
        return str(path)

    try:
        with fitz.open() as package:
            for key, revision in wanted.items():
                row = rows[key]
                if row.revision != revision:
                    raise HTTPException(409, "El documento cambió. Actualiza antes de emitir.")
                content = validate(row, dossier)
                # A previous compact IRL must remain downloadable, but must never
                # be returned instead of the complete form for the same draft.
                edition = "/DPR-IRL-03-v8-formal-1" if row.code == "irl" else ""
                uid = str(uuid5(NAMESPACE_URL, f"javiera/{user.org_id}/{key}/{revision}{edition}"))
                previous = db.get(JavieraLocalIssue, uid)
                if previous:
                    _, path = _file(db, user, uid)
                    raw = path.read_bytes()
                else:
                    raw = render_document(row.code, content, folio=uid)
                    db.add(JavieraLocalIssue(id=uid, org_id=user.org_id, dossier_id=dossier.id,
                        code=row.code, dossier_revision=dossier.revision, template_revision=revision,
                        snapshot={"source": "native", "draft": key, "content": row.content,
                                  "provenance": row.provenance},
                        sha256=sha256(raw).hexdigest(), storage_path=store(raw), issued_by=user.id))
                    audit(db, user, "javiera.studio.issued", uid)
                results.append({"ok": True, "id": uid, "code": row.code})
                if len(wanted) > 1:
                    with fitz.open(stream=raw, filetype="pdf") as pdf:
                        package.insert_pdf(pdf)
            target = "issues/" + results[0]["id"]
            if len(results) > 1:
                batch_id = str(uuid5(NAMESPACE_URL, "javiera/batch/" + "/".join(r["id"] for r in results)))
                if not db.get(JavieraLocalBatch, batch_id):
                    raw = package.tobytes(deflate=True)
                    results[0]["package_sha256"] = sha256(raw).hexdigest()
                    db.add(JavieraLocalBatch(id=batch_id, org_id=user.org_id, dossier_id=dossier.id,
                        codes=[r["code"] for r in results], results=results, storage_path=store(raw),
                        created_by=user.id))
                    audit(db, user, "javiera.studio.batch", batch_id)
                target = "batches/" + batch_id
        db.commit()
    except Exception as exc:
        db.rollback()
        for path in created:
            path.unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise HTTPException(503, "No se pudo guardar el PDF privado.") from exc
        if isinstance(exc, (RuntimeError, ValueError)):
            raise HTTPException(422, "No se pudo imprimir el contenido completo. Comprueba las tablas y los textos.") from exc
        raise
    return {"url": "/api/v1/javiera/v166/" + target + "/pdf", "documents": results}
