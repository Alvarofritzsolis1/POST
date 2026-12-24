"""Contractor induction 2026 master: fill only the requested fields in the PDF.

The original widgets and their appearances are kept; PTS, signatures, evaluation,
headcount, mutuality, schedule and any unknown dates remain uncompleted.
"""
from datetime import date
from pathlib import Path

import fitz

TEMPLATE = Path(__file__).with_name("templates") / "induccion_contratistas_2026.pdf"
FIELDS = {
    "name": "empresa_nombre",
    "rut": "empresa_rut",
    "representative_name": "representante_nombre",
    "representative_rut": "representante_rut",
    "address": "empresa_direccion",
    "email": "empresa_correo",
    "phone": "empresa_telefono",
    "specialty": "especialidad",
}


def render_contractor_induction(company: dict[str, str], site_name: str,
                                site_address: str, today: date) -> bytes:
    values = {widget: company[key].strip() for key, widget in FIELDS.items()}
    current_date = today.strftime("%d-%m-%Y")
    values.update(obra_nombre=site_name.strip(), obra_direccion=site_address.strip(),
                  contrato_fecha_inicio=current_date, fecha_induccion=current_date)
    if not site_name.strip() or not all(values[field] for field in FIELDS.values()):
        raise ValueError("Completa los datos obligatorios antes de generar la inducción.")
    seen = set()
    font = fitz.Font(fontname="helv")
    with fitz.open(TEMPLATE) as doc:
        if doc.page_count != 13:
            raise RuntimeError("El formato maestro de inducción no tiene 13 páginas.")
        for page in doc:
            for widget in page.widgets():
                name = widget.field_name
                if name not in values:
                    continue
                seen.add(name)
                value = values[name]
                if not value:
                    continue
                if any(ch in value for ch in ("\n", "\r", "\t")):
                    raise ValueError("Los datos de inducción deben ocupar una sola línea.")
                width = font.text_length(value, fontsize=1)
                size = min(widget.text_fontsize or 10, (widget.rect.width - 6) / max(width, 1),
                           widget.rect.height * .72)
                if size < 7:
                    raise ValueError("El dato es demasiado largo para el recuadro: " + name)
                widget.text_fontsize = size
                widget.field_value = value
                widget.update()
        if set(values) != seen:
            raise RuntimeError("Faltan campos esperados en el formato maestro de inducción.")
        return doc.tobytes(garbage=3, deflate=True)
