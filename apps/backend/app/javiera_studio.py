"""Motor A4 compartido por vista previa y emisión directa."""
from __future__ import annotations

from datetime import date
from html import escape, unescape
import re
from itertools import zip_longest
from textwrap import wrap
from unicodedata import normalize
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import fitz
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .javiera_logic import DOCUMENTS, DOCUMENT_BY_CODE, LAYOUT_REQUIRED, field, normalize_cargo, validate_requirements

NATIVE_TITLES = {
    "irl": "Información de riesgos laborales",
    "pts": "Procedimiento de trabajo seguro",
    "pts_receipt": "Recepción del procedimiento de trabajo seguro",
    "ppe_delivery": "Entrega de equipos de protección personal",
    "extension_addendum": "Anexo de prórroga de contrato",
    "induction": "Inducción de contratistas",
}

LABELS = {
    "employer.name": "Razón social", "employer.rut": "RUT de empresa",
    "worker.name": "Nombre del trabajador", "worker.rut": "RUT del trabajador",
    "site.name": "Obra", "role": "Cargo", "employment_type": "Vínculo laboral",
    "contract.start": "Fecha de ingreso", "contract.end": "Fecha de término",
    "contract.new_end": "Nueva fecha de término", "contract.salary": "Sueldo base",
    "contract.hours": "Horas semanales", "contract.transfer_date": "Fecha de traslado",
    "contract.declaration_reason": "Motivo de declaración",
    "event.date": "Fecha del documento o evento", "event.epp_items": "EPP y cantidades",
    "event.pts_version": "Versión del PTS recibido", "event.induction_topics": "Temas reales de inducción",
    "extra.representative_name": "Representante legal", "extra.representative_rut": "RUT del representante",
    "extra.representative_nationality": "Nacionalidad del representante",
    "extra.employer_address": "Domicilio de empresa", "extra.employer_commune": "Comuna de empresa",
    "extra.employer_city": "Ciudad de empresa", "extra.employer_phone": "Teléfono de empresa",
    "extra.employer_email": "Correo de empresa",
    "extra.worker_nationality": "Nacionalidad del trabajador",
    "extra.worker_birthdate": "Fecha de nacimiento", "extra.worker_marital_status": "Estado civil",
    "extra.worker_address": "Domicilio del trabajador", "extra.worker_commune": "Comuna del trabajador",
    "extra.payment_frequency": "Periodicidad de pago", "extra.bank_account": "Datos de pago",
    "extra.afp": "AFP", "extra.health_provider": "Sistema de salud",
    "extra.principal_company": "Empresa mandante", "extra.declaration_period": "Período de declaración",
    "extra.site_address": "Dirección de obra", "extra.specialty": "Especialidad",
    "extra.regulation_version": "Versión del reglamento", "extra.activity": "Actividad específica del PTS",
}
EXTRA = {
    "irl": ["employer.name", "employer.rut"],
    "pts_receipt": ["employer.name", "employer.rut"],
    "labor_contract": ["employment_type", "role"],
    "pts": ["extra.activity", "employer.name", "employer.rut"],
    "internal_rules_receipt": ["extra.regulation_version"],
    "induction": ["event.induction_topics", "employer.rut", "extra.employer_email"],
}
# These are migration candidates, not an assertion that every field is legally mandatory.
SECTIONS = {
    "irl": ["Descripción del puesto y condiciones", "Riesgos identificados y consecuencias",
            "Medidas preventivas y métodos seguros", "Productos, sustancias y fichas de seguridad",
            "Información de emergencia"],
    "pts": ["Objetivo y alcance", "Responsables y requisitos previos", "Secuencia de trabajo",
            "Peligros y controles", "Emergencias y criterios de detención"],
    "ppe_delivery": ["Selección, uso y mantenimiento de EPP"],
    "induction": ["Contenido y antecedentes de la inducción"],
}
MAX_CONTENT = 350_000


