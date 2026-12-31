"""Motor A4 compartido por vista previa y emisión directa."""
from __future__ import annotations

from calendar import monthrange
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

from .javiera_wording import INSTRUMENT_TEXT
from .javiera_epp import native_delivery_items, paper_equipment, PAPER_OPTIONS
from .javiera_logic import DOCUMENTS, DOCUMENT_BY_CODE, LAYOUT_REQUIRED, field, normalize_cargo, rut_valid, validate_requirements

NATIVE_TITLES = {
    "labor_contract": "Contrato individual de trabajo",
    "irl": "Información de riesgos laborales",
    "pts": "Procedimiento de trabajo seguro",
    "pts_receipt": "Recepción del procedimiento de trabajo seguro",
    "ppe_delivery": "Entrega de equipos de protección personal",
    "extension_addendum": "Anexo de prórroga de contrato",
    "induction": "Inducción de contratistas",
}

LABELS = {
    "employer.name": "Razón social de la empleadora", "employer.rut": "RUT de la empleadora",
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
    "extra.principal_company": "Empresa principal (mandante)", "extra.declaration_period": "Período de declaración",
    "extra.site_address": "Dirección de obra", "extra.specialty": "Especialidad",
    "extra.regulation_version": "Versión del reglamento", "extra.activity": "Actividad específica del PTS",
}
LABELS.update({
    "extra.principal_rut": "RUT de la empresa principal",
    "extra.direct_contractor": "Contratista que encarga la subcontrata",
    "extra.direct_contractor_rut": "RUT del contratista que encarga la subcontrata",
    "event.effective_start_date": "Inicio efectivo de las labores informadas",
    "event.instructor": "Quien informa o instruye (nombre y cargo)",
    "event.risk_matrix": "MIPER de la faena (código y revisión)",
    "event.preventive_program": "Programa preventivo (código y revisión)",
    "event.work_front": "Frente o área de trabajo",
    "event.emergency_plan": "Plan de emergencia, alarma, ruta, punto de encuentro y contacto",
    "event.hds_reference": "Referencias de HDS por producto (o acta de no utilización)",
    "event.pts_code": "Código del PTS",
    "event.pts_version": "Revisión del PTS",
    "event.pts_folio": "PTS de GALANT (opcional)",
    "event.pts_title": "Título del PTS recibido",
    "event.technical_owner": "Responsable técnico (nombre y cargo)",
    "event.control_references": "Planos, permisos y controles previos aplicables",
    "event.induction_company": "Entidad que imparte la inducción",
    "event.induction_duration": "Duración de la inducción",
    "event.epp_delivered_by": "Responsable de la entrega (nombre y cargo)",
    "event.epp_items": "EPP entregados (ej. 1 casco; 2 pares de guantes anticorte)",
    "event.epp_specs": "Modelo y referencia de certificación o registro de cada EPP",
    "event.epp_reason": "Motivo de la entrega (inicial, reposición u otro)",
    "extra.regulation_type": "Tipo de reglamento (RIHS o RIOHS)",
    "extra.regulation_effective_date": "Vigencia del reglamento",
    "extra.regulation_reference": "Identificación del ejemplar entregado",
    "contract.kind": "Modalidad del contrato",
    "contract.service": "Funciones pactadas",
    "contract.work_scope_end": "Obra o faena específica y condición verificable de término",
    "contract.schedule": "Distribución de jornada o referencia al sistema de turnos",
    "contract.payment_method": "Forma de pago",
    "contract.original_ref": "Contrato original (fecha y referencia)",
    "contract.origin": "Lugar de trabajo anterior",
    "contract.renewal_count": "Número de renovación",
    "extra.contract_city": "Lugar de celebración del contrato",
    "extra.worker_email": "Correo de la persona trabajadora, si dispone",
    "contract.additional_terms": "Otros pactos o beneficios, si fueron acordados",
    "event.pts_scope": "Alcance en esta faena (tareas incluidas, excluidas y límites)",
    "event.stop_conditions": "Condiciones de detención y quién autoriza la reanudación",
    "event.work_closeout": "Verificaciones y responsable al cierre de la tarea",
    "event.declaration_evidence": "Registros de asistencia o acceso revisados (identificación y fecha de corte)",
})

