"""OOXML is the only content store. Calc calculates a disposable workbook.

Never save a master with openpyxl/Calc: graphic resources, relationships and
formulas stay byte-for-byte in the original package except explicitly edited XML.
"""
from __future__ import annotations
import hashlib
import io
import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
import weakref
from copy import copy, deepcopy
from functools import lru_cache
import base64
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError
from urllib.parse import urlsplit
from collections import Counter
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
import fitz
from .javiera_excel import (DOC_SHEETS, SOURCE_FIELDS, PTS_CELLS, LayoutError, Q, R,
    apply_changes, cell_text, ensure_cell, set_numeric, set_text, shared_strings,
    sheet_files, typed_input, validate_xlsx, validate_cell_text, get_data, MANDANTE_PATTERN, protect_induction_evaluation_header)
from .xlsx_package import preserve_namespaces
from .javiera_print_graphics import drop_duplicate_signature_labels
from datetime import date
from .javiera_logic import normalize_cargo
from .javiera_document_quality import QUALITY_REVISION, inspect_pdf, verify_irl_event_date, verify_irl_print_layout

MATRIX_SHEETS = {"IRL": ("MATRIZ IRL", "B"), "PTS": ("MATRIZ PTS", "A"),
    "PUESTOS": ("Matriz IRL Optimizada", "A"),
    "PERFILES": ("MATRIZ DESCRIPCION DE CARGO IRL", "B"),
    "SUSTANCIAS": ("Base_Datos_Sustancias", "A")}
CONVERSIONS = threading.BoundedSemaphore(2)
_locks: weakref.WeakValueDictionary = weakref.WeakValueDictionary()
_locks_guard = threading.Lock()
ERRORS = {"#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#SPILL!", "#NULL!"}
IRL_PDF_ENGINE_REVISION = "irl-letter-readable-rows-v3"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def resolve_sheet(files: dict, name: str) -> str:
    matches = [key for key in files if key.strip().casefold() == name.strip().casefold()]
    if len(matches) != 1:
        raise LayoutError("Hoja ausente o ambigua: " + name)
    return matches[0]


def pack(z: ZipFile, changes: dict[str, bytes], *, omit: frozenset[str] = frozenset()) -> bytes:
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as result:
        for item in z.infolist():
            if item.filename in omit:
                continue
            original = z.read(item.filename)
            changed = changes.get(item.filename)
            if changed is not None and item.filename.endswith((".xml", ".rels")):
                changed = preserve_namespaces(changed, original)
            result.writestr(copy(item), changed if changed is not None else original)
        for name, raw in changes.items():
            if name not in z.namelist(): result.writestr(name, raw)
    return out.getvalue()


def xml(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def inventory(raw: bytes) -> dict:
    validate_xlsx(raw)
    with ZipFile(io.BytesIO(raw)) as z:
        book = ET.fromstring(z.read("xl/workbook.xml"))
        files = sheet_files(z)
        sheets = []; pending = []; strings = shared_strings(z)
        for index, (name, path) in enumerate(files.items()):
            root = ET.fromstring(z.read(path))
            cells = root.findall(".//" + Q("c"))
            formulas = [c for c in cells if c.find(Q("f")) is not None]
            if any(re.search(r"\||\b(?:WEBSERVICE|HYPERLINK|DDE|RTD|CALL|EXEC|SHELL|REGISTER(?:\.ID)?|SQL\.REQUEST|IMAGE)\s*\(|\[[^]]+\][^!]*!",
                             re.sub(r'"(?:[^"]|"")*"','""',c.find(Q("f")).text or ""), re.I) for c in formulas):
                raise LayoutError("El libro contiene fórmulas con conexiones externas no autorizadas")
            dependencies = sorted({m for c in formulas for m in re.findall(
                r"'([^']+)'!", c.find(Q("f")).text or "")})
            defined = [n.text for n in book.findall(".//" + Q("definedName"))
                       if n.get("name") == "_xlnm.Print_Area" and n.get("localSheetId") == str(index)]
            setup = root.find(Q("pageSetup"))
            margins = root.find(Q("pageMargins"))
            sheets.append({"name": name, "cells": len(cells), "formulas": len(formulas),
                "editable_cells": sum(1 for c in cells if c.find(Q("f")) is None and
                                      (c.find(Q("v")) is not None or c.find(Q("is")) is not None)),
                "merged": [n.get("ref") for n in root.findall(".//" + Q("mergeCell"))],
                "dependencies": dependencies, "print_areas": defined,
                "page_setup": setup.attrib if setup is not None else {},
                "margins": margins.attrib if margins is not None else {},
                "breaks": [n.attrib for n in root.findall(".//" + Q("brk"))],
                "drawings": len(root.findall(Q("drawing"))),
                "purpose": ("matriz" if name.strip() in {v[0] for v in MATRIX_SHEETS.values()}
                            else "documento" if name.strip() in DOC_SHEETS.values() or name.startswith("IND ")
                            else "datos" if name == "Datos Contrato" else "auxiliar")})
            if name.strip() == 'MATRIZ IRL':
                for row in root.findall('.//'+Q('row')):
                    n = int(row.get('r'))
                    if n < 2: continue
                    values = {re.match(r'[A-Z]+',c.get('r')).group():c for c in row.findall(Q('c'))}
                    role_cell = values.get('B'); role = cell_text(role_cell,strings).strip() if role_cell is not None else ''
                    if not role: continue
                    missing = [col for col in 'CDEF' if col not in values or
                               values[col].find(Q('f')) is None and not cell_text(values[col],strings).strip()]
                    if missing:pending.append({'sheet':name,'row':n,'role':role,'columns':missing})
        media = [{"part": n, "sha256": digest(z.read(n)), "bytes": len(z.read(n))}
                 for n in z.namelist() if n.startswith("xl/media/")]
        return {"sha256": digest(raw), "sheet_count": len(sheets), "sheets": sheets,
            "formula_count": sum(s["formulas"] for s in sheets), "media": media,
            "media_count": len(media), "emf_count": sum(m["part"].lower().endswith(".emf") for m in media),
            "print_area_count": sum(len(s["print_areas"]) for s in sheets), 'matrix_pending':pending}


def read_sheet(raw: bytes, name: str, start: int = 1, count: int = 60) -> dict:
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); name = resolve_sheet(files, name)
        root = ET.fromstring(z.read(files[name])); strings = shared_strings(z)
        cells = []
        for c in root.findall(".//" + Q("c")):
            row = int(re.search(r"\d+", c.get("r")).group())
            if start <= row < start + count:
                formula = c.find(Q("f"))
                cells.append({"cell": c.get("r"), "row": row,
                    "value": cell_text(c, strings), "formula": formula.text if formula is not None else None,
                    "calculated": formula is not None,
                    "style": c.get("s", "0"), "type": c.get("t", "n")})
        styles = ET.fromstring(z.read("xl/styles.xml"))
        def items(tag):
            n = styles.find(Q(tag)); return list(n) if n is not None else []
        fonts, fills, borders, xfs = [items(n) for n in ("fonts", "fills", "borders", "cellXfs")]
        css = []
        for xf in xfs:
            font = fonts[int(xf.get("fontId", 0))]; fill = fills[int(xf.get("fillId", 0))]
            align = xf.find(Q("alignment")); size = font.find(Q("sz")); color = font.find(Q("color"))
            fg = fill.find(".//" + Q("fgColor"))
            border = borders[int(xf.get("borderId", 0))]
            style = {"fontSize": min(72, float(size.get("val", 11))) if size is not None else 11,
                     "fontWeight": "bold" if font.find(Q("b")) is not None and font.find(Q("b")).get("val", "1") != "0" else "normal",
                     "fontStyle": "italic" if font.find(Q("i")) is not None and font.find(Q("i")).get("val", "1") != "0" else "normal"}
            if color is not None and color.get("rgb"): style["color"] = "#" + color.get("rgb")[-6:]
            if fg is not None and fg.get("rgb"): style["backgroundColor"] = "#" + fg.get("rgb")[-6:]
            if align is not None:
                style["textAlign"] = align.get("horizontal", "left").replace("general", "left")
            for edge in ("top", "bottom", "left", "right"):
                n = border.find(Q(edge))
                if n is not None and n.get("style"): style["border" + edge.title()] = "1px solid #7c8da0"
            css.append(style)
        return {"name": name, "cells": cells, "styles": css,
            "merged": [n.get("ref") for n in root.findall(".//" + Q("mergeCell"))],
            "columns": [n.attrib for n in root.findall(".//" + Q("col"))],
            "heights": {r.get("r"): r.get("ht") for r in root.findall(".//" + Q("row")) if r.get("ht")},
            "last_row": max([1, *[int(r.get("r")) for r in root.findall(".//" + Q("row"))]]),
            "start": start, "count": count}


def cell_format(styles: ET.Element, cell: ET.Element, changes: dict) -> None:
    """Clone a cell style so formatting one cell never changes its neighbours."""
    xfs = styles.find(Q("cellXfs")); fonts = styles.find(Q("fonts")); fills = styles.find(Q("fills"))
    xf = deepcopy(xfs[int(cell.get("s", "0"))])
    font = deepcopy(fonts[int(xf.get("fontId", "0"))])
    for key, tag in (("bold", "b"), ("italic", "i")):
        if key in changes:
            for old in list(font.findall(Q(tag))): font.remove(old)
            if changes[key]: ET.SubElement(font, Q(tag))
    if "font_size" in changes:
        n = font.find(Q("sz"))
        if n is None: n = ET.SubElement(font, Q("sz"))
        n.set("val", str(changes["font_size"]))
    if any(key in changes for key in ("bold", "italic", "font_size")):
        fonts.append(font); fonts.set("count", str(len(fonts)))
        xf.set("fontId", str(len(fonts)-1)); xf.set("applyFont", "1")
    if "fill_color" in changes:
        fill = ET.Element(Q("fill")); pattern = ET.SubElement(fill, Q("patternFill"), {"patternType":"solid"})
        ET.SubElement(pattern, Q("fgColor"), {"rgb":"FF"+changes["fill_color"].lstrip("#").upper()})
        ET.SubElement(pattern, Q("bgColor"), {"indexed":"64"})
        fills.append(fill); fills.set("count", str(len(fills)))
        xf.set("fillId", str(len(fills)-1)); xf.set("applyFill", "1")
    if any(key in changes for key in ("align", "wrap")):
        align = xf.find(Q("alignment"))
        if align is None:
            align = ET.Element(Q("alignment"))
            index = next((i for i, child in enumerate(xf) if child.tag in {Q("protection"), Q("extLst")}), len(xf))
            xf.insert(index, align)
        if "align" in changes: align.set("horizontal", changes["align"])
        if "wrap" in changes: align.set("wrapText", "1" if changes["wrap"] else "0")
        xf.set("applyAlignment", "1")
    # Reuse identical styles, including when pasting the same format repeatedly.
    serialized = xml(xf)
    index = next((i for i, old in enumerate(xfs) if xml(old) == serialized), None)
    if index is None:
        index = len(xfs); xfs.append(xf); xfs.set("count", str(len(xfs)))
    cell.set("s", str(index))


def edit_workbook(raw: bytes, sheet: str, edits: list[dict]) -> bytes:
    """Edits materialize into a new XLSX; no JSON overrides or shadow content."""
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); sheet = resolve_sheet(files, sheet)
        root = ET.fromstring(z.read(files[sheet]))
        styles = ET.fromstring(z.read("xl/styles.xml")); format_changed = False
        merges = []
        def column_number(value):
            return sum((ord(c)-64)*26**i for i,c in enumerate(reversed(value)))
        for node in root.findall(".//"+Q("mergeCell")):
            first, _, last = node.get("ref", "").partition(":")
            a=re.fullmatch(r"([A-Z]+)([1-9]\d*)",first); b=re.fullmatch(r"([A-Z]+)([1-9]\d*)",last or first)
            if a and b: merges.append((first,column_number(a[1]),int(a[2]),column_number(b[1]),int(b[2])))
        for edit in edits:
            coord = edit["cell"]
            match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,5})",coord)
            if not match: raise LayoutError("Referencia de celda inválida")
            col,row = column_number(match[1]),int(match[2])
            if any(first!=coord and left<=col<=right and top<=row<=bottom for first,left,top,right,bottom in merges):
                raise LayoutError("Edita la celda principal del rango combinado, no una celda cubierta")
            cell = ensure_cell(root, coord)
            column = re.match(r"[A-Z]+", coord).group()
            if sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(column))) > 16384:
                raise LayoutError("La columna excede el límite de Excel")
            if "formula" in edit and edit["formula"] is not None:
                formula = edit["formula"].lstrip("=")
                validate_cell_text(formula)
                if re.search(r"\[|\||\b(?:DDE|WEBSERVICE|HYPERLINK|RTD|CALL|EXEC|SHELL|REGISTER(?:\.ID)?|SQL\.REQUEST|IMAGE)\s*\(",
                             re.sub(r'"(?:[^"]|"")*"','""',formula), re.I):
                    raise LayoutError("Las fórmulas no pueden abrir conexiones externas")
                for child in list(cell): cell.remove(child)
                cell.attrib.pop("t", None); ET.SubElement(cell, Q("f")).text = formula
            elif "value" in edit:
                # Formula replacement must be explicit, never an accidental edit.
                if cell.find(Q("f")) is not None:
                    raise LayoutError("Esta celda es calculada. Edita su fórmula explícitamente")
                value = edit["value"]
                if isinstance(value, (float, int)) and not isinstance(value, bool): set_numeric(root, coord, value)
                else: set_text(root, coord, str(value or ""))
            if edit.get("style_from"):
                source = root.find(".//"+Q("c")+"[@r='"+edit["style_from"]+"']")
                if source is None: raise LayoutError("La celda de origen del estilo no existe")
                cell.set("s", source.get("s", "0"))
            if edit.get("format"):
                cell_format(styles, cell, edit["format"]); format_changed = True
            if edit.get("row_height"):
                row = root.find(".//" + Q("row") + "[@r='" + re.search(r"\d+", coord).group() + "']")
                row.set("ht", str(edit["row_height"])); row.set("customHeight", "1")
        book = ET.fromstring(z.read("xl/workbook.xml"))
        calc = book.find(Q("calcPr"))
        if calc is None:
            calc = ET.Element(Q("calcPr"))
            following = {Q(name) for name in ("oleSize", "customWorkbookViews", "pivotCaches", "smartTagPr", "smartTagTypes", "webPublishing", "fileRecoveryPr", "webPublishObjects", "extLst")}
            index = next((i for i, child in enumerate(book) if child.tag in following), len(book))
            book.insert(index, calc)
        calc.set("fullCalcOnLoad", "1"); calc.set("forceFullCalc", "1"); calc.set("calcMode", "auto")
        # Invalidate all cached formula results while keeping every formula intact.
        changes = {files[sheet]: xml(root), "xl/workbook.xml": xml(book)}
        if format_changed: changes["xl/styles.xml"] = xml(styles)
        # Keep deterministic direct-reference ROLE keys while invalidating all
        # other calculation caches. Without this, an unrelated Excel edit
        # silently hides most PTS roles until LibreOffice recalculates.
        reference_root = (root if sheet == "MATRIZ IRL" else
                          ET.fromstring(z.read(files["MATRIZ IRL"])))
        direct_roles = {
            cell.get("r"): cell_text(cell, shared_strings(z))
            for cell in reference_root.findall(".//" + Q("c"))
            if re.fullmatch(r"AN[1-9]\d*", cell.get("r", ""))
        }
        for path in files.values():
            current = root if path == files[sheet] else ET.fromstring(z.read(path))
            changed = path == files[sheet]
            for c in current.findall(".//" + Q("c")):
                formula = c.find(Q("f"))
                if formula is None:
                    continue
                direct = re.fullmatch(
                    r"'?MATRIZ IRL'?!\$?AN\$?([1-9]\d*)",
                    (formula.text or "").strip(), re.I,
                )
                value = direct_roles.get("AN" + direct[1], "") if direct else ""
                if value:
                    cached = c.find(Q("v"))
                    if cached is None:
                        cached = ET.SubElement(c, Q("v"))
                    cached.text = value
                    c.set("t", "str")
                    changed = True
                else:
                    cached = c.find(Q("v"))
                    if cached is not None:
                        c.remove(cached)
                        changed = True
            if changed:
                changes[path] = xml(current)
        return pack(z, changes)