class Block(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Seeded identifier survives reordering or changing the visible heading.
    section: str = Field(default="", max_length=220)
    kind: Literal["text", "table"] = "text"
    title: str = Field(default="", max_length=220)
    text: str = Field(default="", max_length=45_000)
    rows: list[list[str]] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def bounded_table(self):
        width = len(self.rows[0]) if self.rows else 0
        if any(len(row) != width or len(row) > 12 or any(len(cell) > 5000 for cell in row)
               for row in self.rows):
            raise ValueError("La tabla debe ser rectangular (máximo 12 columnas y 5.000 caracteres por celda)")
        if (self.kind == "text" and self.rows) or (self.kind == "table" and self.text):
            raise ValueError("Contenido del bloque incompatible con su tipo")
        return self


class ExtraField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^custom\.[a-z0-9_]{1,60}$")
    label: str = Field(min_length=1, max_length=120)
    type: Literal["text", "date", "month", "textarea"] = "text"
    required: bool = True


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=220)
    header: str = Field(default="", max_length=300)
    footer: str = Field(default="", max_length=300)
    values: dict[str, str] = Field(default_factory=dict, max_length=100)
    blocks: list[Block] = Field(default_factory=list, max_length=150)
    extra_fields: list[ExtraField] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def bounded(self):
        if len({f.key for f in self.extra_fields}) != len(self.extra_fields):
            raise ValueError("Los datos personalizados no pueden repetirse")
        if any(len(key) > 100 or len(value) > 20_000 for key, value in self.values.items()):
            raise ValueError("Dato documental demasiado extenso")
        if len(self.model_dump_json().encode()) > MAX_CONTENT:
            raise ValueError("El borrador excede el tamaño permitido")
        return self


def required_fields(code: str) -> list[str]:
    return list(dict.fromkeys([*DOCUMENT_BY_CODE[code][4], *LAYOUT_REQUIRED.get(code, []), *EXTRA.get(code, [])]))


def _date_field(key: str) -> bool:
    return key.endswith((".date", "_date", ".start", ".end", ".new_end", "_birthdate"))


def catalog() -> list[dict]:
    return [{"code": code, "area": area, "title": NATIVE_TITLES.get(code, title),
             "required_sections": SECTIONS.get(code, []),
             "fields": [{"key": key, "label": LABELS.get(key, key),
                         "type": "date" if _date_field(key)
                         else "month" if key == "extra.declaration_period"
                         else "textarea" if key in {"event.epp_items", "event.induction_topics"}
                         else "select" if key == "employment_type" else "text"}
                        for key in required_fields(code)]}
            for code, area, title, _, _ in DOCUMENTS]


def seed_content(code: str, data: dict, source_text: str = "", *, activity: str = "") -> Content:
    values = {}
    for key in required_fields(code):
        value = field(data, key)
        # Preserve scalar values; do not stringify unknown structured data as real evidence.
        values[key] = str(value) if isinstance(value, (str, int, float)) else ""
    if code == "pts":
        values["extra.activity"] = activity.strip()
    blocks = [Block(title=name, section=name) for name in SECTIONS.get(code, ["Contenido del documento"])]
    if source_text:
        # Preserve exact source as text. Native editor does not execute stored markup.
        for start in range(0, len(source_text), 40_000):
            blocks.append(Block(title="Texto histórico para revisión", text=source_text[start:start+40_000]))
    return Content(title=NATIVE_TITLES.get(code, DOCUMENT_BY_CODE[code][2]), values=values, blocks=blocks)


def studio_role(role: str | None) -> str:
    key = normalize_cargo(role)
    return {"ELETRICO": "ELECTRICO", "PAISAJISMO (REVISAR HDS)": "PAISAJISTA",
            "PAISAJISMO": "PAISAJISTA", "HOJALATERIA (ALIAS)": "HOJALATERO",
            "HOJALATERIA": "HOJALATERO"}.get(key, key)


def unresolved_substance_alias(role, row):
    """An alias used to find audit evidence is not a verified HDS linkage.

    Explicit review/alias markers and broad occupation equivalences may contain
    products from a different job. Preserve their source identity for review
    without copying those substance controls into the selected occupation.
    """
    if row.get("kind") != "SUSTANCIAS":
        return False
    original = row.get("source_role") or row.get("cargo", "")
    key = studio_role(role)
    if not key or studio_role(row.get("cargo", "")) != key:
        return False
    source_key = normalize_cargo(original)
    if "REVISAR HDS" in source_key or "(ALIAS)" in source_key:
        return True
    # ELETRICO is the exact spelling of the occupation in both MATRIZ IRL
    # and Base_Datos_Sustancias of the known source, not a different task.
    if source_key == "ELETRICO" and key == "ELECTRICO":
        return False
    return source_key != key


