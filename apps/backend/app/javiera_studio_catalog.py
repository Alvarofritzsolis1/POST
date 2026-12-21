"""Read checked-in preventive references without inventing or approving controls."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SOURCE_BOOK = "JAVIERA_ETAPA_1_PTS_CORREGIDOS.xlsx"
SOURCE_SHA = "2a6657a0f6c7d78731565ecbb59485542343629903aaf161aacfbea405da5edd"
RISK_SHEET = "MATRIZ IRL"
RISK_FIELDS = ("tarea", "peligro", "riesgo", "medidas")
RISK_COLUMNS = ["Actividad o tarea", "Peligro", "Riesgo", "Medida preventiva"]
RELATED_COUNTS = {"PTS": 26, "PERFILES": 26, "PUESTOS": 27, "SUSTANCIAS": 27}
RELATED_WIDTHS = {"PTS": 17, "PERFILES": 1, "PUESTOS": 4, "SUSTANCIAS": 12}
MAX_JSON_BYTES = 512_000
MAX_CELL = 5_000


def _read(name: str) -> tuple[dict, str]:
    with (DATA / name).open("rb") as file:
        raw = file.read(MAX_JSON_BYTES + 1)
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError("El catálogo de referencia excede el tamaño permitido.")
    try:
        source = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("El catálogo de referencia no se pudo interpretar.") from exc
    if (not isinstance(source, dict) or source.get("source_book") != SOURCE_BOOK or
            source.get("source_sha256") != SOURCE_SHA):
        raise ValueError("La procedencia del catálogo no coincide con su libro de origen.")
    return source, sha256(raw).hexdigest()


def catalog_reference() -> dict:
    """Combine the two extracts of the same known workbook, not private revisions.

    The declared hash identifies the verified reference workbook bytes. Its
    content is reference-only: this helper never accesses the database, never
    changes the original catalog, and never fills missing cells or asserts
    any professional approval. Each source cell remains traceable by sheet/row.
    """
    related, related_hash = _read("javiera_25_cargos_related_matrices.json")
    irl, irl_hash = _read("irl_25_cargos_excel_reference.json")
    rows = irl.get("rows")
    roles = irl.get("role_order")
    if (irl.get("source_sheet") != RISK_SHEET or
            not isinstance(rows, list) or len(rows) != 338 or
            not isinstance(roles, list) or len(roles) != 25 or
            any(not isinstance(role, str) or not role.strip() or len(role) > 160 for role in roles)
            or len(set(roles)) != 25):
        raise ValueError("Referencia IRL incompleta; se esperan 25 cargos y 338 filas.")
    risk_records, seen, present, incomplete = [], set(), set(), set()
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError("Registro IRL inválido.")
        row, cargo = item.get("excel_row"), item.get("cargo")
        if (type(row) is not int or not 2 <= row <= 1_048_576 or row in seen
                or not isinstance(cargo, str) or cargo not in roles):
            raise ValueError("Fila o cargo IRL inválido o ambiguo.")
        values = [item.get(key) for key in RISK_FIELDS]
        if any(not isinstance(value, str) or len(value) > MAX_CELL for value in values):
            raise ValueError("Contenido de riesgo IRL inválido o demasiado extenso.")
        seen.add(row)
        present.add(cargo)
        if any(not value.strip() for value in values):
            incomplete.add(row)
        risk_records.append({"kind": "IRL", "cargo": cargo, "sheet": RISK_SHEET, "row": row,
                             "source_sheet": RISK_SHEET, "source_row": row,
                             "sections": values})
    reported = irl.get("incomplete_excel_rows")
    if (present != set(roles) or not isinstance(reported, list) or
            any(type(row) is not int for row in reported) or set(reported) != incomplete):
        raise ValueError("La referencia IRL no coincide con el inventario de origen.")

    matrix_records = related.get("matrices")
    columns = related.get("columns")
    if (not isinstance(matrix_records, list) or len(matrix_records) != 106
            or not isinstance(columns, dict)):
        raise ValueError("Catálogo de matrices relacionadas incompleto.")
    counts, related_ids = Counter(), set()
    for kind, width in RELATED_WIDTHS.items():
        labels = columns.get(kind)
        if (not isinstance(labels, list) or len(labels) != width
                or any(not isinstance(label, str) for label in labels)):
            raise ValueError("Columnas de matriz relacionadas inválidas.")
    for item in matrix_records:
        if not isinstance(item, dict):
            raise ValueError("Registro de matriz relacionada inválido.")
        kind, cargo, sheet, row, values = (item.get(key) for key in
            ("kind", "cargo", "source_sheet", "source_row", "sections"))
        if (not isinstance(kind, str) or kind not in RELATED_COUNTS or
                not isinstance(cargo, str) or not cargo.strip() or len(cargo) > 160 or
                not isinstance(sheet, str) or not sheet.strip() or len(sheet) > 120 or
                type(row) is not int or not 1 <= row <= 1_048_576 or
                (kind, sheet, row) in related_ids or not isinstance(values, list) or
                len(values) != RELATED_WIDTHS[kind] or
                any(not isinstance(value, str) or len(value) > MAX_CELL for value in values)):
            raise ValueError("Fila de matriz relacionada inválida o ambigua.")
        related_ids.add((kind, sheet, row))
        counts[kind] += 1
    if counts != RELATED_COUNTS:
        raise ValueError("No se conservaron todas las matrices relacionadas.")

    # Sorted risk records retain each source-row identity, including repeated text.
    return {"source_book": SOURCE_BOOK, "source_sha256": SOURCE_SHA,
            "catalog_sha256": {"irl": irl_hash, "related": related_hash},
            "status": "REFERENCE_PENDING_REVIEW",
            "columns": {**columns, "IRL": list(RISK_COLUMNS)},
            "matrices": [*matrix_records, *sorted(risk_records, key=lambda r: r["row"])]}


def reference_row_provenance(code: str, role: str, source: dict) -> list[dict]:
    """Attach the actual selected source records, including IRL repeated rows."""
    # Import the existing selector lazily: it is also used to render the blocks.
    from .javiera_studio import _references, unresolved_substance_alias

    records, _ = _references(code, role, source)

    def metadata(record, status):
        return {"kind": record["kind"], "source_role": record.get("source_role") or record["cargo"],
                "sheet": record.get("sheet", record.get("source_sheet")),
                "row": record.get("row", record.get("source_row")),
                "sha256": source.get("source_sha256"),
                "revision": source.get("revision"), "status": status}

    evidence = [metadata(record, "REFERENCE_PENDING_REVIEW") for record in records]
    if code == "irl":
        evidence.extend(metadata(record, "EXCLUDED_PENDING_HDS_REVIEW")
                        for record in source.get("matrices", [])
                        if unresolved_substance_alias(role, record))
    return evidence