def _matrix_rows(z: ZipFile, files: dict, strings: list[str],
                 sheet: str) -> list[tuple[int, dict[str, str]]]:
    """Read OOXML matrix content without relying on volatile Calc caches.

    The supplied PTS sheet has 23 role keys that directly reference
    'MATRIZ IRL'!ANn, and one duplicated Gasfiter row whose 17 procedure
    cells use shared same-sheet formulas. clean_master() correctly removes
    stale formula caches but these *deterministic* references must still
    be resolved when indexing, auditing and generating PDFs.
    Only direct cell references are evaluated; no arbitrary formulas,
    fuzzy role inference or synthetic preventive measures are introduced.
    """
    name = resolve_sheet(files, sheet)
    root = ET.fromstring(z.read(files[name]))
    nodes = {c.get("r", ""): c for c in root.findall(".//" + Q("c"))}
    external_nodes = {}
    if name == "MATRIZ PTS":
        source = ET.fromstring(z.read(files[resolve_sheet(files, "MATRIZ IRL")]))
        external_nodes = {c.get("r", ""): c
                          for c in source.findall(".//" + Q("c"))}
    shared: dict[str, tuple[str, str]] = {}
    for address, cell in nodes.items():
        f = cell.find(Q("f"))
        if f is not None and f.get("t") == "shared" and f.get("si") is not None \
                and (f.text or "").strip():
            shared[f.get("si")] = (address, f.text.strip())

    def number(column: str) -> int:
        value = 0
        for char in column:
            value = value * 26 + ord(char) - 64
        return value

    def letters(number_value: int) -> str:
        result = ""
        while number_value > 0:
            number_value, remainder = divmod(number_value - 1, 26)
            result = chr(65 + remainder) + result
        return result

    def value(address: str, seen: frozenset[str] = frozenset()) -> str:
        if address in seen:
            return ""
        cell = nodes.get(address)
        if cell is None:
            return ""
        cached = cell_text(cell, strings).strip()
        if cached and cached not in ERRORS:
            return cached
        f = cell.find(Q("f"))
        if f is None:
            return cached
        formula = (f.text or "").strip()
        if name == "MATRIZ PTS":
            direct = re.fullmatch(
                r"'?MATRIZ IRL'?!\$?(AN)\$?([1-9]\d*)", formula, re.I
            )
            if direct:
                target = external_nodes.get("AN" + direct[2])
                return cell_text(target, strings).strip() if target is not None else ""
        next_seen = seen | {address}
        # A same-sheet direct formula is safe to resolve recursively.
        direct_local = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9]\d*)", formula, re.I)
        if direct_local:
            return value(direct_local[1] + direct_local[2], next_seen)
        if not formula and f.get("t") == "shared" and f.get("si") in shared:
            anchor_address, anchor_formula = shared[f.get("si")]
            anchor = re.fullmatch(r"([A-Z]+)([1-9]\d*)", anchor_address)
            local_ref = re.fullmatch(
                r"\$?([A-Z]{1,3})\$?([1-9]\d*)", anchor_formula, re.I
            )
            current = re.fullmatch(r"([A-Z]+)([1-9]\d*)", address)
            if anchor and local_ref and current:
                col = number(local_ref[1]) + number(current[1]) - number(anchor[1])
                row = int(local_ref[2]) + int(current[2]) - int(anchor[2])
                if col > 0 and row > 0:
                    return value(letters(col) + str(row), next_seen)
        return cached

    result = []
    for row in root.findall(".//" + Q("sheetData") + "/" + Q("row")):
        index = int(row.get("r", "0"))
        if index < 2:
            continue
        values = {re.match(r"[A-Z]+", c.get("r", "")).group():
                  value(c.get("r", ""))
                  for c in row.findall(Q("c"))
                  if re.match(r"[A-Z]+", c.get("r", ""))}
        result.append((index, values))
    return result


def roles(raw: bytes) -> dict:
    """Exact workbook keys; no fuzzy matching or invented associations."""
    result: dict[str, dict] = {}
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); strings = shared_strings(z)
        for kind, (wanted, col) in MATRIX_SHEETS.items():
            try: name = resolve_sheet(files, wanted)
            except LayoutError: continue
            for n, values in _matrix_rows(z, files, strings, name):
                cargo = values.get(col, "").strip()
                if cargo and len(cargo) < 160:
                    result.setdefault(cargo, {}).setdefault(kind, []).append(n)
    return result


def resolve_workbook_role(index: dict, entered_role: str, kind: str) -> str:
    """Resolve an input specialty to ONE verified Excel source role.

    The source contains ALBAÑIL, while the user can select ALBAÑILERÍA.
    No fuzzy guesses, duplicate roles or implicit approvals are permitted.
    """
    requested = normalize_cargo(entered_role)
    if not requested or kind not in MATRIX_SHEETS:
        raise LayoutError("Selecciona un cargo con matriz preventiva existente")
    if entered_role in index and kind in index[entered_role]:
        return entered_role
    candidates = [role for role, sections in index.items()
                  if kind in sections and normalize_cargo(role) == requested]
    if len(candidates) != 1:
        raise LayoutError(
            "No hay correspondencia única de " + entered_role +
            " en la matriz " + kind + " del Excel publicado"
        )
    return candidates[0]


# Equivalencias documentadas entre las DOS matrices de la plantilla de GALANT.
# Sólo se aplica al resumen de condiciones, nunca a la matriz de peligros.
# No se equipara IMPERMEABILIZADOR con MEMBRANA ASFALTICA: podría usar otro sistema.
_IRL_SUMMARY_ALIASES = {
    "TECHADOR": "TECHUMBRE",
    "OPERARIO DE HORMIGON": "OPERARIO DE HORMIGON",
    "ALUMINERO": "ALUMINIOS",
    "OPERARIO DE URBANIZACION": "URBANIZACION",
    "ESTRUCTURERO METALICO": "ESTRUCTURAS METALICAS",
    "HOJALATERO": "HOJALATERIA",
    "ALBANIL": "ALBANILERIA",
    "INSTALADOR DE EIFS": "INS EIFS",
    "INSTALADOR DE PANDERETAS / VIBRADOS": "VIBRADOS (PANDERETAS)",
    "MUEBLISTA": "INST DE MUEBLES",
    "PAISAJISTA": "PAISAJISMO",
    "OPERARIO DE OBRA GRUESA": "OBRA GRUESA",
}


def _irl_role_key(value: str) -> str:
    plain = unicodedata.normalize("NFD", str(value or "").upper())
    return re.sub(r"\s+", " ", "".join(c for c in plain if not unicodedata.combining(c))).strip()


def _summary_matches(role: str, by_key: dict) -> list:
    """Prefer the supplied job name. Never use an alias to hide duplicate rows."""
    key = _irl_role_key(role)
    return by_key.get(key, by_key.get(_IRL_SUMMARY_ALIASES.get(key, key), []))


def bind_irl_summary_lookup(z: ZipFile, files: dict, target: ET.Element, role: str) -> bool:
    """Repara referencias VLOOKUP rotas en la COPIA desechable del Excel.

    Las cabeceras del IRL y de sus páginas de continuación quedan unidas a las
    cuatro celdas exactas del puesto en Matriz IRL Optimizada. Las filas de
    peligros siguen dependiendo exclusivamente de MATRIZ IRL y se verifican
    contra el PDF generado; nunca se simula un cálculo exitoso.
    """
    columns = {"A23": "B", "A25": "C", "A28": "D", "A31": "E"}
    summary_cells = {
        coord: target.find(".//" + Q("c") + "[@r='" + coord + "']")
        for coord in columns
    }
    lookup_present = any(
        cell is not None and (formula := cell.find(Q("f"))) is not None
        and ("VLOOKUP(" in (formula.text or "").upper() or "#REF!" in (formula.text or "").upper())
        for cell in summary_cells.values()
    )
    if not lookup_present:
        return False

    source_name = resolve_sheet(files, "Matriz IRL Optimizada")
    source = ET.fromstring(z.read(files[source_name]))
    strings = shared_strings(z)
    by_key = {}
    for row in source.findall(".//" + Q("row")):
        number = int(row.get("r", "0"))
        if number < 2:
            continue
        cell = row.find(Q("c") + "[@r='A" + str(number) + "']")
        if cell is not None:
            by_key.setdefault(_irl_role_key(cell_text(cell, strings)), []).append((number, row))
    matches = _summary_matches(role, by_key)

    if len(matches) != 1:
        raise LayoutError(
            "El cargo " + (role or "sin seleccionar") +
            " no tiene una correspondencia única y verificada en "
            "'Matriz IRL Optimizada'. Revisa las condiciones del puesto y "
            "agrega una fila para el cargo exacto antes de emitir el IRL."
        )
    row_no, record = matches[0]
    for coordinate, column in columns.items():
        source_cell = record.find(Q("c") + "[@r='" + column + str(row_no) + "']")
        raw_value = cell_text(source_cell, strings).strip() if source_cell is not None else ""
        if not raw_value or raw_value in ERRORS:
            raise LayoutError(
                "El cargo " + role + " no tiene completas las condiciones de "
                "trabajo del IRL: Matriz IRL Optimizada!" + column + str(row_no)
            )
        cell = summary_cells[coordinate]
        if cell is not None and cell.find(Q("f")) is None:
            old = cell_text(cell, strings).strip()
            if old and old not in {"REVISAR CARGO EN MATRIZ", "#N/A", "#REF!"}:
                raise LayoutError(
                    "La cabecera IRL!" + coordinate +
                    " contiene texto fijo; revisa el formato antes de recalcular."
                )
        cell = ensure_cell(target, coordinate)
        for child in list(cell):
            cell.remove(child)
        cell.attrib.pop("t", None)
        ET.SubElement(cell, Q("f")).text = (
            "'Matriz IRL Optimizada'!$" + column + "$" + str(row_no)
        )
    return True


def fill_workbook(raw: bytes, data: dict, code: str) -> bytes:
    if code not in DOC_SHEETS: raise LayoutError("Documento desconocido")
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); name = resolve_sheet(files, "Datos Contrato")
        root = ET.fromstring(z.read(files[name]))
        for coordinate, field in SOURCE_FIELDS.items():
            # Salary-in-words stays a live Excel formula when the master has one.
            cell = ensure_cell(root, coordinate)
            if coordinate == "C33" and cell.find(Q("f")) is not None: continue
            typed_input(root, coordinate, field, data)
        changes = {}
        target_name = resolve_sheet(files, DOC_SHEETS[code]); target = ET.fromstring(z.read(files[target_name]))
        if code == 'extension_addendum':
            try:
                new_end = date.fromisoformat(get_data(data, 'contract.new_end'))
                old_end = date.fromisoformat(get_data(data, 'contract.end'))
                if new_end <= old_end: raise ValueError()
            except ValueError: raise LayoutError('La prórroga debe ser posterior al término del contrato') from None
            set_numeric(target, 'M4', (new_end - date(1899, 12, 30)).days)
        if code == 'sworn_declaration':
            if get_data(data, 'worker.name'): raise LayoutError('La declaración sin trabajadores no admite un trabajador asignado')
            period = get_data(data, 'extra.declaration_period')
            try:
                if not re.fullmatch(r'\d{4}-\d{2}', period): raise ValueError()
                period_date = date.fromisoformat(period + '-01')
            except ValueError: raise LayoutError('Indica el período real de la declaración (AAAA-MM)') from None
            if not get_data(data, 'extra.principal_company'): raise LayoutError('Falta la empresa mandante real')
            set_numeric(root, 'C45', (period_date - date(1899, 12, 30)).days)
            if 'GALANT Datos' not in files: raise LayoutError('Importa la revisión con vínculos de declaración corregidos')
        if 'GALANT Datos' in files:
            context = ET.fromstring(z.read(files['GALANT Datos']))
            set_text(context, 'B2', get_data(data, 'extra.principal_company'))
            set_text(context, 'B4', get_data(data, 'extra.representative_nationality'))
            changes[files['GALANT Datos']] = xml(context)
        if code == 'induction':
            protect_induction_evaluation_header(target, shared_strings(z))
            drop_duplicate_signature_labels(z, files[target_name], target, shared_strings(z))
        if code == 'ppe_delivery':
            for index, amount in enumerate(delivery_quantities(get_data(data, 'event.epp_items')), 12):
                set_text(target, 'D' + str(index), str(amount) if amount else '')
        if code == "irl":
            bind_irl_summary_lookup(z, files, target, get_data(data, "role"))
            header = target.find(".//" + Q("c") + "[@r='A9']/" + Q("f"))
            if header is not None and all(token in (header.text or "").upper() for token in
                    ('"FECHA:', 'DAY(TODAY())', 'MONTH(TODAY())', 'YEAR(TODAY())')):
                header.text = re.sub(r"TODAY\(\)", "'Datos Contrato'!C40", header.text, flags=re.I)
            company = target.find(".//" + Q("c") + "[@r='A10']/" + Q("f"))
            expression = (company.text or "").upper().replace("$", "") if company is not None else ""
            if all(token in expression for token in ('"EMPRESA:', 'RUT EMPRESA:', "'DATOS CONTRATO'!C5", "'DATOS CONTRATO'!C6")):
                company.text = '\"EMPRESA: \" & \'Datos Contrato\'!C5 & CHAR(10) & \"RUT EMPRESA: \" & \'Datos Contrato\'!C6'
        # Every supplied context is written including blanks, so examples cannot leak.
        changes.update({files[name]: xml(root), files[target_name]: xml(target)})
        return pack(z, changes)