def _references(code, role, source):
    kinds = {"pts": ("PTS",), "irl": ("PERFILES", "PUESTOS", "IRL", "SUSTANCIAS")}.get(code, ())
    key = studio_role(role)
    records, warnings = [], []
    if not key or not kinds:
        return records, []
    for kind in kinds:
        unique = {}
        for row in source.get("matrices", []):
            if row["kind"] != kind or studio_role(row["cargo"]) != key:
                continue
            if unresolved_substance_alias(role, row):
                sheet = row.get("sheet", row.get("source_sheet", "Base_Datos_Sustancias"))
                number = row.get("row", row.get("source_row", "de referencia"))
                original = row.get("source_role") or row["cargo"]
                warnings.append(
                    f"HDS pendiente de validación: no se importó {original} ({sheet}, fila {number}). "
                    "Verifica el vínculo y los productos reales del cargo antes de incorporar esta referencia."
                )
                continue
            # Keep every risk row and its original number, even when text repeats.
            signature = (tuple(row["sections"]), row.get("row") if kind == "IRL" else None)
            unique.setdefault(signature, row)
        if not unique:
            name = {"IRL": "riesgos y medidas", "PTS": "procedimientos", "PERFILES": "perfil",
                    "PUESTOS": "condiciones de trabajo", "SUSTANCIAS": "sustancias y HDS"}[kind]
            warnings.append(f"No hay referencia de {name} para el cargo. Revisa la matriz de origen.")
            continue
        if len(unique) > 1 and kind != "IRL":
            warnings.append(f"{kind} tiene varias referencias distintas. Verifica cuál corresponde.")
        for row in unique.values():
            if any(not str(s or "").strip() for s in row["sections"]):
                warnings.append(f"{kind} tiene datos pendientes en la fila {row.get('row', 'de referencia')}.")
            records.append(row)
    return records, list(dict.fromkeys(warnings))


def reference_warnings(code: str, role: str, source: dict) -> list[str]:
    return _references(code, role, source)[1]


def import_reference(code: str, role: str, source: dict) -> list[Block]:
    """Keep private controls distinct from baseline references and preserve provenance."""
    records, _ = _references(code, role, source)
    result, risks = [], []
    for record in records:
        if record["kind"] == "IRL":
            task, hazard, risk, control = record["sections"]
            risks.append([f"Fila {record.get('row', '')} · {task}", hazard, risk, control])
            continue
        for index, value in enumerate(record["sections"]):
            columns = source.get("columns", {}).get(record["kind"], [])
            label = columns[index].strip() if index < len(columns) else f"Sección {index+1}"
            result.append(Block(title=f"{record['kind']} · {label}"[:220], text=str(value)))
    for start in range(0, len(risks), 199):
        headers = ["Actividad o tarea", "Peligro", "Riesgo", "Medida preventiva"]
        result.append(Block(kind="table", title="Matriz IRL · riesgos y medidas",
                            rows=[headers, *risks[start:start+199]]))
    return result


def _date_errors(code: str, content: Content) -> list[str]:
    errors = []
    formats = {k: "date" for k in required_fields(code) if _date_field(k)}
    if "extra.declaration_period" in required_fields(code):
        formats["extra.declaration_period"] = "month"
    formats.update((f.key, f.type) for f in content.extra_fields if f.type in {"date", "month"})
    for key, kind in formats.items():
        value = content.values.get(key, "").strip()
        if not value:
            continue
        try:
            parsed = date.fromisoformat(value + ("-01" if kind == "month" else ""))
            if parsed.isoformat()[:7 if kind == "month" else 10] != value:
                raise ValueError
        except ValueError:
            errors.append(key + (": fecha inválida" if kind == "date" else ": mes inválido"))
    return errors