COMMON = ("employer.name", "employer.rut", "site.name")
EXTRA = {
    "irl": ("event.effective_start_date", "event.instructor", "event.risk_matrix",
            "event.preventive_program", "event.work_front", "event.emergency_plan", "event.hds_reference"),
    "pts": ("extra.activity", "event.pts_code", "event.pts_version", "event.technical_owner",
            "event.work_front", "event.risk_matrix", "event.control_references", "event.emergency_plan",
            "event.pts_scope", "event.stop_conditions", "event.work_closeout"),
    "pts_receipt": ("event.pts_folio", "event.instructor"),
    "labor_contract": ("employment_type", "role", "contract.kind", "contract.service", "contract.schedule",
                       "contract.payment_method", "extra.site_address", "extra.contract_city"),
    "transfer_addendum": ("contract.original_ref", "contract.origin", "extra.representative_name"),
    "extension_addendum": ("contract.original_ref", "contract.renewal_count"),
    "internal_rules_receipt": ("extra.regulation_type", "extra.regulation_version",
                               "extra.regulation_effective_date", "extra.regulation_reference"),
    "ppe_delivery": ("event.epp_delivered_by", "event.epp_specs", "event.epp_reason"),
    "induction": ("extra.employer_email", "event.induction_topics", "event.induction_company", "event.induction_duration",
                  "event.instructor", "event.work_front", "event.emergency_plan", "extra.principal_rut"),
    "sworn_declaration": ("event.declaration_evidence", "extra.principal_rut"),
}
PARTIES = ("extra.principal_company", "extra.principal_rut", "extra.direct_contractor", "extra.direct_contractor_rut")
PTS_RECEIPT_DERIVED = ("event.pts_code", "event.pts_version", "event.pts_title")
OPTIONAL = {
    "labor_contract": ("contract.end", "contract.work_scope_end", "extra.bank_account", "extra.worker_marital_status",
                       "extra.afp", "extra.health_provider", "extra.employer_email", "extra.worker_email",
                       "contract.additional_terms"),
    "sworn_declaration": ("role",),
    "extension_addendum": ("role",),
    "internal_rules_receipt": ("role",),
    "pts_receipt": PTS_RECEIPT_DERIVED,
    "ppe_delivery": EXTRA["ppe_delivery"],
}
CHOICES = {
    "employment_type": {"dependiente": "Dependiente"},
    "contract.renewal_count": {"1": "Confirmo que es la primera renovación"},
    "contract.kind": {"indefinido": "Indefinido", "plazo_fijo": "Plazo fijo", "obra_faena": "Por obra o faena"},
    "extra.regulation_type": {"RIHS": "Reglamento Interno de Higiene y Seguridad",
                              "RIOHS": "Reglamento Interno de Orden, Higiene y Seguridad"},
}
LONG_FIELDS = {"event.epp_items", "event.induction_topics", "event.emergency_plan", "event.control_references",
               "event.epp_specs", "event.hds_reference", "contract.service", "contract.work_scope_end", "contract.schedule",
               "contract.additional_terms", "event.pts_scope", "event.stop_conditions", "event.work_closeout",
               "event.declaration_evidence"}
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


class PrintStyle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    family: Literal["serif", "sans-serif"] | None = None
    size: int | None = Field(default=None, ge=9, le=14)
    align: Literal["left", "center", "right"] | None = None
    accent: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")

    def css(self):
        rules = []
        if self.family:
            rules.append("body,body.formal-contract,.formal-contract h1,.formal-contract .contract-clause"
                         f"{{font-family:{self.family};}}")
        if self.size:
            rules.append(f"body,body.formal-contract,td,th{{font-size:{self.size}pt;}}")
        if self.align:
            rules.append(f".document-header h1{{text-align:{self.align};}}")
        if self.accent:
            rules.append(f"h1,h2{{color:{self.accent};}}")
        return "".join(rules)


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=220)
    header: str = Field(default="", max_length=300)
    footer: str = Field(default="", max_length=300)
    style: PrintStyle = Field(default_factory=PrintStyle)
    wording: dict[str, list[str]] = Field(default_factory=dict, max_length=100)
    equipment: list[str] = Field(default_factory=list, max_length=30)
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


# Imported Excel mappings include fields that the native instrument does not use.
# Keep them available for historical edits, but never block a simplified draft.
NATIVE_NONBLOCKING = {
    # A typed document reference is not the instrument itself. Keep it when
    # known, without blocking preparation of the physical IRL form solely
    # because an internal code has not been recorded in JAVIERA.
    "irl": ("event.risk_matrix", "event.preventive_program", "event.instructor", "event.effective_start_date",
            "event.work_front", "event.emergency_plan", "event.hds_reference"),
    "labor_contract": ("extra.employer_city",),
    "transfer_addendum": ("extra.employer_city",),
    "sworn_declaration": ("extra.representative_nationality", "extra.employer_address",
                          "extra.employer_city", "extra.specialty"),
    "internal_rules_receipt": ("extra.employer_commune", "extra.employer_city", "extra.regulation_version",
                               "extra.regulation_effective_date", "extra.regulation_type", "extra.regulation_reference"),
    "pts": ("extra.representative_name", "extra.representative_rut", "worker.name", "worker.rut",
            "event.technical_owner", "event.risk_matrix"),
    "pts_receipt": ("extra.representative_name", "extra.representative_rut", "event.instructor", "event.pts_folio"),
}


def required_fields(code: str) -> list[str]:
    optional = (*OPTIONAL.get(code, ()), *NATIVE_NONBLOCKING.get(code, ()))
    fields = (*COMMON, *DOCUMENT_BY_CODE[code][4], *LAYOUT_REQUIRED.get(code, ()), *EXTRA[code])
    return list(dict.fromkeys(key for key in fields if key not in optional))


def document_fields(code: str) -> list[str]:
    return list(dict.fromkeys([*required_fields(code), *PARTIES, *OPTIONAL.get(code, ()), *NATIVE_NONBLOCKING.get(code, ())]))


def _date_field(key: str) -> bool:
    return key.endswith((".date", "_date", ".start", ".end", ".new_end", "_birthdate"))


IRL_LEGACY_FORM_FIELDS = frozenset(EXTRA["irl"]) - {"event.hds_reference"}

