"""JAVIERA structured draft engine. No workbook, office process or external URL.

This bounded draft path is deliberately independent from definitive issuance:
a complete form does not establish a legal obligation, approval, delivery or signature.
"""
from __future__ import annotations

from datetime import date
from html import escape
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import fitz
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .javiera_logic import DOCUMENTS, DOCUMENT_BY_CODE, LAYOUT_REQUIRED, field, normalize_cargo, validate_requirements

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
    "labor_contract": ["employment_type"],
    "pts": ["extra.activity"],
    "internal_rules_receipt": ["extra.regulation_version"],
    "induction": ["event.induction_topics"],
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


def catalog() -> list[dict]:
    return [{"code": code, "area": area, "title": title,
             "fields": [{"key": key, "label": LABELS.get(key, key),
                         "type": "date" if key.endswith((".date", "_date", ".start", ".end", ".new_end", "_birthdate"))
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
    blocks = [Block(title=name) for name in SECTIONS.get(code, ["Contenido del documento"])]
    if source_text:
        # Preserve exact source as text. Native editor does not execute stored markup.
        for start in range(0, len(source_text), 40_000):
            blocks.append(Block(title="Texto histórico para revisión", text=source_text[start:start+40_000]))
    return Content(title=DOCUMENT_BY_CODE[code][2], values=values, blocks=blocks)


def import_reference(code: str, role: str, source: dict) -> list[Block]:
    """Turn the checked-in reference data into editable sections, never approved controls."""
    kinds = {"pts": {"PTS"}, "irl": {"PERFILES", "PUESTOS", "SUSTANCIAS"}}.get(code, set())
    normalized = normalize_cargo(role)
    if not normalized:
        return []
    rows = [r for r in source.get("matrices", []) if r["kind"] in kinds and normalize_cargo(r["cargo"]) == normalized]
    result = []
    for record in rows:
        for index, value in enumerate(record["sections"]):
            columns = source.get("columns", {}).get(record["kind"], [])
            label = columns[index].strip() if index < len(columns) else f"Sección {index+1}"
            result.append(Block(title=f"{record['kind']} · {label}"[:220], text=str(value)))
    return result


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
    for custom in content.extra_fields:
        value = values.get(custom.key, "").strip()
        if not value:
            continue
        if custom.type == "date":
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ValueError
                date.fromisoformat(value)
            except ValueError:
                errors.append(custom.key + ": fecha inválida")
        elif custom.type == "month" and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
            errors.append(custom.key + ": mes inválido")
    if code == "labor_contract" and data.get("employment_type") not in {"dependiente", ""}:
        errors.append("employment_type: confirmar vínculo dependiente")
    missing_blocks = [i for i,b in enumerate(content.blocks)
                      if not (b.text.strip() if b.kind == "text" else any(c.strip() for r in b.rows[1:] for c in r))]
    return {"missing_fields": missing, "errors": errors, "missing_blocks": missing_blocks,
            "title_missing": not content.title.strip(), "requires_review": True,
            "can_issue": False}


CSS = """
body {font-family:sans-serif;font-size:10pt;color:#26374a;}
h1 {font-size:17pt;color:#173b61;margin:6pt 0 12pt;}
h2 {font-size:12pt;color:#173b61;margin-top:12pt;}
p {margin:4pt 0 7pt;overflow-wrap:break-word;}
table {border-collapse:collapse;width:100%;margin:6pt 0;}
td,th {border:0.6pt solid #a9b8c6;padding:4pt;vertical-align:top;font-size:9pt;}
th {background:#e9f0f7;color:#173b61;}
.missing {color:#a52b2b;} .header {font-size:9pt;color:#526575;}
"""


def _safe(value: str) -> str:
    return escape(value).replace("\n", "<br/>")


def render_draft(code: str, content: Content) -> bytes:
    """Paged A4 using MuPDF Story, with an explicit draft marker on EVERY page."""
    if code == "induction":
        raise ValueError("La inducción requiere su formato original validado.")
    parts = ['<p class="header">'+_safe(content.header)+'</p>',
             '<h1>'+_safe(content.title or "Documento sin título")+'</h1>',
             '<table>']
    fields = [(key, LABELS.get(key, key)) for key in required_fields(code)]
    fields.extend((f.key, f.label) for f in content.extra_fields)
    for key, label in fields:
        value = content.values.get(key, "").strip()
        parts.append("<tr><th>"+_safe(label)+"</th><td>"+
                     (_safe(value) if value else '<span class="missing">Pendiente</span>')+"</td></tr>")
    parts.append("</table>")
    for block in content.blocks:
        parts.append("<h2>"+_safe(block.title or "Apartado sin título")+"</h2>")
        if block.kind == "text":
            parts.extend("<p>"+_safe(p)+"</p>" for p in block.text.split("\n") if p.strip())
            if not block.text.strip():
                parts.append('<p class="missing">Contenido pendiente de revisión.</p>')
        else:
            parts.append("<table>")
            for i,row in enumerate(block.rows):
                tag = "th" if i == 0 else "td"
                parts.append("<tr>"+ "".join(f"<{tag}>{_safe(cell)}</{tag}>" for cell in row)+"</tr>")
            parts.append("</table>")
    parts.append("<p>"+_safe(content.footer)+"</p>")
    story = fitz.Story(html="<html><body>"+"".join(parts)+"</body></html>", user_css=CSS)
    a4 = fitz.paper_rect("a4")
    area = fitz.Rect(40, 54, a4.width-40, a4.height-47)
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
            for number, page in enumerate(pdf, 1):
                page.insert_text((40, 34), "BORRADOR - NO VALIDADO / NO ACREDITA FIRMA NI ENTREGA", fontsize=9, color=(.6,.15,.15))
                page.insert_text((40, a4.height-25), f"Página {number} de {len(pdf)}", fontsize=8)
                for b in page.get_text("blocks"):
                    if b[0] < -1 or b[1] < -1 or b[2] > a4.width+1 or b[3] > a4.height+1:
                        raise ValueError("Contenido fuera del área imprimible; revisa las tablas o el texto.")
            return pdf.tobytes(garbage=3, deflate=True)