def status(code: str, content: Content) -> dict:
    required = required_fields(code)
    values = content.values
    data: dict = {}
    for key in required:
        value = values.get(key, "").strip()
        if "." in key:
            group, name = key.split(".", 1)
            data.setdefault(group, {})[name] = value
        else:
            data[key] = value
    missing, errors = validate_requirements(data, required)
    missing.extend(f.key for f in content.extra_fields if f.required and not values.get(f.key, "").strip())
    for error in _date_errors(code, content):
        if not any(e.startswith(error.partition(":")[0] + ":") for e in errors):
            errors.append(error)
    if code == "labor_contract" and data.get("employment_type") not in {"dependiente", ""}:
        errors.append("employment_type: confirmar vínculo dependiente")
    missing_blocks = [
        i for i, b in enumerate(content.blocks)
        if not (b.text.strip() if b.kind == "text" else any(c.strip() for r in b.rows[1:] for c in r))
    ]
    present = {b.section or b.title.strip() for b in content.blocks}
    missing_sections = [s for s in SECTIONS.get(code, []) if s not in present]
    if missing_sections:
        errors.append("Faltan apartados obligatorios. Agrega " + ", ".join(missing_sections) + ".")
    elif not content.blocks:
        errors.append("Agrega el contenido del documento.")
    return {"missing_fields": missing, "errors": errors, "missing_blocks": missing_blocks,
            "missing_sections": missing_sections,
            "title_missing": not content.title.strip(), "requires_review": False,
            "can_issue": bool(content.title.strip()) and not (missing or errors or missing_blocks or missing_sections)}


PRINT_DETAILS = {
    "induction": ("record", "Registro de inducción", ("site.name", "event.date", "event.induction_topics")),
    "labor_contract": ("labor", "Condiciones del contrato", ("employment_type", "contract.start", "contract.end",
        "contract.hours", "contract.salary", "extra.payment_frequency", "extra.bank_account",
        "extra.afp", "extra.health_provider", "event.date")),
    "transfer_addendum": ("labor", "Destino y fecha del traslado", (
        "site.name", "extra.site_address", "contract.transfer_date", "event.date")),
    "extension_addendum": ("labor", "Vigencia y prórroga", (
        "contract.start", "contract.end", "contract.new_end", "event.date")),
    "sworn_declaration": ("labor", "Alcance de la declaración", ("extra.principal_company", "extra.declaration_period",
        "contract.declaration_reason", "extra.specialty", "extra.site_address", "event.date")),
    "internal_rules_receipt": ("record", "Reglamento recibido", ("extra.regulation_version", "event.date")),
    "ppe_delivery": ("record", "Equipos y cantidades", ("event.epp_items", "event.date")),
    "irl": ("matrix", "Obra y exposición laboral", ("site.name", "role", "event.date")),
    "pts": ("matrix", "Alcance del procedimiento", ("extra.activity", "role", "site.name", "event.date")),
    "pts_receipt": ("record", "Procedimiento recibido", ("event.pts_version", "event.date")),
}
PRINT_COLORS = {
    "labor": ("#284b80", "#edf3fa"),
    "record": ("#07667a", "#eaf4f5"),
    "matrix": ("#076756", "#eaf3ec"),
}

PDF_CSS = """
body {font-family:sans-serif;font-size:10pt;line-height:1.26;color:#24384c;}
h1 {font-size:24pt;line-height:1.1;color:#112d45;margin:2pt 0 9pt;}
h2 {font-size:12pt;color:ACCENT;margin:11pt 0 4pt;page-break-after:avoid;}
p {margin:2pt 0 4pt;overflow-wrap:break-word;}
.area {font-size:9pt;font-weight:bold;color:ACCENT;margin-top:0;}
.header,.table-guide {font-size:9pt;color:#526475;}
.document-header {border-bottom:1pt solid ACCENT;margin-bottom:11pt;padding-bottom:7pt;}
.block-heading {background:TINT;border-left:2pt solid ACCENT;padding:5pt 8pt;}
.document-footer {border-top:0.6pt solid #b4c1cd;margin-top:12pt;padding-top:5pt;font-size:9pt;color:#526475;}
table {border-collapse:collapse;width:100%;margin:4pt 0 8pt;}
td,th {border:0.4pt solid #cfdae0;padding:5pt 6pt;line-height:1.23;vertical-align:top;font-size:9pt;}
th {background:TINT;color:ACCENT;}
.facts th {width:184pt;text-align:left;}
.pairs td {border:0;border-bottom:0.5pt solid #cddbe3;font-size:10pt;padding:4pt 7pt 6pt;}
.pairs b {color:ACCENT;font-size:8pt;}
.subtitle {font-size:10pt;margin:4pt 0 1pt;color:#153e50;font-weight:bold;}
.matrix th {background:TINT;color:ACCENT;text-align:left;}
.stripe td {background:#f2f6f8;}
.missing {color:#982d2d;font-weight:bold;}
"""


