"""Native generation consumes approved GALANT matrices, never a workbook file.

The bundled native catalog remains a fallback for cargos without a reviewed
organization-specific revision. New drafts carry the exact matrix revision.
"""
from hashlib import sha256
import json
import re

from sqlalchemy import select

from .javiera_models import JavieraMatrix
from .javiera_studio import studio_role, unresolved_substance_alias

_LABELS = ("Tarea", "Peligro", "Riesgo", "Medidas")
_RISK = re.compile(r"(?m)^(Tarea|Peligro|Riesgo|Medidas):[ \t]*")


def native_risk_fields(section: str) -> list[str]:
    parts = _RISK.split(section)
    keys = parts[1::2]
    if parts[0].strip() or len(keys) != 4 or set(keys) != set(_LABELS):
        raise ValueError("La revisión IRL no conserva los cuatro campos.")
    values = dict(zip(keys, parts[2::2]))
    return [values[key].strip() for key in _LABELS]


def overlay_native_catalog(db, org_id, code, role, base):
    """Replace only kinds with an organization-scoped approved revision.

    Never silently use drafts, change old PDFs, or link unverified HDS aliases.
    If no approved revisions exist, keep the exact legacy native catalog.
    """
    kinds = ("PTS",) if code == "pts" else ("IRL", "PERFILES", "PUESTOS", "SUSTANCIAS")
    canonical = studio_role(role)
    rows = db.scalars(select(JavieraMatrix).where(
        JavieraMatrix.org_id == org_id, JavieraMatrix.status == "approved",
        JavieraMatrix.kind.in_(kinds)).order_by(JavieraMatrix.created_at.desc(),
        JavieraMatrix.revision.desc(), JavieraMatrix.id.desc())).all()
    versions = {}
    for row in rows:
        if studio_role(row.cargo) != canonical:
            continue
        if unresolved_substance_alias(role, {"kind": row.kind, "cargo": row.cargo}):
            continue
        versions.setdefault(row.kind, row)
    if not versions:
        return base
    records = [r for r in base["matrices"] if not (
        r["kind"] in versions and studio_role(r["cargo"]) == canonical)]
    revisions = []
    for kind, row in sorted(versions.items()):
        sections = row.sections or []
        if not sections:
            raise ValueError("Matriz vigente sin contenido.")
        if kind == "IRL":
            chunks = [native_risk_fields(s) for s in sections]
        else:
            if len(sections) != len(base["columns"][kind]):
                raise ValueError("Matriz vigente con apartados incorrectos.")
            chunks = [sections]
        if any(not v.strip() for chunk in chunks for v in chunk):
            raise ValueError("Matriz vigente con campos incompletos.")
        for i, chunk in enumerate(chunks, 1):
            records.append({"kind": kind, "cargo": row.cargo, "sheet": "GALANT · " + kind,
                            "row": i, "sections": chunk, "matrix_id": row.id,
                            "matrix_revision": row.revision})
        revisions.append({"kind": kind, "id": row.id, "revision": row.revision,
                          "cargo": row.cargo})
    fingerprint = sha256(json.dumps([base.get("source_sha256"), revisions,
        [r for r in records if r.get("matrix_id")]], ensure_ascii=False,
        sort_keys=True, default=str).encode()).hexdigest()
    return {**base, "matrices": records, "source_sha256": fingerprint,
            "native_matrix_revisions": revisions}