def delivery_quantities(text: str) -> list[int]:
    """Usa el mismo catálogo que el formulario y las reglas del backend."""
    from .javiera_epp import EppInputError, epp_quantities
    try:
        return epp_quantities(text)
    except EppInputError as exc:
        raise LayoutError(str(exc)) from None



def clean_master(raw: bytes) -> bytes:
    """Empty example inputs and cached document results; keep matrices and formulas.

    Unused shared strings are removed too, so a downloaded clean master does not
    carry an invisible copy of the old cached names. The original is retained
    separately for audit and sample-leak checks.
    """
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); changes = {}
        shared = ET.fromstring(z.read('xl/sharedStrings.xml')) if 'xl/sharedStrings.xml' in z.namelist() else None
        string_nodes = list(shared) if shared is not None else []
        for name,path in files.items():
            root = ET.fromstring(z.read(path))
            if name == 'Datos Contrato':
                for ref in [*SOURCE_FIELDS,'C45']:
                    cell = ensure_cell(root,ref)
                    if cell.find(Q('f')) is None:set_text(root,ref,'')
                links = root.find(Q('hyperlinks')); removed = set()
                if links is not None:
                    for link in list(links):
                        if link.get('ref') in SOURCE_FIELDS:
                            removed.add(link.get('{'+R+'}id'));links.remove(link)
                    if not len(links):root.remove(links)
                rel_path = posixpath.dirname(path)+'/_rels/'+posixpath.basename(path)+'.rels'
                if removed and rel_path in z.namelist():
                    relationships = ET.fromstring(z.read(rel_path))
                    for rel in list(relationships):
                        if rel.get('Id') in removed:relationships.remove(rel)
                    changes[rel_path] = xml(relationships)
            if name.strip() == DOC_SHEETS['extension_addendum']:set_text(root,'M4','')
            if name.strip() == DOC_SHEETS['ppe_delivery']:
                for row in range(12,20):set_text(root,'D'+str(row),'')
            for cell in root.findall('.//'+Q('c')):
                if cell.find(Q('f')) is not None:
                    value = cell.find(Q('v'))
                    if value is not None:cell.remove(value)
                elif cell.get('t') == 's':
                    value = cell.find(Q('v'))
                    if value is not None:
                        try: node=string_nodes[int(value.text)]
                        except (ValueError,TypeError,IndexError):raise LayoutError('Referencia de texto compartido inválida') from None
                        cell.remove(value);cell.set('t','inlineStr');inline=ET.SubElement(cell,Q('is'))
                        for child in node:inline.append(deepcopy(child))
            changes[path]=xml(root)
        if shared is not None:changes['xl/sharedStrings.xml']=xml(ET.Element(Q('sst'),{'count':'0','uniqueCount':'0'}))
        result = pack(z,changes)
    return edit_workbook(result,'Datos Contrato',[])


def repair_master(raw: bytes) -> tuple[bytes, list[str]]:
    """Proven defects only; original remains an immutable, separately stored revision."""
    notes = []; changes = {}
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); strings = shared_strings(z)
        try:
            name = resolve_sheet(files, "IRL"); root = ET.fromstring(z.read(files[name]))
            # In complete layouts row 61 is a spacer below the page heading.
            # The legacy +9 repair would duplicate risk 9 and create a 13th
            # formula slot. Only attempt it on an incomplete legacy layout.
            linked = {c.get("r") for c in root.iter(Q("c"))
                      if "MATRIZ IRL" in c.findtext(Q("f"), "").upper()}
            complete_rows = sum(all(col + str(n) in linked for col in "ABCD")
                                for n in range(35, 71))
            for col in ("ABCD" if complete_rows < 12 else ""):
                target = root.find(".//" + Q("c") + "[@r='" + col + "61']")
                source = root.find(".//" + Q("c") + "[@r='" + col + "63']")
                f = source.find(Q("f")) if source is not None else None
                if target is not None and target.find(Q("f")) is None and f is not None and ",0)+9" in (f.text or ""):
                    for child in list(target): target.remove(child)
                    target.attrib.pop("t", None)
                    ET.SubElement(target, Q("f")).text = f.text.replace(",0)+9", ",0)+8")
                    notes.append("IRL!" + col + "61: vínculo al registro 9 del cargo; se conserva el registro 10 en " + col + "63")
            changes[files[name]] = xml(root)
        except LayoutError: pass
        # Contract literals hard-code the example city even when Datos Contrato
        # changes. Replace only that locality inside formula string literals.
        data_root = ET.fromstring(z.read(files[resolve_sheet(files, "Datos Contrato")]))
        c = data_root.find(".//" + Q("c") + "[@r='C12']")
        old_city = cell_text(c, strings) if c is not None else ""
        if len(old_city.strip()) >= 6:
            plain_city = "".join(c for c in unicodedata.normalize("NFD", old_city) if not unicodedata.combining(c))
            accents = {"A": "[AÁÀÄÂ]", "E": "[EÉÈËÊ]", "I": "[IÍÌÏÎ]", "O": "[OÓÒÖÔ]", "U": "[UÚÙÜÛ]", "N": "[NÑ]"}
            city_pattern = "".join(accents.get(c.upper(), re.escape(c)) for c in plain_city)
            for code in ("labor_contract", "transfer_addendum", "extension_addendum"):
                try: sheet = resolve_sheet(files, DOC_SHEETS[code])
                except LayoutError: continue
                target_root = ET.fromstring(z.read(files[sheet])); changed = False
                for c in target_root.findall(".//" + Q("c")):
                    f = c.find(Q("f"))
                    if f is None: continue
                    def replace_literal(match):
                        text = match.group()[1:-1]
                        parts = re.split(city_pattern, text, flags=re.I)
                        if len(parts) == 1: return match.group()
                        return "&'Datos Contrato'!C12&".join('"' + p + '"' for p in parts)
                    updated = re.sub(r'"(?:[^"]|"")*"', replace_literal, f.text or "")
                    if updated != f.text:
                        f.text = updated; changed = True; notes.append(sheet + "!" + c.get("r") + ": ciudad vinculada a Datos Contrato")
                if changed: changes[files[sheet]] = xml(target_root)
        # The original declaration hard-codes the principal and takes the
        # representative nationality from the worker. Bind these explicit inputs.
        try:
            decl_name = resolve_sheet(files, DOC_SHEETS['sworn_declaration'])
            declaration = ET.fromstring(z.read(files[decl_name])); changed = False
            for c in declaration.findall('.//' + Q('c')):
                f = c.find(Q('f'))
                if f is None: continue
                updated = f.text or ''
                if c.get('r') == 'A4':
                    updated = re.sub(r"'Datos Contrato'!\$?C\$?19", "'GALANT Datos'!$B$4", updated)
                if c.get('r') == 'A5':
                    def replace_principal(match):
                        literal = match.group()[1:-1]; parts = MANDANTE_PATTERN.split(literal)
                        return "&'GALANT Datos'!$B$2&".join('"' + p + '"' for p in parts)
                    updated = re.sub(r'"(?:[^"]|"")*"', replace_principal, updated)
                if updated != f.text:
                    f.text = updated; changed = True; notes.append(decl_name + '!' + c.get('r') + ': antecedente real de empresa')
            if changed:
                changes[files[decl_name]] = xml(declaration)
                if 'GALANT Datos' not in files:
                    book = ET.fromstring(z.read('xl/workbook.xml')); sheets = book.find(Q('sheets'))
                    sid = max(int(s.get('sheetId')) for s in sheets) + 1; rid = 'rIdGalantContext'
                    ET.SubElement(sheets, Q('sheet'), {'name':'GALANT Datos','sheetId':str(sid),'state':'hidden','{'+R+'}id':rid})
                    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
                    ET.SubElement(rels, '{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',
                        {'Id':rid,'Type':R+'/worksheet','Target':'worksheets/galant_context.xml'})
                    types = ET.fromstring(z.read('[Content_Types].xml'))
                    ET.SubElement(types, '{http://schemas.openxmlformats.org/package/2006/content-types}Override',
                        {'PartName':'/xl/worksheets/galant_context.xml','ContentType':'application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml'})
                    context = ET.Element(Q('worksheet')); ET.SubElement(context,Q('sheetData'))
                    for cell, text in {'A1':'Antecedentes del expediente','A2':'Empresa mandante','A4':'Nacionalidad del representante'}.items(): set_text(context,cell,text)
                    changes.update({'xl/workbook.xml':xml(book),'xl/_rels/workbook.xml.rels':xml(rels),
                        '[Content_Types].xml':xml(types),'xl/worksheets/galant_context.xml':xml(context)})
        except LayoutError: pass
        # Additional template literals also contain example cities/worksites.
        # Turn only exact original fact matches into native cell references.
        source_values = {c.get('r'):cell_text(c,strings) for c in data_root.findall('.//'+Q('c'))}
        candidates = []
        for coordinate in ('C12', 'D30'):
            value = source_values.get(coordinate,'').strip()
            if len(value) < 6: continue
            plain = ''.join(c for c in unicodedata.normalize('NFD', value) if not unicodedata.combining(c))
            chars = {'A':'[AÁÀÄÂ]','E':'[EÉÈËÊ]','I':'[IÍÌÏÎ]','O':'[OÓÒÖÔ]','U':'[UÚÙÜÛ]','N':'[NÑ]'}
            candidates.append((''.join(chars.get(c.upper(),re.escape(c)) for c in plain), "'Datos Contrato'!"+coordinate))
        for wanted in DOC_SHEETS.values():
            try: name = resolve_sheet(files,wanted)
            except LayoutError: continue
            path = files[name]; target = ET.fromstring(changes.get(path,z.read(path))); changed = False
            for cell in target.findall('.//'+Q('c')):
                formula = cell.find(Q('f')); text = formula.text if formula is not None else cell_text(cell,strings)
                if not text: continue
                expression = text if formula is not None else '"'+text.replace('"','""')+'"'
                for pattern, reference in candidates:
                    def replace_fact(match):
                        parts = re.split(pattern, match.group()[1:-1], flags=re.I)
                        return ('&'+reference+'&').join('"'+p+'"' for p in parts)
                    expression = re.sub(r'"(?:[^"]|"")*"',replace_fact,expression)
                if name.strip() == 'INDUCCION PREVENCION':
                    def replace_mandante(match):
                        parts = MANDANTE_PATTERN.split(match.group()[1:-1])
                        return "&'GALANT Datos'!$B$2&".join('"'+p+'"' for p in parts)
                    expression = re.sub(r'"(?:[^"]|"")*"',replace_mandante,expression)
                original_expression = text if formula is not None else '"'+text.replace('"','""')+'"'
                if expression != original_expression:
                    if formula is None:
                        for child in list(cell):cell.remove(child)
                        cell.attrib.pop('t',None); formula = ET.SubElement(cell,Q('f'))
                    formula.text = expression; changed = True
                    notes.append(name+'!'+cell.get('r')+': dato fijo vinculado al expediente')
            if name.strip() == 'INDUCCION PREVENCION' and protect_induction_evaluation_header(target, strings):
                changed = True; notes.append(name+': saltos de página para conservar completos los encabezados reconocidos')
            if changed:changes[path]=xml(target)
        return pack(z, changes), notes


def audit_preventive_master(raw: bytes) -> dict:
    """Read-only review of ALL positions before preventive publication.

    Detects incomplete/ambiguous IRL and PTS rows. Does not invent control
    measures or treat an unverified alias as an approved task description.
    """
    source: dict[str, dict[str, list[dict]]] = {"IRL": {}, "PTS": {}, "PUESTOS": {}}
    selected = {
        "IRL": ("MATRIZ IRL", "B", "CDEF"),
        "PTS": ("MATRIZ PTS", "A", "DEFGHIJKLMNOPQRST"),
        "PUESTOS": ("Matriz IRL Optimizada", "A", "BCDE"),
    }
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        strings = shared_strings(z)
        for kind, (sheet, role_column, fields) in selected.items():
            for row_number, values in _matrix_rows(z, files, strings, sheet):
                name = values.get(role_column, "").strip()
                if name and len(name) <= 160:
                    source[kind].setdefault(name, []).append({
                        "row": row_number,
                        "fields": {column: values.get(column, "").strip()
                                   for column in fields},
                    })
    normalized_summary: dict[str, list[dict]] = {}
    for role, rows in source["PUESTOS"].items():
        normalized_summary.setdefault(_irl_role_key(role), []).extend(rows)
    found = sorted(set(source["IRL"]) | set(source["PTS"]))
    findings: list[dict] = []
    def add(role: str, scope: str, matrix: str, cell: str,
            code: str, message: str, severity: str = "error") -> None:
        findings.append({"role": role, "scope": scope, "matrix": matrix,
                         "cell": cell, "code": code, "message": message,
                         "severity": severity})
    if not found:
        add("(sin cargos)", "IRL", "IRL", "B2", "NO_ROLES",
            "No existen cargos asociados a las matrices")
        add("(sin cargos)", "PTS", "PTS", "A2", "NO_ROLES",
            "No existen cargos asociados a las matrices")
    for role in found:
        risks = source["IRL"].get(role, [])
        procedures = source["PTS"].get(role, [])
        if not risks:
            add(role, "IRL", "IRL", "B2", "NO_IRL", "Cargo sin matriz IRL")
        for item in risks:
            for col, text in item["fields"].items():
                if not text:
                    add(role, "IRL", "IRL", col + str(item["row"]),
                        "EMPTY_IRL", "Actividad, peligro, consecuencia o medida sin completar")
        if not procedures:
            add(role, "PTS", "PTS", "A2", "NO_PTS", "Cargo sin matriz PTS")
        for item in procedures:
            for col, text in item["fields"].items():
                if not text:
                    add(role, "PTS", "PTS", col + str(item["row"]),
                        "EMPTY_PTS", "Apartado obligatorio del procedimiento sin completar")
        # Duplicate PTS records with different bodies are ambiguous.
        if len(procedures) > 1:
            signatures = {tuple(p["fields"][col] for col in "DEFGHIJKLMNOPQRST")
                          for p in procedures}
            if len(signatures) != 1:
                add(role, "PTS", "PTS", "A" + str(procedures[1]["row"]),
                    "CONFLICTING_PTS", "Existen procedimientos diferentes para una misma clave")
        if risks:
            matches = _summary_matches(role, normalized_summary)
            if len(matches) != 1:
                add(role, "IRL", "PUESTOS", "A2", "MISSING_SUMMARY",
                    "La matriz de condiciones no contiene una correspondencia única para este cargo")
            else:
                for col, text in matches[0]["fields"].items():
                    if not text:
                        add(role, "IRL", "PUESTOS", col + str(matches[0]["row"]),
                            "EMPTY_SUMMARY", "Faltan condiciones originales del puesto")
            normalized_risks = [
                tuple(_irl_role_key(x["fields"][c]) for c in "CDEF") for x in risks
            ]
            if len(normalized_risks) != len(set(normalized_risks)):
                add(role, "IRL", "IRL", "B" + str(risks[-1]["row"]),
                    "DUPLICATE_RISKS", "Existen riesgos idénticos repetidos; confirmar si corresponde",
                    severity="warning")
    blocking_count = sum(x["severity"] == "error" for x in findings)
    return {
        "sha256": digest(raw), "roles_total": len(found),
        "blocking_count": blocking_count,
        "warning_count": len(findings) - blocking_count,
        "findings": findings,
    }