def _safe(value: str, width: int = 36) -> str:
    # Story otherwise enlarges the entire table to fit an unbroken token.
    def wrap(match: re.Match) -> str:
        token = match.group()
        if len(token) <= width * 2 and fitz.get_text_length(token, fontname="hebo") <= width * 11:
            return token
        return "\n".join(token[i:i+width] for i in range(0, len(token), width))
    wrapped = re.sub(r"\S{" + str(width+1) + r",}", wrap, value)
    return escape(wrapped).replace("\n", "<br/>")


def _fragments(value: str) -> list[str]:
    # A Story table row cannot straddle pages. Bound its height by breaking
    # long cells into continuation rows, without losing empty lines.
    lines = []
    for line in value.split("\n"):
        lines.extend(wrap(line, width=72, break_on_hyphens=False, replace_whitespace=False) or [""])
    return ["\n".join(lines[i:i+5]) for i in range(0, len(lines), 5)]


def _table_parts(rows: list[list[str]]) -> list[str]:
    # Split wide tables into vertical panels. Row numbers preserve the association
    # even when one panel paginates differently from another.
    cols = len(rows[0]) if rows else 0
    parts = []
    for start in range(0, cols, 4):
        end = min(cols, start+4)
        if cols > 4:
            parts.append(f'<p class="table-guide">Columnas {start+1} a {end} de {cols}</p>')
        parts.append('<table class="matrix">')
        for i, row in enumerate(rows):
            tag = "th" if i == 0 else "td"
            label = ("Fila" if i == 0 else str(i)) if cols > 4 else ""
            first = f"<{tag}>{label}</{tag}>" if label else ""
            fragments = [_fragments(cell) for cell in row[start:end]]
            for cells in zip_longest(*fragments, fillvalue=""):
                parts.append(('<tr class="stripe">' if i % 2 == 0 and i else "<tr>") + first + "".join(
                    f"<{tag}>{_safe(cell, 11)}</{tag}>" for cell in cells
                ) + "</tr>")
        parts.append("</table>")
    return parts


def _glyphs(text: str) -> str:
    # Compare the entire sequence, not only a count of each character: repeated
    # or reordered text is a parity failure. Canonical Unicode and standard font
    # ligatures permit equivalent renderings without equating e.g. ² with 2.
    ligatures = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
    return normalize("NFC", "".join(text.split()).translate(ligatures))


class _PdfParityError(ValueError):
    """Story returned a PDF that differs from the intended textual content."""


def render_draft(code: str, content: Content) -> bytes:
    return render_document(code, content)


def render_document(code: str, content: Content, *, folio: str = "") -> bytes:
    if code == "irl":
        from .javiera_irl_dpr import components, render
        if _date_errors(code, content):
            raise ValueError("Corrige las fechas del IRL antes de imprimir.")
        try:
            components(content)
        except ValueError:
            # Un borrador parcial admite maquetación libre. Nunca emitir esa vista.
            if folio:
                raise
        else:
            return render(content, folio)
    try:
        return _render_draft(code, content, folio=folio, fresh_tables=False)
    except _PdfParityError:
        if not any(block.kind == "table" for block in content.blocks):
            raise
        # Story can silently skip several table rows when a long table starts
        # part-way down a page. Retry ONCE with tables on a fresh page. The
        # exact same parity check still applies; never return a partial PDF.
        return _render_draft(code, content, folio=folio, fresh_tables=True)