def catalog() -> list[dict]:
    return [{"code": code, "area": area, "title": NATIVE_TITLES.get(code, title),
             **({"equipment": PAPER_OPTIONS} if code == "ppe_delivery" else {}),
             "required_sections": SECTIONS.get(code, []), "wording": wording_defaults(code),
             "fields": [{"key": key, "label": LABELS.get(key, key),
                         "required": key in required_fields(code),
                         "type": "date" if _date_field(key)
                         else "month" if key == "extra.declaration_period"
                         else "textarea" if key in LONG_FIELDS
                         else "select" if key in CHOICES else "text",
                         **({"options": CHOICES[key]} if key in CHOICES else {})}
                        for key in document_fields(code) if (key not in PTS_RECEIPT_DERIVED or code != "pts_receipt")
                        and (code != "irl" or key not in IRL_LEGACY_FORM_FIELDS)]}
            for code, area, title, _, _ in DOCUMENTS]


def seed_content(code: str, data: dict, source_text: str = "", *, activity: str = "") -> Content:
    values = {}
    for key in document_fields(code):
        value = field(data, key)
        # Preserve scalar values; do not stringify unknown structured data as real evidence.
        values[key] = str(value) if isinstance(value, (str, int, float)) else ""
    if code == "pts":
        values["extra.activity"] = activity.strip() or values["extra.activity"]
    blocks = [Block(title=name, section=name) for name in SECTIONS.get(code, ["Contenido del documento"])]
    if source_text:
        # Preserve exact source as text. Native editor does not execute stored markup.
        for start in range(0, len(source_text), 40_000):
            blocks.append(Block(title="Texto histórico para revisión", text=source_text[start:start+40_000]))
    return Content(title=NATIVE_TITLES.get(code, DOCUMENT_BY_CODE[code][2]), values=values, blocks=blocks)


def studio_role(role: str | None) -> str:
    from .javiera_role_identity import role_key
    key = role_key(role)
    # Historical labels are only mapped for retrieval of non-chemical evidence;
    # unresolved_substance_alias excludes the chemical source explicitly.
    return {"PAISAJISMO (REVISAR HDS)": "PAISAJISTA",
            "HOJALATERIA (ALIAS)": "HOJALATERO"}.get(key, key)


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
    formats = {k: "date" for k in document_fields(code) if _date_field(k)}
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
    manual = code == "ppe_delivery" and values.get("event.epp_items", "").startswith("[ ]")
    missing, errors = validate_requirements(data, [key for key in required if key != "event.epp_items"])
    if code == "ppe_delivery":
        if not values.get("event.epp_items", "").strip():
            missing.append("event.epp_items")
        else:
            try:
                if manual:
                    paper_equipment(values["event.epp_items"])
                else:
                    native_delivery_items(values["event.epp_items"])
            except ValueError:
                errors.append("event.epp_items: indica cantidades y nombres de equipos válidos, sin repetidos.")
    missing.extend(f.key for f in content.extra_fields if f.required and not values.get(f.key, "").strip())
    for error in _date_errors(code, content):
        if not any(e.startswith(error.partition(":")[0] + ":") for e in errors):
            errors.append(error)
    for key, choices in CHOICES.items():
        if key in required and values.get(key) and values[key] not in choices:
            errors.append(key + ": selecciona una opción válida")
    for key in ("extra.principal_rut", "extra.direct_contractor_rut"):
        if values.get(key) and not rut_valid(values[key]):
            errors.append(key + ": RUT inválido")
    when = values.get("event.date", "")
    # A reglamento may actually be delivered before its effective date.
    # Its receipt identifies the actual edition and delivery date.
    if code == "irl":
        effective = values.get("event.effective_start_date", "")
        if when and effective and when > effective:
            errors.append("event.date: la información debe entregarse antes de iniciar las labores")
    if code == "labor_contract":
        placeholders = {"ejemplo", "pendiente", "por definir", "por confirmar", "n/a", "no aplica",
                        "completar", "según contrato", "segun contrato"}
        for key in ("contract.service", "contract.schedule", "contract.payment_method",
                    "extra.contract_city", "extra.site_address", "extra.employer_address",
                    "extra.worker_address", "contract.work_scope_end"):
            if values.get(key, "").strip().strip(".").casefold() in placeholders:
                errors.append(key + ": registra la estipulación real antes de emitir")
        kind = values.get("contract.kind")
        end = values.get("contract.end", "")
        if kind == "plazo_fijo":
            if not end:
                missing.append("contract.end")
            elif values.get("contract.start") and end < values["contract.start"]:
                errors.append("contract.end: término anterior al ingreso")
        elif end:
            errors.append("contract.end: reserva el término por fecha para un contrato a plazo fijo")
        if kind == "obra_faena" and not values.get("contract.work_scope_end", "").strip():
            errors.append("contract.work_scope_end: identifica la obra y el hecho que determina su término")
    if code == "extension_addendum":
        if values.get("contract.renewal_count") not in {"", "1", None}:
            errors.append("contract.renewal_count: registra la primera renovación. La segunda convierte el vínculo en indefinido.")
        if when and values.get("contract.end") and when > values["contract.end"]:
            errors.append("event.date: verifica si el vínculo continuó después del vencimiento antes de registrar una prórroga")
    if code == "sworn_declaration" and not errors:
        period = values.get("extra.declaration_period", "")
        if when and period:
            year, month = map(int, period.split("-"))
            last = date(year, month, monthrange(year, month)[1])
            if date.fromisoformat(when) < last:
                errors.append("event.date: el mes declarado debe haber terminado")
            elif date.fromisoformat(when) > date.today():
                errors.append("event.date: registra la fecha efectiva de la declaración")
    missing_blocks = [
        i for i, b in enumerate(content.blocks)
        if not (b.text.strip() if b.kind == "text" else any(c.strip() for r in b.rows[1:] for c in r))
    ]
    present = {b.section or b.title.strip() for b in content.blocks}
    missing_sections = [s for s in SECTIONS.get(code, []) if s not in present]
    if missing_sections:
        errors.append("Faltan apartados obligatorios. Agrega " + ", ".join(missing_sections) + ".")
    elif not content.blocks and code not in INSTRUMENTS:
        errors.append("Agrega el contenido del documento.")
    return {"missing_fields": missing, "errors": errors, "missing_blocks": missing_blocks,
            "missing_sections": missing_sections,
            "title_missing": not content.title.strip(), "requires_review": False,
            "can_issue": bool(content.title.strip()) and not (missing or errors or missing_blocks or missing_sections)}