def matrix_records(raw: bytes, role: str, kind: str) -> list[dict]:
    wanted, col = MATRIX_SHEETS[kind]
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z); name = resolve_sheet(files, wanted); strings = shared_strings(z)
        rows = []
        for row_number, values in _matrix_rows(z, files, strings, name):
            if values.get(col, "").strip() == role:
                rows.append({"row": row_number, "values": values})
        if not rows: raise LayoutError("No existe información " + kind + " para la clave exacta del cargo seleccionado")
        if kind == "IRL" and _irl_role_key(role) == "GASFITER":
            # El Excel histórico repite dos bloques de 13 riesgos para GASFITER.
            # Una de las tareas usa el rótulo GASFITERIA en vez de GASFITER.
            # Se colapsan SOLO actividades equivalentes con idénticos peligros,
            # consecuencias y medidas; los controles diferentes se conservan.
            seen: set[tuple[str, ...]] = set()
            unique: list[dict] = []
            for record in rows:
                values = record["values"]
                task = _irl_role_key(values.get("C", ""))
                if _irl_role_key(role) == "GASFITER":
                    task = re.sub(r"\bGASFITERIA\b", "GASFITER", task)
                signature = (task, *(
                    _irl_role_key(values.get(col, "")) for col in "DEF"
                ))
                if signature not in seen:
                    seen.add(signature)
                    unique.append(record)
            rows = unique
        return rows


# Las versiones históricas del Excel IRL distribuyen los doce espacios de
# impresión en filas distintas. No imponer una numeración fija: identificar
# por las CUATRO fórmulas de matriz de cada riesgo, sin tocar encabezados.
IRL_PRINT_RISK_ROWS = (39, 41, 43, 45, 47, 49, 52, 54, 56, 63, 65, 67)