def _render_draft(code: str, content: Content, *, folio: str, fresh_tables: bool) -> bytes:
    if _date_errors(code, content):
        raise ValueError("Corrige las fechas y los períodos antes de imprimir.")
    area_name = "Relaciones laborales" if PRINT_DETAILS[code][0] == "labor" else "Prevención de riesgos"
    family, details_title, details_keys = PRINT_DETAILS[code]
    accent, tint = PRINT_COLORS[family]
    parts = ['<div class="document-header"><p class="area">'+_safe(area_name)+'</p>']
    if content.header.strip():
        parts.append('<p class="header">'+_safe(content.header)+'</p>')
    parts.extend(['<h1>'+_safe(content.title or "Documento sin título", 24)+'</h1>', '</div>'])
    fields = {key: LABELS.get(key, key) for key in required_fields(code)}
    groups = [
        (details_title, [(key, fields.pop(key)) for key in details_keys if key in fields]),
        ("Datos de identificación", list(fields.items())),
        ("Datos adicionales", [(f.key, f.label) for f in content.extra_fields]),
    ]
    for index, (heading, entries) in enumerate(groups, 1):
        if not entries:
            continue
        parts.append(f'<h2>{index:02}   /   '+_safe(heading)+'</h2>')
        if index < 3 and all(len(content.values.get(k,"")) < 128 for k,_ in entries):
            parts.append('<table width="100%" class="pairs">')
            # MuPDF shrinks short columns to their text. Nonbreaking
            # spaces give both columns the same minimum width.
            spacer = "&#160;" * 75
            for offset in range(0, len(entries), 2):
                parts.append("<tr>")
                for key, label in entries[offset:offset+2]:
                    value = content.values.get(key, "").strip()
                    printable = _safe(value, 22) if value else '<span class="missing">Pendiente</span>'
                    parts.append('<td><b>'+_safe(label, 22)+'</b><br/>'+printable+'<br/><span style="line-height:0.05">'+spacer+'</span></td>')
                if offset+1 == len(entries):
                    parts.append("<td></td>")
                parts.append("</tr>")
            parts.append("</table>")
            continue
        parts.append('<table class="facts">')
        for key, label in entries:
            value = content.values.get(key, "").strip()
            for fragment in _fragments(value):
                parts.append('<tr><th style="width:170pt;text-align:left">'+(_safe(label, 20).replace(" ", "&#160;") if len(label)<=30 else _safe(label, 20))+"</th><td>"+
                             (_safe(fragment, 27) if value else '<span class="missing">Pendiente</span>')+"</td></tr>")
        parts.append("</table>")
    for position, block in enumerate(content.blocks):
        separate = ((fresh_tables or len(block.rows) > 5) and block.kind == "table"
                    or not position and code == "labor_contract"
                    or code == "irl" and block.section in {"Productos, sustancias y fichas de seguridad", "Información de emergencia"}
                    and any(len(b.rows) > 5 for b in content.blocks))
        page_break = ' style="page-break-before:always"' if separate else ""
        parts.append(f'<h2 class="block-heading"{page_break}>'+_safe(block.title or "Apartado sin título")+"</h2>")
        if block.kind == "text":
            for paragraph in block.text.split("\n"):
                if paragraph.strip():
                    tag = '<p class="subtitle">' if paragraph.endswith(":") else "<p>"
                    parts.append(tag + _safe(paragraph) + "</p>")
            if not block.text.strip():
                parts.append('<p class="missing">Contenido pendiente de revisión.</p>')
        else:
            parts.extend(_table_parts(block.rows))
    if content.footer.strip():
        parts.append('<p class="document-footer">'+_safe(content.footer)+'</p>')
    css = PDF_CSS.replace("ACCENT", accent).replace("TINT", tint)
    story = fitz.Story(html="<html><body>"+"".join(parts)+"</body></html>", user_css=css)
    a4 = fitz.paper_rect("a4")
    area = fitz.Rect(40, 77, a4.width-40, a4.height-60)
    with TemporaryDirectory(prefix="javiera-studio-") as tmp:
        target = Path(tmp)/"draft.pdf"
        writer = fitz.DocumentWriter(str(target))
        try:
            for _ in range(60):
                device = writer.begin_page(a4)
                more, _ = story.place(area)
                story.draw(device)
                writer.end_page()
                if not more:
                    break
            else:
                raise ValueError("El documento excede el límite de 60 páginas; divide su contenido.")
        finally:
            writer.close()
        with fitz.open(target) as pdf:
            # A cropped cell may disappear entirely from get_text("blocks").
            # Verify actual printed content before adding page numbers or notices.
            expected = _glyphs(unescape(re.sub(r"<[^>]*>", "", "".join(parts))))
            actual = _glyphs("".join(page.get_text() for page in pdf))
            if expected != actual:
                raise _PdfParityError("El PDF perdería contenido. Revisa la tabla y los caracteres especiales.")
            ink = tuple(int(accent[i:i+2], 16) / 255 for i in (1, 3, 5))
            last = pdf[-1]
            y = max((b[3] for b in last.get_text("blocks")), default=60) + 60
            if y > a4.height - 74:
                last = pdf.new_page(width=a4.width, height=a4.height)
                last.insert_text((50, 106), "Registro de firmas", fontsize=21, fontname="hebo", color=ink)
                lines = [content.title, *[content.values.get(k, "") for k in
                         ("employer.name", "worker.name", "worker.rut", "site.name", "event.date")]]
                y = 135
                for value in lines:
                    if value and fitz.get_text_length(value, fontsize=11) < 490 and value.isprintable():
                        last.insert_text((50, y), value, fontsize=11, color=ink)
                        y += 20
                y += 100
            y = max(530 if len(pdf)>1 else 610, y)
            labels = (["Firma del representante legal"] if code == "sworn_declaration"
                      else ["Firma de la empresa", "Firma de la persona trabajadora"])
            for x, caption in zip((50, 325), labels):
                last.draw_line((x, y), (x+215, y), color=ink, width=.7)
                last.insert_text((x, y+15), caption, fontsize=9, color=ink)
            for number, page in enumerate(pdf, 1):
                _page_frame(page, code, folio, ink, number, len(pdf), content)
                for b in page.get_text("blocks"):
                    if b[0] < -1 or b[1] < -1 or b[2] > a4.width+1 or b[3] > a4.height+1:
                        raise ValueError("Contenido fuera del área imprimible; revisa las tablas o el texto.")
            return pdf.tobytes(garbage=3, deflate=True)

