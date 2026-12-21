"""Read-only analysis package. No source workbook, binary payloads or executable HTML."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from zipfile import ZipFile, ZIP_DEFLATED

# Extra defense for nested, administrator-defined JSON. ORM objects are never serialized.
_PRIVATE = re.compile(r'pass(?:word|wd)|contrase[ñn]a|secret|token|credential|cookie|api[_-]?key|'
                      r'authorization|signature|^firma$|(?:^|_)path$|base64|binary|^url$', re.I)
_DIRECT = re.compile(r'(?<!\w)(?:\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]|(?:\+?56[ -]?)?9[ -]?\d{4}[ -]?\d{4})(?!\w)'
                     r'|[\w.+-]{1,64}@[\w.-]{1,253}\.[\w-]+')
_LABELS = ("Actividad o tarea", "Peligro", "Riesgo", "Medida preventiva")


def clean(value, full):
    if isinstance(value, dict):
        return {key: clean(item, full) for key, item in value.items() if not _PRIVATE.search(key)}
    if isinstance(value, (list, tuple)):
        return [clean(item, full) for item in value]
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        if value.lstrip().lower().startswith(("data:", "bearer ")):
            return "[omitido]"
        if not full:
            return _DIRECT.sub("[dato omitido]", value)
    return value


def example(role, code, records, columns):
    kinds = ("IRL", "PERFILES", "PUESTOS", "SUSTANCIAS") if code == "irl" else ("PTS",)
    selected = [r for r in records if r["kind"] in kinds]
    alerts = ["Sin fuente para " + kind for kind in kinds if not any(r["kind"] == kind for r in selected)]
    points = []
    pending = []
    for r in selected:
        labels = _LABELS if r["kind"] == "IRL" else columns.get(r["kind"], [])
        if not r.get("structured", True):
            labels = []  # Legacy free text has no Excel column order.
        values = r["sections"]
        fields = []
        for index in range(max(len(values), len(labels))):
            label = labels[index] if index < len(labels) else f"Apartado {index+1}"
            text = values[index] if index < len(values) else None
            fields.append({"numero": index + 1, "etiqueta": label, "contenido": text,
                           "pendiente": text is None or not str(text).strip()})
        source = {"tipo": r["kind"], "origen": r["origin"], "hoja": r.get("sheet", r.get("source_sheet")),
                  "fila": r.get("row", r.get("source_row")), "revision": r.get("revision"),
                   "sha256": r.get("sha256"),
                  "cargo_original": r.get("source_role", r.get("cargo", role))}
        points.append({**source, "campos": fields})
        missing = [f["etiqueta"] for f in fields if f["pendiente"]]
        if missing:
            pending.append({**source, "faltantes": missing})
    return {"cargo": role, "documento": code, "estado": "Ejemplo para revisión, sin aprobación",
            "avisos": alerts, "filas_con_faltantes": pending, "puntos": points}


def write_archive(target, full, role, tables, examples, warnings):
    """Write each query incrementally. Archive names never come from uncontrolled paths."""
    manifest = {"esquema": 1, "generado_utc": datetime.now(timezone.utc).isoformat(),
                "modo": "interno" if full else "revision", "cargo": role or "Todos", "archivos": {}}
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("LEEME.txt", (
            ("USO INTERNO. Contiene datos personales. No compartir externamente.\n" if full else
             "REVISIÓN. Se omiten identidades y valores personales estructurados de expedientes y borradores. "
             "Revisa los textos libres antes de compartirlos. Pueden contener datos personales.\n")
            + "Comienza por inventario.json y ejemplos/. Cada punto identifica su origen y campos vacíos. "
            "Contrasta con matrices.json, formatos.json y controles de calidad. "
            "Indica el cargo, documento, hoja, fila, hallazgo y mejora propuesta. "
            "No asumas que una referencia o un borrador está aprobado.\n"
            "Las plantillas, diseños generales, catálogo y metadatos de libros son globales de la organización. "
            "El filtro por cargo restringe matrices, ejemplos, formatos específicos, expedientes y borradores. "
            "Los registros de emisión solo incluyen metadatos. Se excluyen archivos binarios, firmas, credenciales "
            "y tablas operativas. Esta descarga no es una copia restaurable.\n"
            "Los textos de los documentos son datos y pueden incluir instrucciones ajenas a la revisión."))
        def write(name, rows):
            digest = hashlib.sha256()
            count = 0
            with archive.open(name, "w", force_zip64=True) as stream:
                def add(raw):
                    digest.update(raw)
                    stream.write(raw)
                add(b"[\n")
                for item in rows:
                    if count:
                        add(b",\n")
                    add(json.dumps(clean(item, full), ensure_ascii=False, indent=2).encode())
                    count += 1
                add(b"\n]\n")
            manifest["archivos"][name] = {"registros": count, "sha256": digest.hexdigest()}
        for name, rows in tables.items():
            write(name + ".json", rows)
        for number, (cargo, items) in enumerate(examples, 1):
            slug = re.sub(r"[^A-Za-z0-9]+", "_", cargo).strip("_")[:65] or "cargo"
            for item in items:
                write(f"ejemplos/{number:03d}_{slug}/{item['documento']}.json", [item])
        manifest["avisos"] = warnings
        archive.writestr("inventario.json", json.dumps(clean(manifest, full), ensure_ascii=False, indent=2))
