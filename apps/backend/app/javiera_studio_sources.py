"""Read-only projection of the organization's matrix sheets into studio references."""
from io import BytesIO
import re
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile, BadZipFile

from .javiera_excel import sheet_files, shared_strings, LayoutError
from .javiera_workbook import MATRIX_SHEETS, _matrix_rows, resolve_sheet, _IRL_SUMMARY_ALIASES, _irl_role_key

COLUMNS = {"IRL": "CDEF", "PTS": "DEFGHIJKLMNOPQRST", "PERFILES": "C",
           "PUESTOS": "BCDE", "SUSTANCIAS": "BCDEFGHIJKLM"}


class _MatrixReader:
    """Ignore style-only rows in memory. The original has a million empty G cells."""
    def __init__(self, archive, risk_sheet):
        self.archive = archive
        self.risk_sheet = risk_sheet
        self.compact = None

    def read(self, name):
        if name != self.risk_sheet:
            return self.archive.read(name)
        if self.compact is None:
            xml = self.archive.read(name)
            # Only self-closing cells without children. Never trim a row with data.
            self.compact = re.sub(rb'<row [^<>]*><c r="G[0-9]+" s="[0-9]+"/></row>', b'', xml)
        return self.compact


def link_summaries(records):
    """Resolve only documented workstation aliases. Never reassign hazards or chemicals."""
    roles = {_irl_role_key(r["cargo"]) for r in records if r["kind"] == "IRL"}
    exact = {_irl_role_key(r["cargo"]) for r in records if r["kind"] == "PUESTOS"}
    aliases = {alias: role for role, alias in _IRL_SUMMARY_ALIASES.items()
               if role in roles and role not in exact and alias not in roles}
    for record in records:
        if record["kind"] != "PUESTOS":
            continue
        key = _irl_role_key(record["cargo"])
        if key in aliases:
            record["source_role"] = record["cargo"]
            record["cargo"] = aliases[key]
    return records


def workbook_matrices(raw: bytes) -> list[dict]:
    records = []
    try:
        with ZipFile(BytesIO(raw)) as z:
            sheets, strings = sheet_files(z), shared_strings(z)
            reader = _MatrixReader(z, sheets[resolve_sheet(sheets, "MATRIZ IRL")])
            for kind, (name, role_col) in MATRIX_SHEETS.items():
                try:
                    sheet = resolve_sheet(sheets, name)
                except (LayoutError, KeyError):
                    continue
                for row, cells in _matrix_rows(reader, sheets, strings, sheet):
                    role = cells.get(role_col, "").strip()
                    sections = [cells.get(col, "") for col in COLUMNS[kind]]
                    if role or any(sections):
                        records.append(dict(kind=kind, cargo=role, sheet=sheet, row=row,
                                            sections=sections))
    except (BadZipFile, ParseError, KeyError, IndexError, LayoutError) as exc:
        raise ValueError("No se pudieron leer las matrices del libro privado.") from exc
    return link_summaries(records)


def reference_source(db, org_id, code, fallback):
    from .javiera_workbook_api import active_workbook, raw_for
    obj = active_workbook(db, org_id, published=True, code=code)
    if obj is None:
        obj = active_workbook(db, org_id)
    if obj is None:
        return fallback
    if obj.org_id != org_id:
        raise ValueError("Fuente documental no disponible.")
    return {"source_sha256": obj.sha256, "revision": obj.revision,
            "matrices": workbook_matrices(raw_for(obj)), "columns": fallback["columns"]}


def published_reference(db, org_id, code, fallback):
    """Prefer the organization's explicitly published revision; never mix sources.

    If a master is uploaded but not published, read its verified bytes as
    a draft reference only. A bad hash or unreadable master is an error,
    never a silent fallback. Only use the bundled extract if no master exists.
    """
    from .javiera_workbook_models import JavieraWorkbookHead, JavieraWorkbook
    from .javiera_workbook_api import raw_for
    head = db.get(JavieraWorkbookHead, org_id)
    published = (head.publications or {}).get(code) if head else None
    ident = published or (head.current_id if head else None)
    if not ident:
        return fallback
    obj = db.get(JavieraWorkbook, ident)
    if obj is None or obj.org_id != org_id:
        raise ValueError("Fuente documental privada no disponible.")
    return {"source_sha256": obj.sha256, "revision": obj.revision,
            "status": "PUBLISHED_WORKBOOK_REFERENCE" if published else "IMPORTED_WORKBOOK_PENDING_REVIEW",
            "matrices": workbook_matrices(raw_for(obj)), "columns": fallback["columns"]}
