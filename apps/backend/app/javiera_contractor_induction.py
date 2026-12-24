"""Prepare the contractor representative's 2026 induction packet.

Reuse the same identity and today's date throughout editable acknowledgments,
PTS headers and assessment identification. Actual signatures, PTS content,
answers, score, special designation and other unknown data remain manual.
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
    if not 2020 <= today.year <= 2029:
        # The unchanged 2026 master prints the literal prefix "202" on PTS pages.
        raise ValueError("El año no cabe en el formato maestro 2026 de PTS.")
    values.update(
        obra_nombre=site_name.strip(), obra_direccion=site_address.strip(),
        contrato_fecha_inicio=current_date, fecha_induccion=current_date,
        fecha_recepcion_reglamento=current_date,
        fecha_recepcion_programa=current_date,
        fecha_recepcion_evaluacion=current_date,
        test_nombre=values["representante_nombre"],
        test_rut=values["representante_rut"], test_fecha=current_date,
    )
    # All five PTS sheets belong to this representative's unsigned packet.
    # Keep the actual procedure field editable and empty for Prevention.
    for idx in range(1, 6):
        prefix = f"pts_{idx:02d}_"
        values.update({
            prefix + "trabajador_nombre": values["representante_nombre"],
            prefix + "trabajador_rut": values["representante_rut"],
            prefix + "especialidad": values["especialidad"],
            prefix + "fecha_dia": today.strftime("%d"),
            prefix + "fecha_mes": today.strftime("%m"),
            prefix + "fecha_anio_ultimo_digito": str(today.year)[-1],
        })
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