INSTRUMENTS = {"labor_contract", "transfer_addendum", "extension_addendum", "sworn_declaration"}
RECORD_GROUPS = {
    "induction": (
        ("Inducción", ("event.date", "event.induction_duration", "event.induction_company", "event.instructor",
                       "site.name", "event.work_front", "extra.site_address")),
        ("Persona participante", ("worker.name", "worker.rut", "role", "employer.name", "employer.rut")),
        ("Contacto de la empresa", ("extra.representative_name", "extra.representative_rut",
                                    "extra.employer_email", "extra.employer_phone",
                                    "extra.employer_address", "extra.specialty")),
        ("Temas abordados", ("event.induction_topics",)),
        ("Plan de emergencia", ("event.emergency_plan",)),
    ),
    "internal_rules_receipt": (
        ("Persona receptora", ("worker.name", "worker.rut", "employer.name", "employer.rut", "site.name")),
        ("Ejemplar entregado", ("extra.regulation_type", "extra.regulation_version",
                                 "extra.regulation_effective_date", "extra.regulation_reference", "event.date")),
    ),
    "ppe_delivery": (
        ("Datos de la entrega", ("event.date", "site.name", "employer.name", "employer.rut",
                                "worker.name", "worker.rut", "role", "event.epp_delivered_by", "event.epp_reason")),
        ("Equipos entregados", ("event.epp_items", "event.epp_specs")),
    ),
    "pts_receipt": (
        ("Procedimiento recibido", ("event.pts_title", "event.pts_code", "event.pts_version", "event.pts_folio")),
        ("Recepción", ("event.date", "site.name", "worker.name", "worker.rut", "role", "employer.name",
                       "employer.rut", "event.instructor")),
    ),
    "pts": (
        ("Control del procedimiento", ("event.pts_code", "event.pts_version", "event.date", "event.technical_owner",
                                       "extra.activity", "role", "site.name", "event.work_front", "event.risk_matrix", "employer.rut")),
        ("Alcance específico", ("event.pts_scope",)),
        ("Verificaciones previas de la faena", ("event.control_references",)),
    ),
    "irl": (
        ("Datos del puesto", ("site.name", "role", "event.date", "worker.name", "worker.rut", "employer.name",
                              "employer.rut", "event.effective_start_date", "event.instructor", "event.work_front",
                              "event.risk_matrix", "event.preventive_program", "event.emergency_plan", "event.hds_reference")),
    ),
}
PTS_OPERATION_FIELDS = ("event.emergency_plan", "event.stop_conditions", "event.work_closeout")
DISPLAY_LABELS = {
    "event.date": "Fecha",
    "event.pts_folio": "Folio del PTS",
    "event.pts_title": "Procedimiento",
    "event.pts_version": "Revisión del PTS",
    "event.control_references": "Planos, permisos y controles previos aplicables",
    "event.emergency_plan": "Plan, alarma, evacuación y contacto",
    "event.epp_specs": "Modelo y certificación o registro",
    "extra.regulation_type": "Tipo de reglamento",
}

PDF_CSS = """
body {font-family:sans-serif;font-size:10pt;line-height:1.27;color:#222;}
h1 {font-size:19pt;line-height:1.22;color:#181818;margin:4pt 0 5pt;}
h2 {font-size:11pt;line-height:1.22;color:#202020;margin:9pt 0 4pt;page-break-after:avoid;}
p {margin:2pt 0 4pt;overflow-wrap:break-word;}
code {font-family:monospace;font-size:9pt;}
body.formal-contract {font-family:serif;font-size:10.5pt;line-height:1.24;}
.formal-contract .document-header {text-align:center;border:0;margin:0 0 9pt;padding:0;}
.formal-contract h1 {font-family:serif;font-size:18pt;}
.formal-contract .contract-party {margin:0 0 6pt;}
.formal-contract .contract-clause {font-family:serif;font-size:11pt;margin:6pt 0 2pt;}
.formal-contract .contract-text {line-height:1.24;margin-bottom:3pt;}
.formal-contract .contract-clause-group {page-break-inside:avoid;}
.header,.table-guide {font-family:sans-serif;font-size:8pt;color:#595959;}
.document-header {border-bottom:.6pt solid #aaa;margin-bottom:9pt;padding-bottom:5pt;}
.block-heading {border-bottom:.45pt solid #b0b0b0;padding-bottom:3pt;}
.document-footer {border-top:.5pt solid #aaa;margin-top:12pt;padding-top:5pt;font-size:9pt;color:#444;}
table {border-collapse:collapse;width:100%;margin:3pt 0 6pt;}
td,th {border:.4pt solid #aaa;padding:4pt 6pt;line-height:1.23;vertical-align:top;font-size:9.5pt;}
th {background:#ededed;}
.facts th {width:180pt;text-align:left;}
.matrix th {text-align:left;}
.stripe td {background:#f7f7f7;}
.compact td {border:0;border-bottom:.45pt solid #b0b0b0;padding:3pt 4pt;}
p.step {margin:0 0 1pt;}
.operational td {border:0;border-top:.45pt solid #aaa;padding:5pt;}
.pts-stage th {text-align:left;font-weight:bold;border:0;border-bottom:.55pt solid #aaa;}
.pts-stage td {border:0;padding:4pt 6pt 5pt;}
.subtitle {font-size:10pt;margin:4pt 0 1pt;color:#222;font-weight:bold;}
.missing {color:#842929;font-weight:bold;}
"""