def irl_risk_print_rows(root: ET.Element) -> tuple[tuple[int, ...], bool]:
    """Detectar 12 filas completas A:D vinculadas a MATRIZ IRL.

    El Excel original y sus revisiones tienen geometrías diferentes. Una
    coincidencia de filas no basta: cada espacio debe contener sus cuatro
    fórmulas de matriz, sin celdas combinadas que impidan conservar campos.
    Un diseño parcial se bloquea para evitar imprimir riesgos desfasados.
    """
    columns_by_row: dict[int, set[str]] = {}
    for cell in root.findall(".//" + Q("c")):
        address = cell.get("r", "")
        match = re.fullmatch(r"([A-D])([1-9]\d*)", address)
        formula = cell.find(Q("f"))
        if not match or formula is None or "MATRIZ IRL" not in (formula.text or "").upper():
            continue
        row_number = int(match[2])
        if 35 <= row_number <= 70:
            columns_by_row.setdefault(row_number, set()).add(match[1])

    risk_rows = tuple(sorted(row for row, cols in columns_by_row.items() if "A" in cols))
    if len(columns_by_row) == 1 and risk_rows == (45,):
        # Los fixtures antiguos representan los 12 espacios con un único
        # marcador A45; algunos contienen también B45:D45. No son una
        # maqueta real completa, pero deben conservar su vía legada.
        return tuple(45 + 2 * i for i in range(12)), False

    # The published source has one complete, fixed CARPINTERO record at row
    # 61 between eleven formula records. Its four fields must be replaced on
    # the disposable copy for every role; leaving it in place leaks another
    # specialty. Accept only the exact missing slot between two formula rows.
    if len(risk_rows) == 11 and len(columns_by_row) == 11:
        gaps = [(left + 2, right) for left, right in zip(risk_rows, risk_rows[1:])
                if right - left == 4]
        if len(gaps) == 1:
            candidate = gaps[0][0]
            cells = {cell.get("r"): cell for cell in root.findall(".//" + Q("c"))}
            previous_header = [cells.get(col + str(candidate - 1)) for col in "ABCD"]
            ordinary_header = [cells.get(col + str(risk_rows[0] - 1)) for col in "ABCD"]
            fixed = [cells.get(col + str(candidate)) for col in "ABCD"]
            if (all(cell is not None and cell.find(Q("f")) is None and
                    (cell.find(Q("v")) is not None or cell.find(Q("is")) is not None)
                    for cell in fixed)
                    and all(a is not None and b is not None and a.get("s") == b.get("s")
                            for a, b in zip(previous_header, ordinary_header))):
                columns_by_row[candidate] = set("ABCD")
                risk_rows = tuple(sorted((*risk_rows, candidate)))
    complete = (
        len(risk_rows) == 12
        and len(columns_by_row) == 12
        and all(columns_by_row[row] == set("ABCD") for row in risk_rows)
    )
    if complete:
        # Rechazar maquetas dañadas en las que escribir A:D invadiría una
        # combinación de celdas, aunque las doce filas tengan fórmulas.
        for merged in root.findall(".//" + Q("mergeCell")):
            ref = merged.get("ref", "")
            bounds = re.fullmatch(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", ref)
            if not bounds:
                continue
            left, top, right, bottom = bounds.groups()
            def column_number(letters: str) -> int:
                number = 0
                for letter in letters:
                    number = number * 26 + ord(letter) - ord("A") + 1
                return number
            if (column_number(left) <= 4 and column_number(right) >= 1
                    and any(int(top) <= row <= int(bottom) for row in risk_rows)):
                raise LayoutError(
                    "La plantilla IRL tiene celdas combinadas sobre las filas "
                    f"de riesgos ({ref}). Revisa la geometría antes de imprimir."
                )
        return risk_rows, True

    if columns_by_row:
        detail = ", ".join(
            f"{row}: faltan {''.join(sorted(set('ABCD') - columns_by_row[row]))}"
            for row in sorted(columns_by_row)
            if columns_by_row[row] != set("ABCD")
        )
        raise LayoutError(
            "La plantilla IRL tiene filas de riesgos incompletas o desordenadas "
            f"({list(risk_rows)}). "
            + (f"Columnas sin fórmula: {detail}. " if detail else "Se requieren 12 filas completas. ")
            + "Corrige la distribución original antes de imprimir."
        )
    # Plantilla de ensayo sin fórmulas de riesgos: mantener la compatibilidad
    # legada sin confundirla con una maqueta real validada.
    return tuple(45 + 2 * i for i in range(12)), False


def put_irl_risks(root: ET.Element, matrix: list[dict], rows: tuple[int, ...]) -> None:
    """Vincula cada campo a su FILA EXACTA en MATRIZ IRL, incluso entre cargos."""
    for index, target_row in enumerate(rows):
        record = matrix[index] if index < len(matrix) else None
        for dest_col, src_col in zip("ABCD", "CDEF"):
            address = dest_col + str(target_row)
            if record is None:
                set_text(root, address, "")
                continue
            source_row = record["row"]
            source_role = (
                "IF('MATRIZ IRL'!$B$" + str(source_row) +
                "='Datos Contrato'!$C$29,"
                "'MATRIZ IRL'!$" + src_col + "$" + str(source_row) + ', "")'
            )
            cell = ensure_cell(root, address)
            for child in list(cell):
                cell.remove(child)
            cell.attrib.pop("t", None)
            ET.SubElement(cell, Q("f")).text = source_role


def irl_continuations(raw: bytes, role: str) -> tuple[bytes, list[str]]:
    """Paginar las 13+ filas de riesgos sobre la disposición ORIGINAL del IRL.

    La primera hoja imprime riesgos 1-12. Las continuaciones imprimen sólo
    riesgos restantes, con membretes, bordes y encabezados sin sobrescribir.
    Todos los campos siguen siendo fórmulas que referencian la matriz aprobada.
    """
    records = matrix_records(raw, role, "IRL")
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        main_name = resolve_sheet(files, "IRL")
        source_path = files[main_name]
        original = ET.fromstring(z.read(source_path))
        rows, actual_template = irl_risk_print_rows(original)

        # La plantilla real se repara siempre, también con 1-12 riesgos.
        if not actual_template and len(records) <= 12:
            return raw, []
        first = deepcopy(original)
        put_irl_risks(first, records[:12], rows)
        changes = {source_path: xml(first)}
        if len(records) <= 12:
            return pack(z, changes), []

        book = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        types = ET.fromstring(z.read("[Content_Types].xml"))
        sheets_node = book.find(Q("sheets"))
        definitions = book.find(Q("definedNames"))
        if definitions is None:
            definitions = ET.SubElement(book, Q("definedNames"))
        max_id = max(int(sheet.get("sheetId")) for sheet in sheets_node)
        names: list[str] = []
        rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        type_ns = "http://schemas.openxmlformats.org/package/2006/content-types"
        for chunk, offset in enumerate(range(12, len(records), 12), 1):
            name = "IRL continuación " + str(chunk)
            names.append(name)
            path = "xl/worksheets/galant_cont_" + str(chunk) + ".xml"
            count = min(12, len(records) - offset)
            page = deepcopy(first)
            put_irl_risks(page, records[offset:offset + count], rows)
            if rows == (40, 42, 44, 46, 48, 50, 52, 54, 56, 63, 65, 67):
                # The 19.6 continuation reuses a 78 pt row even for long controls.
                font = _irl_font("Arial")
                for row, record in zip(rows, records[offset:offset + count]):
                    height = max(_irl_text_height(record["values"].get(col, ""), width, 9, font)
                                 for col, width in zip("CDEF", (120, 136, 144, 168)))
                    _grow_print_rows(page, row, row, height)
            if actual_template:
                # The title belongs to the detected source block, not a
                # hard-coded legacy row that can print twice on one page.
                title_row = 37 if min(rows) == 39 else min(rows) - 3
                set_text(page, "A" + str(title_row),
                         "2 - RIESGOS Y MEDIDAS PREVENTIVAS · CONTINUACIÓN " + str(chunk))
                first_print_row = 34 if min(rows) == 39 else min(rows) - 6
                last_print_row = rows[count - 1]
            else:
                # Compatibilidad con fixtures históricos que sólo definen A45.
                first_print_row, last_print_row = 39, 44 + 2 * count
            changes[path] = xml(page)

            rid = "rIdGalantCont" + str(chunk)
            ET.SubElement(sheets_node, Q("sheet"), {
                "name": name, "sheetId": str(max_id + chunk),
                "state": "visible", "{" + R + "}id": rid
            })
            ET.SubElement(rels, "{" + rel_ns + "}Relationship", {
                "Id": rid, "Type": R + "/worksheet",
                "Target": "worksheets/galant_cont_" + str(chunk) + ".xml"
            })
            ET.SubElement(types, "{" + type_ns + "}Override", {
                "PartName": "/" + path,
                "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
            })
            ET.SubElement(definitions, Q("definedName"), {
                "name": "_xlnm.Print_Area", "localSheetId": str(len(files) + chunk - 1)
            }).text = ("'" + name + "'!$A$" + str(first_print_row) +
                      ":$D$" + str(last_print_row))
            rel_path = (posixpath.dirname(source_path) + "/_rels/" +
                        posixpath.basename(source_path) + ".rels")
            if rel_path in z.namelist():
                changes["xl/worksheets/_rels/" + posixpath.basename(path) + ".rels"] = z.read(rel_path)

        changes.update({
            "xl/workbook.xml": xml(book),
            "xl/_rels/workbook.xml.rels": xml(rels),
            "[Content_Types].xml": xml(types)
        })
        return pack(z, changes), names


def irl_letter_profile(sheet_root: ET.Element) -> None:
    """Fit each reviewed IRL section to one physical Letter page across Calc versions."""
    props = sheet_root.find(Q("sheetPr"))
    if props is None:
        props = ET.Element(Q("sheetPr"))
        sheet_root.insert(0, props)
    setup_pr = props.find(Q("pageSetUpPr"))
    if setup_pr is None:
        setup_pr = ET.SubElement(props, Q("pageSetUpPr"))
    # Calc 25.2 on the private service otherwise treats the 96% scale
    # as two horizontal Letter pages despite the A:D print area.
    setup_pr.set("fitToPage", "1")
    setup = sheet_root.find(Q("pageSetup"))
    if setup is None:
        setup = ET.SubElement(sheet_root, Q("pageSetup"))
    setup.set("paperSize", "1")  # US Letter, as in CORRECTO.pdf
    setup.set("orientation", "portrait")
    setup.set("scale", "96")
    setup.set("usePrinterDefaults", "0")
    setup.set("fitToWidth", "1")
    setup.set("fitToHeight", "0")
    for tag in ("rowBreaks", "colBreaks"):
        breaks = sheet_root.find(Q(tag))
        if breaks is not None:
            sheet_root.remove(breaks)


@lru_cache(maxsize=32)
def _irl_font_path(name: str) -> str | None:
    binary = shutil.which("fc-match")
    if binary:
        try:
            result = subprocess.run([binary, "-f", "%{file}", name], capture_output=True,
                                    text=True, timeout=2, check=False)
            path = Path(result.stdout.strip())
            if result.returncode == 0 and path.is_file():
                return str(path)
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def _irl_font(name: str) -> fitz.Font:
    path = _irl_font_path(name)
    if path:
        try:
            return fitz.Font(fontfile=path)
        except (OSError, RuntimeError, ValueError, fitz.mupdf.FzErrorBase):
            pass
    return fitz.Font(fontname="helv")


def _irl_text_height(text: str, width: float, size: float, font: fitz.Font | None = None) -> float:
    """Conservative line measurement for disposable Calc cells, in points."""
    font = font or _irl_font("Arial")
    lines = 0
    for paragraph in str(text).split("\n"):
        used = 0.0
        lines += 1
        limit = max(12, width - 10)
        for word in paragraph.split():
            advance = font.text_length(word + " ", fontsize=size) * 1.08
            if used and used + advance > limit:
                lines += 1
                used = 0.0
            if advance > limit:
                extra = math.ceil(advance / limit) - 1
                lines += extra
                advance -= extra * limit
            used += advance
    return lines * size * 1.35 + 8


def _irl_readable_geometry(root: ET.Element, styles: ET.Element, strings: list[str],
                           risk_values: dict[str, str] | None = None, *,
                           column_count: int = 4, paper_width: float = 612,
                           unbroken_header: str | None = None) -> None:
    """Keep the reviewed paper and margins, wrapping at readable type sizes.

    Only disposable, recognized layouts are formatted. Merged cell text
    expands its row group, so Calc need not shrink the whole sheet to fit width.
    """
    margins = root.find(Q("pageMargins"))
    if margins is None:
        margins = ET.SubElement(root, Q("pageMargins"), {
            "left": "0.7", "right": "0.7", "top": "0.75", "bottom": "0.75",
            "header": "0.3", "footer": "0.3"})
    usable = paper_width - 72 * (float(margins.get("left", "0.7")) + float(margins.get("right", "0.7"))) - 8
    if usable < 250:
        raise LayoutError("Los márgenes del formato no dejan espacio suficiente para imprimir de forma legible")
    columns = root.find(Q("cols"))
    if columns is None:
        columns = ET.Element(Q("cols"))
        root.insert(list(root).index(root.find(Q("sheetData"))), columns)
    widths = [13.0] * column_count
    column_attributes = [{} for _ in range(column_count)]
    for column in columns:
        for index in range(column_count):
            if int(column.get("min", "1")) <= index + 1 <= int(column.get("max", "1")):
                widths[index] = float(column.get("width", "13"))
                column_attributes[index] = dict(column.attrib)
    defaults = styles.find(Q("cellStyleXfs"))
    default_font_id = int(defaults[0].get("fontId", "0")) if defaults is not None and len(defaults) else 0
    default_font = styles.find(Q("fonts"))[default_font_id]
    font_name = default_font.find(Q("name"))
    font_size = default_font.find(Q("sz"))
    normal = _irl_font(font_name.get("val", "Calibri") if font_name is not None else "Calibri")
    size = float(font_size.get("val", "11")) if font_size is not None else 11
    # Excel column units follow the Normal font digit width. Font substitution
    # on Linux changes that width, so a fixed seven-pixel assumption shrinks PDF text.
    digit_width = max(normal.text_length(digit, fontsize=size) for digit in "0123456789")
    points = [width * digit_width + 3.75 for width in widths]
    points = [value * usable / sum(points) for value in points]
    header = root.find(".//" + Q("c") + "[@r='" + unbroken_header + "']") if unbroken_header else None
    if header is not None and cell_text(header, strings).strip():
        xf = styles.find(Q("cellXfs"))[int(header.get("s", "0"))]
        font = styles.find(Q("fonts"))[int(xf.get("fontId", "0"))]
        name, size_node = font.find(Q("name")), font.find(Q("sz"))
        family = name.get("val", "Calibri") if name is not None else "Calibri"
        face = [label for tag, label in (("b", "Bold"), ("i", "Italic"))
                if (flag := font.find(Q(tag))) is not None and flag.get("val", "1") != "0"]
        if face:
            family += ":style=" + " ".join(face)
        header_size = max(8, float(size_node.get("val", "11")) if size_node is not None else 11)
        needed = _irl_font(family).text_length(cell_text(header, strings), fontsize=header_size) * 1.08 + 12
        index = ord(unbroken_header[0]) - 65
        if needed > points[index]:
            remaining = usable - needed
            if remaining < 20 * (column_count - 1):
                raise LayoutError("El encabezado de la tabla no cabe con su tipografía actual")
            factor = remaining / (usable - points[index])
            points = [needed if i == index else width * factor for i, width in enumerate(points)]
    for column in list(columns):
        if int(column.get("min", "1")) <= column_count:
            if int(column.get("max", "1")) > column_count:
                column.set("min", str(column_count + 1))
            else:
                columns.remove(column)
    for index, width in enumerate(points, 1):
        ET.SubElement(columns, Q("col"), {**column_attributes[index - 1], "min": str(index), "max": str(index),
            "width": str((width - 3.75) / digit_width), "customWidth": "1"})
    columns[:] = sorted(columns, key=lambda item: int(item.get("min", "1")))
    rows = {int(row.get("r")): row for row in root.findall(".//" + Q("row"))}
    default = root.find(Q("sheetFormatPr"))
    default_height = float(default.get("defaultRowHeight", "15")) if default is not None else 15
    merged = []
    last_column = chr(64 + column_count)
    for cell in root.findall(".//" + Q("mergeCell")):
        match = re.fullmatch(r"([A-" + last_column + r"])(\d+):([A-" + last_column + r"])(\d+)", cell.get("ref", ""))
        if match:
            merged.append((match[1] + match[2], ord(match[1]) - 65, int(match[2]),
                           ord(match[3]) - 65, int(match[4])))
    formatted = {}
    measured_fonts = {}
    for cell in root.findall(".//" + Q("c")):
        match = re.fullmatch(r"([A-" + last_column + r"])(\d+)", cell.get("r", ""))
        if not match:
            continue
        if "s" not in cell.attrib:
            row = rows.get(int(match[2]))
            inherited = column_attributes[ord(match[1]) - 65].get("style", "0")
            if row is not None and row.get("customFormat") in {"1", "true"}:
                inherited = row.get("s", inherited)
            cell.set("s", inherited)
        xf = styles.find(Q("cellXfs"))[int(cell.get("s", "0"))]
        font = styles.find(Q("fonts"))[int(xf.get("fontId", "0"))]
        size_node = font.find(Q("sz"))
        size = max(float(size_node.get("val", "11")) if size_node is not None else 11,
                   9 if risk_values is not None and cell.get("r") in risk_values else 8)
        key = (cell.get("s", "0"), size)
        if key not in formatted:
            changes = {"wrap": True}
            original_size = float(size_node.get("val", "11")) if size_node is not None else 11
            if size > original_size:
                changes["font_size"] = size
            cell_format(styles, cell, changes)
            formatted[key] = cell.get("s")
        else:
            cell.set("s", formatted[key])
        value = (risk_values or {}).get(cell.get("r"), cell_text(cell, strings))
        if not str(value).strip():
            continue
        col = ord(match[1]) - 65
        first = last = int(match[2])
        width = points[col]
        span = next((item for item in merged if item[0] == cell.get("r")), None)
        if span:
            _, col, first, end_col, last = span
            width = sum(points[col:end_col + 1])
        family = font.find(Q("name"))
        family_name = family.get("val", "Arial") if family is not None else "Arial"
        face = []
        for tag, label in (("b", "Bold"), ("i", "Italic")):
            flag = font.find(Q(tag))
            if flag is not None and flag.get("val", "1") != "0":
                face.append(label)
        if face:
            family_name += ":style=" + " ".join(face)
        if family_name not in measured_fonts:
            measured_fonts[family_name] = _irl_font(family_name)
        measured_font = measured_fonts[family_name]
        needed = _irl_text_height(value, width, size, measured_font)
        present = sum(float(rows[number].get("ht", str(default_height))) if number in rows else default_height
                      for number in range(first, last + 1))
        if needed > present:
            target = rows.get(last)
            if target is None:
                target = ET.SubElement(root.find(Q("sheetData")), Q("row"), {"r": str(last)})
                rows[last] = target
            target.set("ht", str(float(target.get("ht", str(default_height))) + needed - present))
            target.set("customHeight", "1")
    data = root.find(Q("sheetData"))
    data[:] = sorted(data, key=lambda row: int(row.get("r", "0")))


def _measure_formula_values(raw: bytes, source: ET.Element, name: str) -> None:
    """Transfer only recalculated values, retaining source XML and graphics."""
    if not CONVERSIONS.acquire(timeout=15):
        raise LayoutError("El motor está ocupado; vuelve a intentarlo")
    try:
        with tempfile.TemporaryDirectory(prefix="galant-measure-") as tmp:
            scoped, _ = scope_calculation(raw, [name])
            calculated = run_calc(scoped, Path(tmp))
        with ZipFile(io.BytesIO(calculated)) as computed:
            files = sheet_files(computed)
            root = ET.fromstring(computed.read(files[resolve_sheet(files, name)]))
            strings = shared_strings(computed)
            values = {c.get("r"): cell_text(c, strings) for c in root.findall(".//" + Q("c"))}
        for cell in source.findall(".//" + Q("c")):
            if cell.find(Q("f")) is not None and cell.get("r") in values:
                for old in list(cell.findall(Q("v"))):
                    cell.remove(old)
                cell.set("t", "str")
                ET.SubElement(cell, Q("v")).text = values[cell.get("r")]
    finally:
        CONVERSIONS.release()


def _grow_print_rows(root: ET.Element, start: int, end: int, needed: float) -> None:
    """Expand a wrapped cell on a print copy, preserving larger source heights."""
    defaults = root.find(Q("sheetFormatPr"))
    default = defaults.get("defaultRowHeight", "15") if defaults is not None else "15"
    rows = [row for row in root.iter(Q("row")) if start <= int(row.get("r", "0")) <= end]
    if len(rows) != end - start + 1 or any(r.get("hidden") in ("1", "true") for r in rows):
        return
    heights = [float(row.get("ht", default)) for row in rows]
    delta = (needed - sum(heights)) / len(rows)
    if delta > 0:
        for row, height in zip(rows, heights):
            row.set("ht", str(min(409.5, height + delta)))
            row.set("customHeight", "1")


def _fit_pts_sections(raw: bytes, role: str) -> bytes:
    """Size only the known 17 merged PTS sections on the disposable copy."""
    ends = (54, 56, 58, 71, 79, 86, 97, 105, 119, 134, 144, 154, 158, 163, 167, 171, 189)
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        path = files[resolve_sheet(files, "PTS.")]
        root = ET.fromstring(z.read(path))
        merges = {cell.get("ref") for cell in root.iter(Q("mergeCell"))}
        if not all(f"{coord}:G{end}" in merges for coord, end in zip(PTS_CELLS, ends)):
            return raw
        records = matrix_records(raw, role, "PTS")
        if not records:
            return raw
        font = _irl_font("Arial")
        for coord, end, column in zip(PTS_CELLS, ends, "DEFGHIJKLMNOPQRST"):
            value = records[0]["values"].get(column, "")
            needed = _irl_text_height(value, 480, 10, font)
            _grow_print_rows(root, int(coord[1:]), end, needed)
        return pack(z, {path: xml(root)})


def readable_form_profile(raw: bytes, code: str) -> bytes:
    """Correct the two reviewed wide forms on disposable OOXML only."""
    expected = {"sworn_declaration": ("S35", 1, 16), "ppe_delivery": ("E30", 5, 30)}
    if code not in expected:
        return raw
    area_end, columns, last_row = expected[code]
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        name = resolve_sheet(files, DOC_SHEETS[code])
        source = ET.fromstring(z.read(files[name]))
        strings = shared_strings(z)
        book = ET.fromstring(z.read("xl/workbook.xml"))
        index = list(files).index(name)
        area = next((node for node in book.findall(".//" + Q("definedName"))
                     if node.get("name") == "_xlnm.Print_Area" and node.get("localSheetId") == str(index)), None)
        if area is None or not (area.text or "").replace("$", "").endswith("!A1:" + area_end):
            return raw
        if any(source.find(Q(tag)) is not None for tag in ("drawing", "legacyDrawing", "oleObjects", "controls", "tableParts")):
            return raw
        references = {"A4": ("C7", "C8", "C5", "C6")} if code == "sworn_declaration" else {
            "B4": ("C17",), "D4": ("C18",), "B7": ("C5",), "D7": ("C6",)}
        for address, required in references.items():
            formula = source.find(".//" + Q("c") + "[@r='" + address + "']/" + Q("f"))
            expression = (formula.text or "").upper().replace("$", "") if formula is not None else ""
            if not all("'DATOS CONTRATO'!" + ref in expression for ref in required):
                return raw
        for cell in source.findall(".//" + Q("c")):
            match = re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r", ""))
            if (cell.find(Q("f")) is not None or cell_text(cell, strings).strip()) and (
                    match is None or len(match[1]) != 1 or ord(match[1]) - 64 > columns or int(match[2]) > last_row):
                return raw
        setup = source.find(Q("pageSetup"))
        if setup is None:
            setup = ET.SubElement(source, Q("pageSetup"))
        # A4 is the observed native output of these two supplied forms. Keep
        # an explicit Letter choice; leave unfamiliar paper profiles untouched.
        paper = setup.get("paperSize", "9")
        if paper not in {"1", "9"}:
            return raw
        width, height = (612, 792) if paper == "1" else (595.28, 841.89)
        if setup.get("orientation") == "landscape":
            width = height
        setup.set("paperSize", paper)
        setup.set("fitToWidth", "1")
        setup.set("fitToHeight", "0")
        props = source.find(Q("sheetPr"))
        if props is None:
            props = ET.Element(Q("sheetPr"))
            source.insert(0, props)
        fit = props.find(Q("pageSetUpPr"))
        if fit is None:
            fit = ET.SubElement(props, Q("pageSetUpPr"))
        fit.set("fitToPage", "1")
        _measure_formula_values(raw, source, name)
        styles = ET.fromstring(z.read("xl/styles.xml"))
        quantity = source.find(".//" + Q("c") + "[@r='D11']")
        header = "D11" if code == "ppe_delivery" and quantity is not None and cell_text(quantity, strings).strip().upper() == "CANTIDAD" else None
        _irl_readable_geometry(source, styles, strings, column_count=columns, paper_width=width, unbroken_header=header)
        area.text = "'" + name.replace("'", "''") + "'!$A$1:$" + chr(64 + columns) + "$" + str(last_row)
        return pack(z, {files[name]: xml(source), "xl/styles.xml": xml(styles), "xl/workbook.xml": xml(book)})


def _irl_page_ranges(root: ET.Element, first: int, last: int,
                     header: tuple[int, int], keep_together: tuple[int, int] | None = None) -> list[tuple[int, int]]:
    """Pack measured rows without splitting merged paragraphs or signatures."""
    defaults = root.find(Q("sheetFormatPr"))
    default_height = float(defaults.get("defaultRowHeight", "15")) if defaults is not None else 15
    rows = {int(row.get("r")): float(row.get("ht", str(default_height))) for row in root.findall(".//" + Q("row"))}
    margins = root.find(Q("pageMargins"))
    available = 792 - 72 * (float(margins.get("top", "0.75")) + float(margins.get("bottom", "0.75")))
    available -= sum(rows.get(number, default_height) for number in range(header[0], header[1] + 1)) + 24
    joins = set()
    for merge in root.findall(".//" + Q("mergeCell")):
        match = re.fullmatch(r"[A-Z]+(\d+):[A-Z]+(\d+)", merge.get("ref", ""))
        if match:
            joins.update(range(int(match[1]), int(match[2])))
    if keep_together:
        joins.update(range(*keep_together))
    result = []
    start = first
    used = 0.0
    number = first
    while number <= last:
        end = number
        while end < last and end in joins:
            end += 1
        height = sum(rows.get(index, default_height) for index in range(number, end + 1))
        if height > available:
            raise LayoutError(f"El bloque IRL de filas {number} a {end} no cabe con tipografía legible; requiere revisar el Excel")
        if used and used + height > available:
            result.append((start, number - 1))
            start, used = number, 0.0
        used += height
        number = end + 1
    result.append((start, last))
    populated = {int(row.get("r")) for row in root.findall(".//" + Q("row"))
                 if any(cell.find(Q("f")) is not None
                        or bool(cell.findtext(Q("v")))
                        or any(node.text for node in cell.findall(".//" + Q("t")))
                        for cell in row.findall(Q("c")))}
    # Calc omits an area containing only blank trailing rows. Keep that tail
    # with its preceding area so no missing sheet shifts the printed numbering.
    while len(result) > 1 and not any(result[-1][0] <= row <= result[-1][1] for row in populated):
        tail = result.pop()
        result[-1] = (result[-1][0], tail[1])
    return result


def irl_print_sections(raw: bytes, role: str,
                       continuations: list[str], *, measure_formulas: bool = False) -> tuple[bytes, list[str]]:
    """Print the reviewed IRL blocks in order on disposable Letter sheets.

    The supplied workbook has six separately drawn headers, but no manual
    breaks. Calc fits part of the next block onto the preceding physical page
    and scales all of them down. The risk continuation must also come before
    the substances and signatures, not after the complete source sheet.
    Other source geometries retain their existing printing path.
    """
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        name = resolve_sheet(files, "IRL")
        source_path = files[name]
        source = ET.fromstring(z.read(source_path))
        rows, actual = irl_risk_print_rows(source)
        if not actual or rows != tuple(range(45, 69, 2)):
            return raw, continuations
        strings = shared_strings(z)
        headers = tuple(int(cell.get("r")[1:]) for cell in source.findall(".//" + Q("c"))
                        if re.fullmatch(r"A\d+", cell.get("r", "")) and
                        "DEPARTAMENTO DE PREVENCI" in
                        unicodedata.normalize("NFKD", cell_text(cell, strings)).upper())
        if headers != (2, 39, 71, 100, 136, 168):
            raise LayoutError("Los encabezados del IRL no coinciden con la geometría revisada")
        records = matrix_records(raw, role, "IRL")
        book = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        types = ET.fromstring(z.read("[Content_Types].xml"))
        sheets = book.find(Q("sheets"))
        definitions = book.find(Q("definedNames"))
        if definitions is None:
            raise LayoutError("La plantilla IRL carece de área de impresión")
        source_index = list(files).index(name)
        area = next((node for node in definitions.findall(Q("definedName"))
                     if node.get("name") == "_xlnm.Print_Area" and
                     node.get("localSheetId") == str(source_index)), None)
        if area is None or not area.text or "$D$214" not in area.text.upper():
            raise LayoutError("El área de impresión IRL no incluye firmas y secciones finales")

        # Identity formulas occupy adjacent blank cells visually in
        # Excel. Explicit spans are needed once wrapping replaces text overflow.
        spans = {"A8": ("B8", '"TRABAJADOR:', "C17"),
                 "C8": ("D8", '"RUT:', "C18"),
                 "A9": ("B9", '"FECHA:', "C40"),
                 "C9": ("D9", '"CARGO:', "C29"),
                 "A10": ("D10", '"EMPRESA:', "C5"),
                 "A21": ("D21", "RIESGOS INHERENTES A LA ACTIVIDAD REALIZADA", "")}
        merges = source.find(Q("mergeCells"))
        for start, (end, label, reference) in spans.items():
            cell = source.find(".//" + Q("c") + "[@r='" + start + "']")
            formula = cell.find(Q("f")) if cell is not None else None
            expression = (formula.text or "").upper().replace("$", "") if formula is not None else cell_text(cell, strings).upper() if cell is not None else ""
            if label not in expression or reference and "'DATOS CONTRATO'!" + reference not in expression:
                continue
            target_ref = start + ":" + end
            row_number = re.search(r"\d+", start).group()
            covered = [chr(column) + row_number for column in range(ord(start[0]) + 1, ord(end[0]) + 1)]
            if any((other := source.find(".//" + Q("c") + "[@r='" + ref + "']")) is not None
                   and (other.find(Q("f")) is not None or cell_text(other, strings).strip()) for ref in covered):
                raise LayoutError("No se puede ampliar el campo IRL " + start + ": hay contenido adyacente")
            existing = [node.get("ref") for node in source.findall(".//" + Q("mergeCell"))]
            if target_ref not in existing:
                for ref in existing:
                    match = re.fullmatch(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", ref)
                    if (match and int(match[2]) <= int(row_number) <= int(match[4])
                            and match[1] <= end[0] and match[3] >= start[0]):
                        raise LayoutError("La combinación del campo IRL requiere revisión")
                if merges is None:
                    merges = ET.SubElement(source, Q("mergeCells"))
                ET.SubElement(merges, Q("mergeCell"), {"ref": target_ref})
                merges.set("count", str(len(merges)))
        if measure_formulas:
            _measure_formula_values(raw, source, "IRL")
        styles = ET.fromstring(z.read("xl/styles.xml"))
        _irl_readable_geometry(source, styles, strings)
        front = deepcopy(source)
        irl_letter_profile(front)
        front_ranges = _irl_page_ranges(front, 4, 38, (2, 3))
        area.text = "'" + name.replace("'", "''") + "'!$A$1:$D$" + str(front_ranges[0][1])
        changes = {source_path: xml(front)}
        print_names: list[str] = []
        max_id = max(int(sheet.get("sheetId")) for sheet in sheets)
        rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
        type_ns = "http://schemas.openxmlformats.org/package/2006/content-types"
        source_rels = (posixpath.dirname(source_path) + "/_rels/" +
                       posixpath.basename(source_path) + ".rels")

        def add_page(sheet_root: ET.Element, first: int, last: int, number: int,
                     title_rows: tuple[int, int] | None = None) -> None:
            index = len(print_names) + 1
            page_name = "IRL impresión " + str(index)
            path = "xl/worksheets/galant_irl_print_" + str(index) + ".xml"
            # Only the cells on this physical page need recalculation. Keeping
            # nine complete copies of the 214-row sheet made the first PDF
            # slower and needlessly repeated hidden formulas.
            kept = set(range(first, last + 1))
            if title_rows is not None:
                kept.update(range(title_rows[0], title_rows[1] + 1))
            sheet_data = sheet_root.find(Q("sheetData"))
            for row in list(sheet_data):
                if int(row.get("r", "0")) not in kept:
                    sheet_data.remove(row)
            merges = sheet_root.find(Q("mergeCells"))
            if merges is not None:
                for merged in list(merges):
                    match = re.fullmatch(r"[A-Z]+(\d+):[A-Z]+(\d+)", merged.get("ref", ""))
                    if match and not all(row in kept for row in range(int(match[1]), int(match[2]) + 1)):
                        merges.remove(merged)
                merges.set("count", str(len(merges)))
            irl_letter_profile(sheet_root)
            changes[path] = xml(sheet_root)
            if source_rels in z.namelist():
                changes["xl/worksheets/_rels/galant_irl_print_" + str(index) + ".xml.rels"] = z.read(source_rels)
            rid = "rIdGalantIrlPrint" + str(index)
            ET.SubElement(sheets, Q("sheet"), {
                "name": page_name, "sheetId": str(max_id + index),
                "state": "visible", "{" + R + "}id": rid,
            })
            ET.SubElement(rels, "{" + rel_ns + "}Relationship", {
                "Id": rid, "Type": R + "/worksheet",
                "Target": "worksheets/galant_irl_print_" + str(index) + ".xml",
            })
            ET.SubElement(types, "{" + type_ns + "}Override", {
                "PartName": "/" + path,
                "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
            })
            ET.SubElement(definitions, Q("definedName"), {
                "name": "_xlnm.Print_Area",
                "localSheetId": str(len(files) + len(print_names)),
            }).text = "'" + page_name + "'!$A$" + str(first) + ":$D$" + str(last)
            if title_rows is not None:
                ET.SubElement(definitions, Q("definedName"), {
                    "name": "_xlnm.Print_Titles",
                    "localSheetId": str(len(files) + len(print_names)),
                }).text = ("'" + page_name + "'!$" + str(title_rows[0]) +
                          ":$" + str(title_rows[1]))
            print_names.append(page_name)

        for first, last in front_ranges[1:]:
            page = deepcopy(front)
            set_text(page, "D3", "Página: " + str(len(print_names) + 2))
            add_page(page, first, last, len(print_names) + 2, (2, 3))

        # Measure each risk using the actual source text before selecting a page.
        pending = list(records)
        while pending:
            chosen = []
            for count in range(1, min(len(rows), len(pending)) + 1):
                page = deepcopy(source)
                part = pending[:count]
                put_irl_risks(page, part, rows)
                values = {dest + str(row): str(record["values"].get(src, ""))
                          for row, record in zip(rows, part) for dest, src in zip("ABCD", "CDEF")}
                _irl_readable_geometry(page, styles, strings, values)
                ranges = _irl_page_ranges(page, 41, rows[count - 1], (39, 40))
                if len(ranges) > 1:
                    break
                chosen = part
                selected_page = page
            if not chosen:
                raise LayoutError("Una actividad IRL no cabe íntegra en una página legible")
            page_number = len(print_names) + 2
            set_text(selected_page, "D40", "Página: " + str(page_number))
            if len(pending) != len(records):
                set_text(selected_page, "A42", "2 - RIESGOS Y MEDIDAS PREVENTIVAS · CONTINUACIÓN")
            add_page(selected_page, 39, rows[len(chosen) - 1], page_number)
            pending = pending[len(chosen):]

        for first, last, header in ((71, 99, (71, 72)), (100, 135, (100, 101)),
                                     (136, 167, (136, 137)), (168, 214, (168, 169))):
            ranges = _irl_page_ranges(source, header[1] + 1, last, header,
                                      (200, 214) if first == 168 else None)
            for index, (start, end) in enumerate(ranges):
                page = deepcopy(source)
                page_number = len(print_names) + 2
                set_text(page, "D" + str(header[1]), "Página: " + str(page_number))
                add_page(page, first if index == 0 else start, end, page_number,
                         header if index else None)

        changes.update({"xl/workbook.xml": xml(book),
                        "xl/styles.xml": xml(styles),
                        "xl/_rels/workbook.xml.rels": xml(rels),
                        "[Content_Types].xml": xml(types)})
        return pack(z, changes), print_names


def _matrix_text_matches(rendered: str, source: str) -> bool:
    # Calc can omit line separators in cached formula strings while preserving
    # them in the source cell. Only allow this exact transformation. In
    # particular, removing a normal space or changing a bullet is not allowed.
    if " ".join(rendered.split()) == " ".join(source.split()):
        return True
    return ("\n" in source or "\r" in source) and rendered == source.replace("\r", "").replace("\n", "")


def validate_matrix_results(calculated: bytes, role: str, code: str, continuations: list[str]) -> None:
    if code not in {"irl", "pts", "pts_receipt"}: return
    kind = "IRL" if code == "irl" else "PTS"; records = matrix_records(calculated, role, kind)
    first = records
    # PTS is one logical record. Repeated keys must resolve to identical content.
    if kind == "PTS": first = first[:1]
    columns = list("CDEF") if kind == "IRL" else [chr(i) for i in range(ord("D"), ord("T") + 1)]
    expected = [[r['values'].get(c, '') for c in columns] for r in first]
    missing = [r['row'] for r, values in zip(first, expected) if any(not str(v).strip() for v in values)]
    if missing:
        raise LayoutError('Matriz '+kind+' pendiente para '+role+': faltan antecedentes preventivos en filas '+', '.join(map(str,missing)))
    if kind == "PTS" and len(records) > 1:
        with ZipFile(io.BytesIO(calculated)) as z:
            files = sheet_files(z)
            matrix = ET.fromstring(z.read(files[resolve_sheet(files, "MATRIZ PTS")]))
            for duplicate in records[1:]:
                for col, original in zip(columns, expected[0]):
                    value = duplicate["values"].get(col, "")
                    if " ".join(value.split()) == " ".join(original.split()):
                        continue
                    # Calc strips line breaks from cached direct references (e.g.
                    # Gásfiter F9 = F3). No such exception for independent data.
                    address = col + str(duplicate["row"])
                    cell = matrix.find(".//" + Q("c") + "[@r='" + address + "']")
                    formula = cell.findtext(Q("f"), "") if cell is not None else ""
                    if (formula.replace("$", "").strip().upper() != col + str(first[0]["row"])
                            or not _matrix_text_matches(value, original)):
                        raise LayoutError("La clave del cargo tiene matrices duplicadas con contenido diferente; revisión obligatoria")
    if code == "pts_receipt": return
    with ZipFile(io.BytesIO(calculated)) as z:
        files = sheet_files(z); strings = shared_strings(z)
        if code == "pts":
            root = ET.fromstring(z.read(files[resolve_sheet(files, "PTS.")]))
            for coordinate, value in zip(PTS_CELLS, expected[0]):
                c = root.find(".//" + Q("c") + "[@r='" + coordinate + "']")
                if c is None or not _matrix_text_matches(cell_text(c, strings), value):
                    raise LayoutError("El PTS no coincide con la matriz Excel en " + coordinate)
        else:
            names = [resolve_sheet(files, "IRL"), *continuations]
            original_root = ET.fromstring(z.read(files[names[0]]))
            print_rows, actual_template = irl_risk_print_rows(original_root)
            for i, values in enumerate(expected):
                if i // 12 >= len(names):
                    raise LayoutError("Faltan páginas Excel para los riesgos del cargo")
                root = ET.fromstring(z.read(files[names[i // 12]]))
                row = print_rows[i % 12]
                for col, value in zip("ABCD", values):
                    cell = root.find(".//" + Q("c") + "[@r='" + col + str(row) + "']")
                    if cell is None or not _matrix_text_matches(cell_text(cell, strings), value):
                        raise LayoutError(
                            "El IRL no coincide con la matriz exacta del cargo: " +
                            names[i // 12] + "!" + col + str(row)
                        )
            if actual_template:
                for j, name in enumerate(names[1:], 1):
                    count = max(0, min(12, len(expected) - 12 * j))
                    root = ET.fromstring(z.read(files[name]))
                    for row in print_rows[count:]:
                        for col in "ABCD":
                            cell = root.find(".//" + Q("c") + "[@r='" + col + str(row) + "']")
                            if cell is not None and cell_text(cell, strings).strip():
                                raise LayoutError(
                                    "El IRL contiene datos residuales en una página de continuación: " +
                                    name + "!" + col + str(row)
                                )


def run_calc(raw: bytes, folder: Path, timeout: int = 120) -> bytes:
    from .config import settings
    if settings().javiera_calc_url:
        return base64.b64decode(warm_convert(raw, [])['calculated'], validate=True)
    binary = shutil.which("libreoffice") or shutil.which("soffice")
    if not binary: raise LayoutError("Instala LibreOffice Calc para recalcular el Excel")
    # Calc can otherwise trust pre-existing Excel cache values even after inputs
    # changed. Removing every formula cache forces import-time calculation.
    raw = edit_workbook(raw, "Datos Contrato", [])
    source = folder / "source.xlsx"; source.write_bytes(raw); source.chmod(0o600)
    out = folder / "calculated"; out.mkdir()
    command = [binary, "-env:UserInstallation=" + (folder / "profile").as_uri(),
               "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(out), str(source)]
    try:
        p = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise LayoutError("El recálculo Excel superó el tiempo permitido") from None
    target = out / "source.xlsx"
    if p.returncode or not target.is_file(): raise LayoutError("Calc no pudo recalcular el libro Excel")
    return target.read_bytes()


def warm_convert(raw: bytes, sheets: list[str]) -> dict:
    from .config import settings
    config = settings()
    if len(config.javiera_calc_secret) < 32: raise LayoutError("Configura el secreto del motor Calc privado")
    endpoint = urlsplit(config.javiera_calc_url)
    if endpoint.scheme not in {'http','https'} or endpoint.username or endpoint.password:
        raise LayoutError('La dirección del motor Calc privado no es válida')
    internal = endpoint.hostname in {'javiera-calc','localhost','127.0.0.1','::1'}
    if not internal and endpoint.scheme != 'https':raise LayoutError('Utiliza el motor privado de Docker o una dirección HTTPS')
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    # Only loopback and our internal Docker service bypass HTTP proxy routing.
    # Remote HTTPS keeps the environment's proxy and certificate verification.
    opener = build_opener(ProxyHandler({}) if internal else ProxyHandler(),NoRedirect())
    request = Request(config.javiera_calc_url.rstrip('/') + '/convert', method='POST',
        data=json.dumps({'xlsx': base64.b64encode(raw).decode(), 'sheets': sheets}).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + config.javiera_calc_secret})
    try:
        with opener.open(request, timeout=195) as response:
            result = json.loads(response.read(45 * 1024 * 1024))
        if 'calculated' not in result or sheets and 'pdf' not in result: raise ValueError()
        return result
    except (URLError, ValueError, TimeoutError, OSError):
        raise LayoutError("El motor Calc privado no pudo completar la conversión; revisa su disponibilidad") from None


def validate_calculated(raw: bytes, selected: str | list[str]) -> dict:
    """Trace actual cell dependencies; unrelated control-sheet warnings do not block a document."""
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        selected = [resolve_sheet(files,name) for name in ([selected] if isinstance(selected,str) else selected)]
        strings = shared_strings(z)
        cells = {name: {c.get("r"): c for c in ET.fromstring(z.read(path)).findall(".//" + Q("c"))}
                 for name, path in files.items()}
        def point(ref):
            match = re.fullmatch(r"([A-Z]+)(\d+)", ref.replace("$", ""))
            col = 0
            for letter in match.group(1): col = col * 26 + ord(letter) - 64
            return col, int(match.group(2))
        def references(name, first, last):
            if name not in cells: return []
            if last is None: return [(name, first.replace("$", ""))]
            a, b = point(first), point(last)
            return [(name, ref) for ref in cells[name] if
                    a[0] <= point(ref)[0] <= b[0] and a[1] <= point(ref)[1] <= b[1]]
        qualified = re.compile(r"(?:'([^']+)'|([A-Za-z_][A-Za-z_0-9]*))!(\$?[A-Z]{1,3}\$?\d+)(?::(\$?[A-Z]{1,3}\$?\d+))?")
        local = re.compile(r"(?<![A-Za-z_0-9.])([A-Z]{1,3}\$?\d+)(?::(\$?[A-Z]{1,3}\$?\d+))?(?![A-Za-z_0-9.(])")
        queue = [(name, ref) for name in selected for ref in cells[name]]; visited = set(); errors = []; formulas = 0
        while queue:
            name, ref = queue.pop()
            if (name, ref) in visited: continue
            visited.add((name, ref)); cell = cells.get(name, {}).get(ref)
            if cell is None: continue
            formula = cell.find(Q("f")); value = cell.find(Q("v")); text = cell_text(cell, strings)
            if cell.get("t") == "e" or text in ERRORS: errors.append(name + "!" + ref + ": " + text)
            if formula is None: continue
            formulas += 1
            if value is None: errors.append(name + "!" + ref + ": fórmula sin recalcular")
            expression = re.sub(r'"(?:[^"]|"")*"', '""', formula.text or "")
            for match in qualified.finditer(expression):
                queue.extend(references(match.group(1) or match.group(2), match.group(3), match.group(4)))
            expression = qualified.sub("", expression)
            for match in local.finditer(expression): queue.extend(references(name, match.group(1), match.group(2)))
        if errors: raise LayoutError("Errores Excel: " + "; ".join(errors[:12]))
        return {"sheets_calculated": sorted({name for name, _ in visited}), "formulas_checked": formulas, "errors": []}


def repair_missing_print_areas(raw: bytes, selected: list[str]) -> tuple[bytes, list[dict]]:
    """Bounded, non-destructive repair on disposable OOXML only.

    Include every stored cell (even styled blanks), every merged endpoint,
    and the declared dimension. Do not guess drawing, object, or comment
    geometry. Do not change an existing print area, page style, or master.
    """
    def point(value):
        match = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9]\d*)", value or "")
        if not match:
            raise ValueError("Invalid coordinate")
        column = 0
        for letter in match[1]:
            column = 26 * column + ord(letter) - 64
        row = int(match[2])
        if not 1 <= column <= 16384 or not 1 <= row <= 1048576:
            raise ValueError("Coordinate outside worksheet")
        return column, row

    def address(column, row):
        letters = ""
        while column:
            column, rest = divmod(column - 1, 26)
            letters = chr(65 + rest) + letters
        return "$" + letters + "$" + str(row)

    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        book = ET.fromstring(z.read("xl/workbook.xml"))
        definitions = book.find(Q("definedNames"))
        repairs = []
        for requested in selected:
            name = resolve_sheet(files, requested)
            index = str(list(files).index(name))
            existing = [] if definitions is None else [
                node for node in definitions.findall(Q("definedName"))
                if node.get("name") == "_xlnm.Print_Area" and node.get("localSheetId") == index
            ]
            if existing:
                continue  # even ambiguous definitions require explicit human review
            root = ET.fromstring(z.read(files[name]))
            if any(root.find(Q(kind)) is not None for kind in (
                "drawing", "legacyDrawing", "legacyDrawingHF", "oleObjects", "controls",
                "picture", "extLst", "tableParts"
            )):
                continue
            if any(node.get("comment") for node in root.findall(".//" + Q("c"))):
                continue
            coordinates = [cell.get("r") for cell in root.findall(".//" + Q("c"))]
            if not coordinates:
                continue
            ranges = [node.get("ref") for node in root.findall(".//" + Q("mergeCell"))]
            dimension = root.find(Q("dimension"))
            if dimension is not None:
                ranges.append(dimension.get("ref"))
            try:
                points = [point(value) for value in coordinates]
                for area in ranges:
                    points.extend(point(value) for value in (area or "").split(":"))
            except ValueError:
                continue
            last_col = max(col for col, _ in points)
            last_row = max(row for _, row in points)
            # Never replace an accidental whole-sheet range by a huge print job.
            if last_col > 64 or last_row > 2000 or last_col * last_row > 50000:
                continue
            if definitions is None:
                definitions = ET.Element(Q("definedNames"))
                calc = book.find(Q("calcPr"))
                if calc is not None:
                    book.insert(list(book).index(calc), definitions)
                else:
                    book.append(definitions)
            area = "$A$1:" + address(last_col, last_row)
            node = ET.SubElement(definitions, Q("definedName"), {
                "name": "_xlnm.Print_Area", "localSheetId": index})
            node.text = "'" + name.replace("'", "''") + "'!" + area
            repairs.append({"sheet": name, "area": area, "method": "all_cells_and_merges",
                            "requires_visual_review": True})
        return (pack(z, {"xl/workbook.xml": xml(book)}), repairs) if repairs else (raw, [])


def print_scope_review(raw: bytes, selected: list[str]) -> list[dict]:
    """Report explicit source settings; never infer an approved print area."""
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        book = ET.fromstring(z.read("xl/workbook.xml"))
        definitions = book.findall(".//" + Q("definedName"))
        result = []
        for requested in selected:
            name = resolve_sheet(files, requested)
            root = ET.fromstring(z.read(files[name]))
            index = list(files).index(name)
            areas = [node.text for node in definitions if node.get("name") == "_xlnm.Print_Area"
                     and node.get("localSheetId") == str(index) and node.text and node.text.strip()]
            setup = root.find(Q("pageSetup"))
            margins = root.find(Q("pageMargins"))
            result.append({"sheet": name, "explicit_area": bool(areas), "areas": areas,
                           "paper_code": setup.get("paperSize") if setup is not None else None,
                           "orientation": setup.get("orientation") if setup is not None else None,
                           "explicit_margins": margins is not None,
                           "manual_breaks": len(root.findall(".//" + Q("brk")))})
        return result


def select_print_sheet(raw: bytes, selected: str | list[str]) -> bytes:
    """Formula calculation already happened. Only sheet visibility/print scope changes.

    Dependencies remain in the workbook; there is no formula-to-text conversion.
    Calc PDF export honors hidden sheets (verified by the integration test).
    """
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        names = {resolve_sheet(files, n) for n in ([selected] if isinstance(selected, str) else selected)}
        book = ET.fromstring(z.read("xl/workbook.xml")); index = 0; indices = set()
        for i, sheet in enumerate(book.findall(".//" + Q("sheet"))):
            sheet.set("state", "visible" if sheet.get("name") in names else "hidden")
            if sheet.get("name") in names:
                if not indices: index = i
                indices.add(str(i))
        for view in book.findall(".//" + Q("workbookView")):
            view.set("activeTab", str(index)); view.set("firstSheet", str(index))
        # Remove only other print areas so conversion cannot include helper sheets.
        defined = book.find(Q("definedNames"))
        if defined is not None:
            for node in list(defined):
                if node.get("name") == "_xlnm.Print_Area" and node.get("localSheetId") not in indices:
                    defined.remove(node)
        return pack(z, {"xl/workbook.xml": xml(book)})


_CALC_RANGE = re.compile(
    r"(?:\$?[A-Z]{1,3}\$?[1-9]\d*(?::\$?[A-Z]{1,3}\$?[1-9]\d*)?"
    r"|\$?[A-Z]{1,3}:\$?[A-Z]{1,3}|\$?[1-9]\d*:\$?[1-9]\d*)", re.I)
_SCOPED_FUNCTIONS = set("""
    ABS AND AVERAGE CHAR CHOOSE CLEAN COLUMN COLUMNS CONCAT CONCATENATE COUNT COUNTA
    COUNTIF COUNTIFS DATE DATEVALUE DAY EXACT FIND HLOOKUP IF IFERROR IFNA INDEX INT
    ISBLANK ISERROR ISNA ISNUMBER ISTEXT LEFT LEN LOOKUP LOWER MATCH MAX MID MIN MOD
    MONTH NOT OR REPLACE REPT RIGHT ROUND ROUNDDOWN ROUNDUP ROW ROWS SEARCH SUBSTITUTE
    SUM SUMIF SUMIFS SUMPRODUCT TEXT TEXTJOIN TRIM UPPER VALUE VLOOKUP XLOOKUP YEAR
""".split())


def scope_calculation(raw: bytes, selected: list[str]) -> tuple[bytes, int | None]:
    """Blank unrelated sheets in a disposable copy when dependencies are explicit.

    Keep sheet indices, names, and all retained OOXML parts intact. A workbook
    with ambiguous references or other data sources keeps its full calculation.
    """
    from openpyxl.formula.tokenizer import Tokenizer, TokenizerError

    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        if any(p.startswith(("xl/charts/", "xl/pivot", "xl/externalLinks/", "xl/queryTables/"))
               or p in {"xl/connections.xml", "xl/vbaProject.bin"}
               for p in z.namelist()):
            return raw, None
        for part in z.namelist():
            if part.startswith("xl/drawings/") and part.endswith(".xml"):
                drawing = ET.fromstring(z.read(part))
                if any(n.tag.rsplit("}", 1)[-1] in {"sp", "cxnSp", "graphicFrame", "contentPart"}
                       for n in drawing.iter()):
                    return raw, None
        book = ET.fromstring(z.read("xl/workbook.xml"))
        if any(n.get("name") not in {"_xlnm.Print_Area", "_xlnm.Print_Titles"}
               for n in book.findall(".//" + Q("definedName"))):
            return raw, None
        names = {name.casefold(): name for name in files}
        needed = {resolve_sheet(files, name) for name in selected}
        pending = list(needed)
        formula_tags = {Q("f"), Q("formula"), Q("formula1"), Q("formula2")}
        while pending and len(needed) < len(files):
            name = pending.pop()
            root = ET.fromstring(z.read(files[name]))
            if any(root.find(Q(tag)) is not None for tag in
                   ("extLst", "legacyDrawing", "oleObjects", "controls", "tableParts")):
                return raw, None
            for node in root.iter():
                if node.tag not in formula_tags:
                    continue
                if node.get("t") == "dataTable":
                    return raw, None
                if not node.text:
                    continue
                try:
                    tokens = Tokenizer("=" + node.text.lstrip("=")).items
                except (TokenizerError, IndexError, ValueError):
                    return raw, None
                for token in tokens:
                    if token.type == "FUNC" and token.subtype == "OPEN":
                        if token.value[:-1].upper().removeprefix("_XLFN.") not in _SCOPED_FUNCTIONS:
                            return raw, None
                    if token.type != "OPERAND" or token.subtype != "RANGE":
                        continue
                    qualifier, sep, address = token.value.rpartition("!")
                    if not _CALC_RANGE.fullmatch(address):
                        return raw, None
                    if sep:
                        qualifier = qualifier.removeprefix("'").removesuffix("'").replace("''", "'")
                        target = names.get(qualifier.casefold())
                        if target is None:
                            return raw, None
                        if target not in needed:
                            needed.add(target)
                            pending.append(target)
        if len(needed) == len(files):
            return raw, None
        empty = ET.Element(Q("worksheet"))
        ET.SubElement(empty, Q("sheetData"))
        blank = xml(empty)
        changes = {path: blank for name, path in files.items() if name not in needed}
        chain = "xl/calcChain.xml"
        if chain not in z.namelist():
            return pack(z, changes), len(needed)
        # Calc rebuilds the optional chain; the original mentions cells on
        # sheets now empty in this copy.
        for part, attr, suffix in (
            ("xl/_rels/workbook.xml.rels", "Type", "/calcChain"),
            ("[Content_Types].xml", "PartName", "/" + chain),
        ):
            manifest = ET.fromstring(z.read(part))
            for entry in list(manifest):
                if entry.get(attr, "").endswith(suffix):
                    manifest.remove(entry)
            changes[part] = xml(manifest)
        return pack(z, changes, omit=frozenset({chain})), len(needed)


def convert_pdf(raw: bytes, sheet: str, *, preview: bool = False,
                extra_sheets: list[str] | None = None,
                matrix_sheets: list[str] | None = None,
                role: str = "", code: str = "") -> tuple[bytes, dict]:
    started = time.perf_counter()
    if not CONVERSIONS.acquire(timeout=15): raise LayoutError("El motor está ocupado; vuelve a intentarlo")
    try:
        with tempfile.TemporaryDirectory(prefix="galant20-") as tmp:
            from .config import settings
            folder = Path(tmp)
            selected_sheets = [sheet, *(extra_sheets or [])]
            validation_sheets = {"irl": ["MATRIZ IRL"], "pts": ["MATRIZ PTS"],
                                 "pts_receipt": ["MATRIZ PTS"]}.get(code, [])
            raw, scoped_sheets = scope_calculation(
                raw, selected_sheets + validation_sheets + (matrix_sheets or [])
            )
            if settings().javiera_calc_url:
                result = warm_convert(raw, selected_sheets); calculated = base64.b64decode(result['calculated'], validate=True)
                validation = validate_calculated(calculated, selected_sheets)
                pdf = base64.b64decode(result['pdf'], validate=True)
            else:
                calculated = run_calc(raw, folder)
                validation = validate_calculated(calculated, selected_sheets)
                scoped = select_print_sheet(calculated, selected_sheets)
                source = folder / "document.xlsx"; source.write_bytes(scoped)
                binary = shutil.which("libreoffice") or shutil.which("soffice")
                try:
                    p = subprocess.run([binary, "-env:UserInstallation=" + (folder / "profile").as_uri(),
                        "--headless", "--convert-to", "pdf:calc_pdf_Export", "--outdir", str(folder), str(source)],
                        capture_output=True, timeout=120, check=False)
                except subprocess.TimeoutExpired:
                    raise LayoutError("La conversión PDF superó el tiempo permitido") from None
                pdf_path = folder / "document.pdf"
                if p.returncode or not pdf_path.is_file(): raise LayoutError("No se pudo convertir la hoja seleccionada")
                pdf = pdf_path.read_bytes()
            validate_matrix_results(calculated, role, code,
                                    matrix_sheets if matrix_sheets is not None else (extra_sheets or []))
            validation['continuation_sheets'] = matrix_sheets if matrix_sheets is not None else (extra_sheets or [])
            validation['print_sheets'] = selected_sheets
            validation['matrix_verified'] = code in {'irl', 'pts', 'pts_receipt'}
            validation["calculation_scope_sheets"] = scoped_sheets
            with fitz.open(stream=pdf, filetype="pdf") as doc:
                if not 1 <= len(doc) <= 120: raise LayoutError("Cantidad de páginas fuera del límite")
                empty = [i + 1 for i, page in enumerate(doc) if not page.get_text().strip() and not page.get_images()]
                if empty: raise LayoutError("Páginas sin contenido: " + str(empty))
                # Reject content extending outside the original paper; never normalize to A4.
                clipped = []
                for i, page in enumerate(doc):
                    for b in page.get_text("blocks"):
                        if b[0] < -1 or b[1] < -1 or b[2] > page.rect.width + 1 or b[3] > page.rect.height + 1:
                            clipped.append(i + 1)
                if clipped: raise LayoutError("Contenido recortado en páginas " + str(sorted(set(clipped))))
                if code == 'irl':
                    normalize = lambda value: re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',value).casefold())
                    printed_content = normalize(' '.join(page.get_text() for page in doc)); checked = 0
                    irl_records = matrix_records(calculated,role,'IRL')
                    for record in irl_records:
                        for column in 'CDEF':
                            value = record['values'].get(column,'')
                            if value and normalize(value) not in printed_content:
                                raise LayoutError('El PDF no reproduce íntegro el contenido preventivo de la matriz en '+column+str(record['row']))
                            checked += 1
                    validation['printed_matrix_fields'] = checked
                    if any(name.startswith('IRL impresión ') for name in selected_sheets):
                        page_texts = [page.get_text() for page in doc]
                        for number, page_text in enumerate(page_texts, 1):
                            labels = re.findall(r'Página:\s*(\d+)', page_text)
                            if labels != [str(number)] or len(re.findall(r'DEPARTAMENTO\s+DE', page_text)) != 1:
                                raise LayoutError('Encabezado o número de página IRL duplicado o fuera de orden en página '+str(number))
                        last_activity = normalize(irl_records[-1]['values']['C'])
                        risk_pages = [index for index, value in enumerate(page_texts)
                                      if last_activity in normalize(value)]
                        substance_pages = [index for index, value in enumerate(page_texts)
                                           if 'CARACTERÍSTICAS DE PRODUCTOS Y SUSTANCIAS' in value]
                        if (len(risk_pages) != 1 or len(substance_pages) != 1 or
                                risk_pages[0] >= substance_pages[0] or
                                'FIRMA TRABAJADOR' not in page_texts[-1]):
                            raise LayoutError('El orden de riesgos, sustancias y firmas del IRL no es válido')
                if code == 'pts':
                    normalize = lambda value: re.sub(
                        r'[\W_]+', '', unicodedata.normalize('NFKC', value).casefold()
                    )
                    printed_content = normalize(' '.join(page.get_text() for page in doc))
                    pts_records = matrix_records(calculated, role, 'PTS')
                    checked = 0
                    for column in 'DEFGHIJKLMNOPQRST':
                        value = pts_records[0]['values'].get(column, '')
                        if value and normalize(value) not in printed_content:
                            raise LayoutError(
                                'El PDF PTS no reproduce íntegra la sección ' +
                                column + str(pts_records[0]['row']) +
                                ' de la matriz del cargo ' + role
                            )
                        checked += 1
                    validation['printed_matrix_fields'] = checked
                if preview:
                    for page in doc:
                        page.insert_text((12, 12), "BORRADOR - SIN FIRMA - REQUIERE REVISION", fontsize=7, color=(0.65, 0.15, 0.1))
                    pdf = doc.tobytes(garbage=4, deflate=True)
                if code == "irl":
                    verify_irl_print_layout(pdf)
                validation.update({"pages": len(doc), "page_sizes": [[round(p.rect.width, 2), round(p.rect.height, 2)] for p in doc],
                    "images": sum(len(p.get_images()) for p in doc), "engine": "LibreOffice Calc",
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)})
            return pdf, validation
    finally:
        CONVERSIONS.release()


def reviewed_irl_date_header(raw: bytes) -> bool:
    """Recognize the reviewed A9 formula without assuming other layouts match."""
    with ZipFile(io.BytesIO(raw)) as z:
        files = sheet_files(z)
        name = resolve_sheet(files, "IRL")
        root = ET.fromstring(z.read(files[name]))
        cell = root.find(".//" + Q("c") + "[@r='A9']")
        formula = cell.find(Q("f")) if cell is not None else None
        expression = (formula.text or "").upper().replace("$", "") if formula is not None else ""
        return all(token in expression for token in ('"FECHA:', "DAY(", "MONTH(", "YEAR(", "'DATOS CONTRATO'!C40"))


def _atomic_cache_write(path: Path, content: bytes) -> None:
    # Process-local locks do not protect against another worker. Unique temp
    # names avoid one worker deleting or truncating another worker's file.
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as writer:
            temp = Path(writer.name)
            writer.write(content)
        temp.chmod(0o600)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def cached_pdf(raw: bytes, code: str, data: dict, org_id: str, cache: Path, preview: bool,
               reference: bytes | None = None, *, dossier_id: str = "",
               template_revision: int = 0) -> tuple[bytes, dict]:
    from .config import settings
    # Los documentos marcados en pantalla cambian el flujo de emisión, pero
    # no alteran el contenido ni las fórmulas del PDF de un mismo documento.
    # Excluir esa preferencia del hash evita recalcular Calc al cambiar la selección.
    printable_data = {k: v for k, v in data.items() if k != "requested_documents"}
    key = digest(json.dumps({"org": org_id, "dossier": dossier_id,
        "template_revision": template_revision, "workbook": digest(raw), "code": code,
        "data": printable_data, "preview": preview, 'reference':digest(reference or raw),
        "engine": IRL_PDF_ENGINE_REVISION if code == "irl" else "calc-v20.9-irl-print-map",
        "quality_revision": QUALITY_REVISION,
        "converter": 'uno' if settings().javiera_calc_url else 'cli'},
        sort_keys=True, ensure_ascii=False).encode())
    with _locks_guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        path = cache / (key + ".pdf"); meta = cache / (key + ".json")
        if path.is_file() and meta.is_file():
            try:
                report = json.loads(meta.read_text()); pdf = path.read_bytes()
                if isinstance(report, dict) and isinstance(report.get("quality"), dict) and report.get("sha256") == digest(pdf) and report["quality"].get("revision") == QUALITY_REVISION:
                    return pdf, {**report, "cache_hit": True}
            except (OSError, ValueError):
                # An incomplete cache is not an issued record; regenerate from source.
                pass
        if preview:
            # A draft is the verified definitive PDF with a visible mark. It
            # does not require another Calc run or a new issue in the database.
            started = time.perf_counter()
            base_pdf, base_report = cached_pdf(
                raw, code, data, org_id, cache, False, reference,
                dossier_id=dossier_id, template_revision=template_revision)
            with fitz.open(stream=base_pdf, filetype="pdf") as document:
                for page in document:
                    page.insert_text((12, 12), "BORRADOR - SIN FIRMA - REQUIERE REVISION",
                                     fontsize=7, color=(0.65, 0.15, 0.1))
                pdf = document.tobytes(garbage=4, deflate=True)
            cache.mkdir(parents=True, exist_ok=True, mode=0o700)
            report = {**base_report, "sha256": digest(pdf), "cache_key": key,
                      "cache_hit": False, "preview_source_sha256": digest(base_pdf),
                      "preview_source_cache_hit": base_report["cache_hit"],
                      "elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
            for target, content in ((path, pdf), (meta, json.dumps(report).encode())):
                _atomic_cache_write(target, content)
            return pdf, report
        source_data = data
        if code in {"irl", "pts", "pts_receipt"}:
            source_role = resolve_workbook_role(
                roles(raw), str(data.get("role") or ""),
                "IRL" if code == "irl" else "PTS",
            )
            source_data = {**data, "role": source_role}
        filled = readable_form_profile(fill_workbook(raw, source_data, code), code)
        continuation_sheets = []
        if code == "pts":
            filled = _fit_pts_sections(filled, source_data.get("role", ""))
        if code == "irl":
            filled, continuation_sheets = irl_continuations(
                filled, source_data.get("role", "")
            )
            filled, print_sheets = irl_print_sections(
                filled, source_data.get("role", ""), continuation_sheets, measure_formulas=True
            )
        else:
            print_sheets = continuation_sheets
        selected_sheets = [DOC_SHEETS[code], *print_sheets]
        repaired, print_repairs = repair_missing_print_areas(filled, selected_sheets)

        def render_verified(workbook_bytes: bytes) -> tuple[bytes, dict]:
            pdf, report = convert_pdf(
                workbook_bytes, DOC_SHEETS[code], preview=preview,
                extra_sheets=print_sheets, matrix_sheets=continuation_sheets,
                role=source_data.get("role", ""), code=code,
            )
            report["quality"] = inspect_pdf(pdf, expected_size=(612.0, 792.0) if code == "irl" and any(name.startswith("IRL impresión ") for name in print_sheets) else None)
            with fitz.open(stream=pdf,filetype='pdf') as document:
                printed = ' '.join(' '.join(page.get_text().casefold().split()) for page in document)
            if 'no emitir:' in printed:raise LayoutError('El Excel solicita antecedentes pendientes; emisión bloqueada')
            employer = ' '.join(get_data(data,'employer.name').casefold().split())
            worker = ' '.join(get_data(data,'worker.name').casefold().split())
            if employer and employer not in printed:raise LayoutError('El PDF no contiene al empleador seleccionado')
            if worker and code not in {'sworn_declaration','pts'} and worker not in printed:
                raise LayoutError('El PDF no contiene al trabajador seleccionado')
            from .javiera_layout_api import source_leaks
            leaks = source_leaks(reference or raw, pdf, data)
            # Specialty words are part of the source matrix for the exact verified
            # role (e.g. carpintería). They are not sample identities in IRL/PTS.
            if code in {'irl','pts'}: leaks = [ref for ref in leaks if ref != 'C14']
            if leaks: raise LayoutError(
                "El PDF conserva datos del ejemplo en Datos Contrato!" +
                ", ".join(leaks) + ". Revisa las fórmulas o los valores fijos de la hoja imprimible.")
            if code == "irl":
                report["quality"]["irl_readability_verified"] = verify_irl_print_layout(pdf)
            if code == "irl" and reviewed_irl_date_header(filled):
                verify_irl_event_date(pdf, get_data(data, "event.date"))
                report["quality"]["irl_event_date_verified"] = True
            return pdf, report

        try:
            pdf, report = render_verified(repaired)
        except LayoutError:
            if not print_repairs:
                raise
            pdf, report = render_verified(filled)
            report["quality"]["warnings"].append(
                "Se descartó el área de impresión inferida porque su PDF no pasó la validación."
            )
            repaired = filled
            print_repairs = []
        scopes = print_scope_review(repaired, selected_sheets)
        report["quality"]["print_scope"] = scopes
        report["quality"]["print_repairs"] = print_repairs
        if print_repairs:
            report["quality"]["warnings"].append("Área de impresión delimitada automáticamente sin recortar celdas; requiere comparación visual con el original.")
        if any(not item["explicit_area"] for item in scopes):
            report["quality"]["warnings"].append("Área de impresión no definida en todas las hojas: el motor infiere el contenido; requiere revisión visual.")
        if any(not item["paper_code"] for item in scopes):
            report["quality"]["warnings"].append("Tamaño de papel no definido en todas las hojas: confirma el formato físico.")
        cache.mkdir(parents=True, exist_ok=True, mode=0o700)
        report.update({"sha256": digest(pdf), "cache_key": key, "cache_hit": False})
        for target, content in ((path, pdf), (meta, json.dumps(report).encode())):
            _atomic_cache_write(target, content)
        return pdf, report