def _page_frame(page, code, folio, ink, number, total, content):
    navy = (.065, .17, .26)
    muted = (.28, .38, .47)
    white = (1, 1, 1)
    right = page.rect.width - 50

    def aligned(y, text, size, color):
        x = right - fitz.get_text_length(text, fontname="hebo", fontsize=size)
        page.insert_text((x, y), text, fontname="hebo", fontsize=size, color=color)

    # Three rising strokes form the construction mark in the page header.
    for i, height in enumerate((8, 14, 20)):
        x = 50 + 7*i
        page.draw_rect((x, 46-height, x+5, 46), color=None, fill=ink)
    page.insert_text((78, 44), "GALANT", fontname="hebo", fontsize=15, color=navy)
    name = {"labor":"DOCUMENTACIÓN LABORAL", "record":"REGISTRO DE PREVENCIÓN",
            "matrix":"SEGURIDAD Y SALUD EN EL TRABAJO"}[PRINT_DETAILS[code][0]]
    aligned(42, name, 8.5, ink)
    page.draw_line((50, 57), (right, 57), color=(.79, .85, .87), width=.6)
    page.draw_line((50, 57), (133, 57), color=ink, width=2)

    # A continuation starts with four aligned cell borders. Restrict this
    # treatment to the standard risk matrix so custom labels stay untouched.
    columns = ["Actividad o tarea", "Peligro", "Riesgo", "Medida preventiva"]
    if code == "irl" and [b.rows[0] for b in content.blocks if b.kind == "table" and b.rows] == [columns]:
        edges = [d["rect"] for d in page.get_drawings()
                 if 77 <= d["rect"].y0 < 83 and d["rect"].height < 1 and d["rect"].width > 60]
        if len(edges) == 4 and not any(w[1]<95 and w[4]=="Peligro" for w in page.get_text("words")):
            page.draw_rect((50,60,right,77),color=None,fill=ink)
            for edge, title in zip(sorted(edges, key=lambda r:r.x0),columns):
                page.insert_text((edge.x0+5,72),title,fontsize=8,fontname="hebo",color=white)
    y = page.rect.height - 47
    page.draw_line((50, y), (right, y), color=(.76,.82,.85), width=.6)
    short = {"labor_contract":"Contrato", "transfer_addendum":"Traslado", "extension_addendum":"Prórroga",
             "sworn_declaration":"Declaración jurada", "ppe_delivery":"Entrega de EPP",
             "internal_rules_receipt":"Reglamento interno", "induction":"Inducción",
             "pts_receipt":"Recepción de PTS"}.get(code, code.upper())
    label = ("JAVIERA   /   " + short + "   /   Folio " + folio if folio
             else "BORRADOR - NO VALIDADO / NO ACREDITA FIRMA NI ENTREGA")
    page.insert_text((50,y+17),label,fontsize=7.7,color=muted if folio else (.6,.15,.15))
    aligned(y+17, f"Página {number} de {total}", 8.5, ink)