# Distinct, restrained A4 system for the other eight documents.
# Preserve IRL and induction lettering, structure, and page rules.
PROFESSIONAL_CSS = """
body {color:#182a32;line-height:1.31;}
h1 {font-size:22pt;color:#153b43;margin:6pt 0 7pt;}
h2 {font-size:11pt;color:#174e4a;margin:11pt 0 5pt;}
.document-header {border-bottom:2pt solid #28786a;padding-bottom:7pt;}
.formal-contract .document-header {border-bottom:.6pt solid #777;padding-bottom:7pt;}
.formal-contract h1 {font-size:21pt;color:#171717;}
.formal-contract .contract-clause {color:#171717;margin:9pt 0 3pt;}
.formal-contract .contract-party {margin:3pt 0 8pt;}
.compact td {background:#f5f8f7;border:.45pt solid #d4dfdc;padding:6pt 7pt;}
.block-heading {border-bottom:.6pt solid #93aea8;}
th {background:#e3eeeb;color:#153b43;}
.ppe-grid td,.ppe-grid th {padding:6pt 4pt;border:.45pt solid #98aba7;}
.pts-stage td {border-left:2pt solid #28786a;background:#f5f8f7;padding:8pt;}
.operational td {background:#f5f8f7;border-top:.6pt solid #93aea8;padding:7pt;}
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
    validate_design(code, content)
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
        if code != "pts" and not any(block.kind == "table" for block in content.blocks):
            raise
        # Story can drop rows or all remaining content when a PTS stage card
        # meets a page break. Retry once with printable flowing text for PTS
        # cards and fresh pages for actual matrices; parity remains mandatory.
        return _render_draft(code, content, folio=folio, fresh_tables=True)


def signature_roles(code):
    return {
        "irl": (("FIRMA TRABAJADOR", "worker.name"), ("FIRMA DE QUIEN INFORMA", "event.instructor")),
        "sworn_declaration": (("Representante legal", "extra.representative_name"),),
        "induction": (("Quien imparte", "event.instructor"), ("Persona participante", "worker.name")),
        "ppe_delivery": (("Firma del trabajador que recibe", "worker.name"),),
        "pts": (("Responsable técnico", "event.technical_owner"),),
        "pts_receipt": (("Quien instruye", "event.instructor"), ("Persona receptora", "worker.name")),
        "internal_rules_receipt": (("Empleadora", "employer.name"), ("Persona receptora", "worker.name")),
    }.get(code, (("En representación de la empleadora", "extra.representative_name"),
                 ("Persona trabajadora", "worker.name")))


TOKEN = re.compile(r"{{([a-z_.]+)}}")


def wording_defaults(code):
    texts = dict(INSTRUMENT_TEXT.get(code, {}))
    for index, (title, keys) in enumerate(RECORD_GROUPS.get(code, ())):
        texts[f"group.{index}"] = title
        for key in keys:
            texts[key] = DISPLAY_LABELS.get(key, LABELS[key])
    if code == "irl":
        from .javiera_irl_dpr import dpr_wording
        texts.update(dpr_wording())
        texts.update({"group.0": "Datos del trabajador", "worker.name": "Trabajador",
                      "worker.rut": "RUT", "employer.name": "Entidad empleadora", "site.name": "Obra",
                      "event.date": "Fecha de información", "employer.rut": "RUT empleadora"})
    if code == "ppe_delivery":
        texts["manual"] = "Marca solo los equipos que recibes y firma al final"
        for index, label in enumerate(("Equipo", "Recibí", "Cantidad", "Modelo / certificado", "Talla", "Observaciones")):
            texts[f"column.{index}"] = label
    if code == "pts":
        texts.update(zip(PTS_OPERATION_FIELDS, ("Plan de emergencia de la faena",
                                                "Detención y reanudación", "Verificación al cierre")))
    if code in RECORD_GROUPS:
        texts["coordination"] = "Puesto y método de trabajo" if code == "irl" else "Coordinación de faena"
        texts.update({key: LABELS[key] for key in PARTIES})
    for index, (caption, _) in enumerate(signature_roles(code)):
        texts[f"signature.{index}"] = caption
    return texts


def validate_design(code, content):
    defaults = wording_defaults(code)
    for key, segments in content.wording.items():
        if key not in defaults or len(segments) != len(TOKEN.findall(defaults[key])) + 1:
            raise ValueError("Vuelve a abrir el formato para recuperar los datos automáticos.")
        if sum(map(len, segments)) > 5000 or (len(segments) == 1 and not segments[0].strip()):
            raise ValueError("Completa los textos del formato. Máximo 5.000 caracteres por apartado.")
        if key.startswith("signature.") and ("\n" in segments[0] or fitz.get_text_length(segments[0], fontsize=8.6) > 213):
            raise ValueError("Acorta el título de la firma para que quepa en una línea.")
    if content.equipment:
        if code != "ppe_delivery" or any(len(name.splitlines()) != 1 for name in content.equipment):
            raise ValueError("Indica un equipo por línea.")
        paper_equipment("\n".join("[ ] " + name for name in content.equipment))


def _instrument_body(code, values, wording):
    contract = code == "labor_contract"
    def display(key):
        raw = values.get(key, "").strip()
        if key in ("extra.employer_email", "extra.worker_email"):
            return ", correo " + _safe(raw) if raw else ""
        if not contract and key == "extra.representative_rut":
            return ", RUT " + _safe(raw) if raw else ""
        if key == "contract.salary":
            amount = raw.replace(".", "")
            if amount.isascii() and amount.isdecimal() and len(amount) <= 15:
                return "$" + f"{int(amount):,}".replace(",", ".") + " CLP"
        return _print_field(values, key)

    texts = INSTRUMENT_TEXT[code]
    def render(key):
        parts = TOKEN.split(texts[key])
        segments = wording.get(key, parts[::2])
        return "".join(display(part) if i % 2 else _safe(segments[i // 2]) for i, part in enumerate(parts))

    keys = [key for key in texts if not key.endswith("_title") and key != "copies"]
    if contract:
        kind = values.get("contract.kind")
        duration = kind if kind in CHOICES["contract.kind"] else "plazo_fijo"
        keys = ["intro", "employer", "worker", "service", "hours", "pay", duration,
                "attendance", "safety", "tools", "integrity", "loss", "access", "contributions",
                "rules", "respect", "leave", "termination", "changes"]
        if values.get("contract.additional_terms", "").strip():
            keys.append("additional")
    result = []
    for key in keys:
        title = render(key + "_title") if key + "_title" in texts else ""
        text = render(key)
        if contract and key == duration and kind not in CHOICES["contract.kind"]:
            text = 'Modalidad <span class="missing">Por completar</span>'
        party = contract and key in ("employer", "worker")
        if title and not party:
            result.append('<div class="contract-clause-group"><h2 class="contract-clause">' + title + '</h2>')
        elif title:
            text = "<b>" + title + "</b> " + text
        style = "contract-party" if party else "contract-text"
        result.append(f'<p class="{style}">' + text + "</p>")
        if title and not party:
            result.append("</div>")
    return result


def _print_field(values, key):
    raw = values.get(key, "").strip()
    if not raw:
        return '<span class="missing">Por completar</span>'
    if _date_field(key):
        raw = date.fromisoformat(raw).strftime("%d/%m/%Y")
    if key == "event.pts_folio":
        return "<code>" + _safe(raw, 40) + "</code>"
    return _safe(raw)


def _record_fields(code, values, labels):
    parts = []
    manual = code == "ppe_delivery" and values.get("event.epp_items", "").startswith("[ ]")
    for index, (title, keys) in enumerate(RECORD_GROUPS[code]):
        if manual and "event.epp_items" in keys:
            heading = labels["manual"]
        else:
            heading = labels[f"group.{index}"]
        if code == "irl":
            heading = "Datos del trabajador"
            keys = tuple(key for key in keys if key in COMMON or key in {"role", "event.date", "worker.name", "worker.rut"})
        parts.append('<h2>' + _safe(heading) + '</h2>')
        if code == "pts_receipt" and title == "Procedimiento recibido" and not values.get("event.pts_folio", "").strip():
            parts.append('<p>Identifica los procedimientos entregados por el contratista antes de firmar:</p>')
            for number in range(1, 5):
                parts.append(f'<p>{number}. ____________________________________________________________</p>')
            continue
        if (code == "induction" and index < 3) or (code == "pts" and title == "Control del procedimiento") or (code not in {"irl", "induction", "pts"} and title not in {"Equipos entregados", "Alcance específico", "Verificaciones previas de la faena"}):
            keys = tuple(key for key in keys if values.get(key, "").strip() or key in required_fields(code) or key in PTS_RECEIPT_DERIVED)
            full_folio = code == "pts_receipt" and "event.pts_folio" in keys
            if full_folio:
                keys = tuple(key for key in keys if key != "event.pts_folio")
            if full_folio:
                key = "event.pts_folio"
                folios = values.get(key, "").strip().splitlines()
                if len(folios) > 1:
                    derived = [values.get(k, "").splitlines() for k in PTS_RECEIPT_DERIVED]
                    if any(len(items) != len(folios) for items in derived):
                        raise ValueError("Los folios y datos de recepción deben corresponder.")
                    for i, folio in enumerate(folios):
                        parts.append('<p><b>' + _safe(derived[2][i]) + '.</b> ' +
                                     _safe(derived[0][i]) + ' · Rev. ' + _safe(derived[1][i]) +
                                     '<br/><code>' + _safe(folio, 40) + '</code></p>')
                    keys = tuple(k for k in keys if k not in PTS_RECEIPT_DERIVED)
                else:
                    parts.append('<p><b>' + _safe(labels[key]) + '.</b> ' + _print_field(values, key) + '</p>')
            parts.append('<table class="compact">')
            for i in range(0, len(keys), 2):
                cells = [
                    '<td width="50%"><b>' + _safe(labels[key]) + '.</b> ' + _print_field(values, key) + '</td>'
                    for key in keys[i:i+2]
                ]
                parts.append("<tr>" + "".join(cells) + ("<td></td>" if len(cells) == 1 else "") + "</tr>")
            parts.append("</table>")
            if code == "internal_rules_receipt" and title == "Ejemplar entregado" and not values.get("extra.regulation_reference", "").strip():
                parts.append('<p>Identificación del ejemplar entregado (completar antes de firmar): __________________</p>')
            continue
        for key in keys:
            if manual and key == "event.epp_items":
                equipment = paper_equipment(values[key])
                parts.append('<table class="ppe-grid"><tr>' + "".join(
                    '<th>' + _safe(labels[f"column.{i}"], 12) + '</th>' for i in range(6)) + '</tr>')
                for name in equipment:
                    parts.append('<tr><td width="29%">' + _safe(name, 16) +
                                 '</td><td width="9%">[\u00a0\u00a0]</td><td width="12%"></td>'
                                 '<td width="21%"></td><td width="9%"></td><td width="20%"></td></tr>')
                parts.append('</table>')
                continue
            if code == "ppe_delivery" and key in OPTIONAL[code] and not values.get(key, "").strip():
                continue
            if key == "event.epp_items" and values.get(key):
                try:
                    equipment = native_delivery_items(values[key])
                except ValueError:
                    equipment = []
                if equipment:
                    table = [["Equipo de protección personal", "Cantidad"]]
                    table.extend([[item, str(count)] for count, item in equipment])
                    parts.extend(_table_parts(table))
                    continue
            label = labels[key]
            parts.append('<p><b>' + _safe(label) + '.</b> ' + _print_field(values, key) + '</p>')
    parties = [key for key in PARTIES if values.get(key, "").strip()]
    if parties:
        parts.append('<h2>' + _safe(labels['coordination']) + '</h2>')
        parts.extend('<p><b>' + _safe(labels[key]) + '.</b> ' + _print_field(values, key) + '</p>' for key in parties)
    return parts


def _render_draft(code: str, content: Content, *, folio: str, fresh_tables: bool, closeout_page: bool = False) -> bytes:
    if _date_errors(code, content):
        raise ValueError("Corrige las fechas y los períodos antes de imprimir.")
    instrument = code in INSTRUMENTS
    parts = ['<div class="document-header">']
    if content.header.strip():
        parts.append('<p class="header">'+_safe(content.header)+'</p>')
    parts.extend(['<h1>'+_safe(content.title or "Documento sin título", 35)+'</h1>', '</div>'])
    values = {**content.values}
    for key, choices in CHOICES.items():
        if values.get(key) in choices:
            values[key] = choices[values[key]]
    labels = wording_defaults(code)
    labels.update({key: parts[0] for key, parts in content.wording.items() if len(parts) == 1})
    if instrument:
        parts.extend(_instrument_body(code, content.values, content.wording))
    else:
        parts.extend(_record_fields(code, values, labels))
    if content.extra_fields:
        parts.append('<h2>Datos adicionales</h2><table class="facts">')
        for extra in content.extra_fields:
            value = values.get(extra.key, "").strip()
            for fragment in _fragments(value):
                val = _safe(fragment, 27) if value else '<span class="missing">Por completar</span>'
                parts.append('<tr><th>' + _safe(extra.label, 20) + '</th><td>' + val + '</td></tr>')
        parts.append('</table>')
    for block in content.blocks:
        if (code == "pts" and not fresh_tables and block.section.startswith("pts-etapa-") and block.kind == "text"
                and 0 < len(block.text) <= 1350):
            lines = []
            for line in block.text.splitlines():
                label, colon, body_text = line.partition(": ")
                lines.append("<b>" + _safe(label) + ".</b> " + _safe(body_text) if colon else _safe(line))
            parts.append('<table class="pts-stage"><tr><td><b>' + _safe(block.title) + "</b><br/>"
                         + "<br/>".join(lines) + "</td></tr></table>")
            continue
        separate = ((fresh_tables or len(block.rows) > 5) and block.kind == "table"
                    or code == "irl" and block.section in {"Productos, sustancias y fichas de seguridad", "Información de emergencia"}
                    and any(len(b.rows) > 5 for b in content.blocks))
        page_break = ' style="page-break-before:always"' if separate else ""
        parts.append(f'<h2 class="block-heading"{page_break}>'+_safe(block.title or "Apartado sin título")+"</h2>")
        if block.kind == "text":
            for paragraph in block.text.split("\n"):
                if paragraph.strip():
                    tag = '<p class="subtitle">' if paragraph.endswith(":") else (
                        '<p class="step">' if code == "pts" and paragraph.lstrip().startswith("•") else "<p>")
                    parts.append(tag + _safe(paragraph) + "</p>")
            if not block.text.strip():
                parts.append('<p class="missing">Contenido pendiente de revisión.</p>')
        else:
            parts.extend(_table_parts(block.rows))
    if code == "pts":
        for key in PTS_OPERATION_FIELDS:
            if closeout_page and key == PTS_OPERATION_FIELDS[0]:
                parts.append('<div style="page-break-before:always"></div>')
            title = _safe(labels[key])
            if not fresh_tables and len(values.get(key, "")) <= 380:
                parts.append('<table class="operational"><tr><td><b>' + title + '</b><br/>'
                             + _print_field(values, key) + '</td></tr></table>')
            else:
                parts.append('<h2 class="block-heading">' + title + '</h2><p>' + _print_field(values, key) + '</p>')
    if instrument and code != "sworn_declaration":
        parts.append('<p class="contract-text">' + _safe(labels["copies"]) + '</p>')
    if content.footer.strip():
        parts.append('<p class="document-footer">'+_safe(content.footer)+'</p>')
    body = '<body class="formal-contract">' if instrument else "<body>"
    modern = (PROFESSIONAL_CSS + (
        "body {line-height:1.23;} p {margin:1pt 0 3pt;} h2 {margin:5pt 0 3pt;}"
        "table {margin:2pt 0 4pt;} .compact td {padding:4pt 6pt;} "
        ".pts-stage td {padding:5pt 7pt;} .operational td {padding:4pt 6pt;} "
        ".document-header {margin-bottom:6pt;padding-bottom:5pt;}"
    ) if code == "pts" else "" if code in {"irl", "induction"} else PROFESSIONAL_CSS)
    story = fitz.Story(html="<html>"+body+"".join(parts)+"</body></html>", user_css=PDF_CSS + modern + content.style.css())
    a4 = fitz.paper_rect("a4")
    margin = 54 if instrument else 48
    area = fitz.Rect(margin, 70 if instrument else 76, a4.width-margin, a4.height-60)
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
            expected = _glyphs(unescape(re.sub(r"<[^<>]*>", "", "".join(parts))))
            actual = _glyphs("".join(page.get_text() for page in pdf))
            if expected != actual:
                raise _PdfParityError("El PDF perdería contenido. Revisa la tabla y los caracteres especiales.")
            ink = (.18, .18, .18)
            last = pdf[-1]
            y = max((b[3] for b in last.get_text("blocks")), default=80) + (23 if code == "pts" else 34)
            if y > a4.height - 99 and code == "pts" and not closeout_page:
                # Keep the verification and signature on the same page rather
                # than creating a mostly blank signing sheet.
                return _render_draft(code, content, folio=folio, fresh_tables=fresh_tables, closeout_page=True)
            if y > a4.height - 99:
                last = pdf.new_page(width=a4.width, height=a4.height)
                last.insert_text((margin, 106), "Firmas", fontsize=16, fontname="hebo", color=ink)
                y = 134
                for key in ("site.name", "event.date"):
                    value = content.values.get(key, "").strip()
                    if value:
                        stop = last.insert_textbox(fitz.Rect(margin, y, a4.width - margin, y + 36),
                                                   value, fontsize=10, color=ink)
                        if stop < 0:
                            raise ValueError("El dato supera el espacio disponible para identificar la hoja de firmas.")
                        y += 23
                y += 58
            for i, (x, (_, key)) in enumerate(zip((margin, 326), signature_roles(code))):
                caption = labels[f"signature.{i}"]
                last.draw_line((x, y), (x + 213, y), color=ink, width=.6)
                last.insert_text((x, y+14), caption, fontsize=8.6, color=ink)
                name = content.values.get(key, "").strip()
                if not name and (code, key) in {("pts_receipt", "event.instructor"), ("pts", "event.technical_owner")}:
                    name = "Nombre y cargo: __________________"
                if name and last.insert_textbox(fitz.Rect(x, y+20, x+213, y+52), name, fontsize=8.5, color=ink) < 0:
                    raise ValueError("La identificación de la persona firmante supera el espacio disponible.")
            for number, page in enumerate(pdf, 1):
                _page_frame(page, code, folio, number, len(pdf), content, margin)
                for b in page.get_text("blocks"):
                    if b[0] < -1 or b[1] < -1 or b[2] > a4.width+1 or b[3] > a4.height+1:
                        raise ValueError("Contenido fuera del área imprimible; revisa las tablas o el texto.")
            return pdf.tobytes(garbage=3, deflate=True)

def _page_frame(page, code, folio, number, total, content, margin):
    gray = (.28, .28, .28)
    right = page.rect.width - margin

    def align_right(y, text, size):
        width = fitz.get_text_length(text, fontname="helv", fontsize=size)
        page.insert_text((right - width, y), text, fontsize=size, color=gray)

    employer = content.values.get("employer.name", "").strip() or "Entidad empleadora"
    if page.insert_textbox(fitz.Rect(margin, 27, right - (124 if code in {"irl", "induction", "pts"} else 0), 56), employer,
                           fontname="hebo", fontsize=8.5, color=gray) < 0:
        raise ValueError("La razón social supera el espacio del encabezado.")
    if code == "pts":
        # Identification of the actual procedure is not a decorative version.
        reference = " · ".join(content.values.get(key, "").strip() for key in ("event.pts_code", "event.pts_version")).strip(" ·")
        if reference and page.insert_textbox(fitz.Rect(right-118, 27, right, 56), reference, align=2,
                                            fontsize=8, color=gray) < 0:
            raise ValueError("La identificación del PTS supera el espacio del encabezado.")
    page.draw_line((margin, 59), (right, 59), color=(.72, .72, .72), width=.45)
    y = page.rect.height - 39
    label = ("Folio " + folio + " · Pendiente de firma"
             if folio else "BORRADOR - NO VALIDADO · Pendiente de firma")
    page.insert_text((margin, y), label, fontsize=8, color=gray)
    align_right(y, f"Página {number} de {total}", 8)




