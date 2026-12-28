"""Native 2026 contractor induction: known data are printed, manual data editable.

The source master remains immutable. Issue only an unsigned document, never an
attendance or receipt record. Every generation reads its own identity and date.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path
import re

import fitz

TEMPLATE = Path(__file__).with_name("templates") / "induccion_contratistas_2026.pdf"
FIELDS = {
    "name": "empresa_nombre", "rut": "empresa_rut",
    "representative_name": "representante_nombre", "representative_rut": "representante_rut",
    "address": "empresa_direccion", "email": "empresa_correo",
    "phone": "empresa_telefono", "specialty": "especialidad",
}
DATE_PARTS = {f"pts_{i:02d}_fecha_{part}" for i in range(1, 6)
              for part in ("dia", "mes", "anio_ultimo_digito")}
FONT_NAMES = {"serif": "LiberationSerif-Regular.ttf",
              "sans": "LiberationSans-Regular.ttf", "bold": "LiberationSans-Bold.ttf"}
FONT_RESOURCES = {"serif": "JavieraSerif", "sans": "JavieraSans", "bold": "JavieraSansBold"}
class InductionDataError(ValueError):
    """Controlled validation error suitable for the public API."""


FONT_DIRS = (Path("/usr/share/fonts/truetype/liberation"),
             Path("/usr/share/fonts/truetype/liberation2"),
             Path("/usr/share/fonts/liberation"))


@lru_cache(maxsize=3)
def native_font(style):
    for folder in FONT_DIRS:
        path = folder / FONT_NAMES[style]
        if path.is_file():
            return path
    # The production backend image includes fonts-liberation. Do not silently
    # emit a visually different document if its runtime is misconfigured.
    raise RuntimeError("Falta la fuente del formato maestro de inducción.")


def print_value(page, x, y, value, size, style, width, *, center=False, label="dato"):
    font_path = native_font(style)
    font = fitz.Font(fontfile=str(font_path))
    if any(ord(ch) < 32 or not font.has_glyph(ord(ch)) for ch in value):
        raise InductionDataError(f"El campo {label} contiene caracteres no compatibles con el formato.")
    # Preserve the native baseline and readable font size; modest horizontal
    # compression accommodates long ordinary names without truncating them.
    available = width - 3
    normal = font.text_length(value, fontsize=1)
    if normal <= 0 or available <= 0:
        raise InductionDataError(f"El campo {label} no cabe en el formato.")
    fontsize = min(size, max(min(size, 8.5), available / normal))
    scale = min(1, available / (normal * fontsize))
    if scale < .64:
        raise InductionDataError(f"El campo {label} es demasiado largo para el formato maestro.")
    if center:
        x += (width - normal * fontsize * scale) / 2
    point = fitz.Point(x, y)
    page.insert_text(point, value, fontname=FONT_RESOURCES[style],
                     fontfile=str(font_path), fontsize=fontsize, color=(0, 0, 0),
                     morph=(point, fitz.Matrix(scale, 1)) if scale < 1 else None)


def print_field(page, name, rect, value):
    pi = page.number
    x, width = rect.x0 + 2.7, rect.width - 3
    center = False
    if pi == 0:
        style = "serif"
        size = 11.35 if name.startswith("obra_") else 11.62
        y = {"empresa_nombre": 265.21, "empresa_rut": 286.55,
             "representante_nombre": 345., "representante_rut": 371.02,
             "contrato_fecha_inicio": 412.8, "especialidad": 455.49,
             "empresa_correo": 476.38, "empresa_telefono": 497.72,
             "empresa_direccion": 519.07, "obra_nombre": 549.5, "obra_direccion": 563.12}[name]
    elif pi == 1:
        style, size = "sans", 9.99
        y = 203.45 if name in ("obra_nombre", "fecha_induccion") else 215.26
    elif pi == 2:
        style, size = "sans", 11.81
        y = {"empresa_nombre": 307.9, "representante_nombre": 427.79,
             "representante_rut": 454.13, "fecha_recepcion_reglamento": 480.47}[name] - .5
    elif pi == 3:
        if name in ("empresa_nombre", "empresa_rut"):
            style, size, y = "sans", 10.9, 281.1
        else:
            style, size = "serif", 11.81
            y = {"representante_nombre": 336.05, "representante_rut": 336.05,
                 "especialidad": 356.04, "representante_especial_nombre": 396.91,
                 "representante_especial_rut": 417.8}[name] - .5
            if name == "representante_especial_nombre":
                x += 3
                width -= 3
    elif pi == 4:
        y = min((305.17, 336.96, 435.05, 462.3, 515.89), key=lambda v: abs(v - rect.y1))
        style, size = "sans", 13.62 if y < 400 else 11.81
        if y >= 400:
            x += 4
            width -= 4
    elif pi == 5:
        style, size = "sans", 12.26
        y = min((392.37, 422.34, 451.4, 480.47, 522.25), key=lambda v: abs(v - rect.y1)) - .5
    elif 6 <= pi <= 10:
        style = "sans"
        y, size = {"trabajador_nombre": (352.404, 10.378), "trabajador_rut": (380.56, 10.281),
                   "especialidad": (423.248, 10.019)}[name.split("_", 2)[2]]
        y -= .25
    elif pi == 11:
        style, size = "sans", 9.99
        y = (197.09 if name in ("test_nombre", "test_rut") else 218.89) - .4
    elif pi == 12:
        style, size, y, center = "serif", 11.99, 646.5, True
        x, width = rect.x0, rect.width
    else:
        raise RuntimeError("Campo de inducción fuera de su página esperada.")
    print_value(page, x, y, value, size, style, width, center=center, label=name)


def print_pts_date(page, current_date):
    # The previous master had a literal 202... and three widget fragments.
    # Replace only that region with a complete date (including future years).
    page.add_redact_annot(fitz.Rect(178.8, 547., 374., 570.5), fill=(1, 1, 1), cross_out=False)
    page.apply_redactions(images=0, graphics=2, text=0)
    page.draw_line((180.7, 566.75), (327.8, 566.75), color=(0, 0, 0), width=1)
    print_value(page, 183.3, 564.027, current_date, 9.84, "sans", 144, label="fecha de recepción")


def print_induction_header(page, values):
    # The printed paragraph identifies the representative in the header; the
    # source table omitted that row. Extend it into the existing white space.
    for x in (66.3, 203.4, 400.4, 442.2, 551.2):
        page.draw_line((x, 218.), (x, 230.), color=(0, 0, 0), width=.8)
    page.draw_line((66.3, 230.), (551.2, 230.), color=(0, 0, 0), width=.8)
    print_value(page, 71.73, 227.2, "REPRESENTANTE LEGAL", 9.1, "bold", 130)
    print_value(page, 411.05, 227.2, "RUT", 9.1, "bold", 30)
    print_value(page, 207.9, 227.2, values["representante_nombre"], 9.99, "sans", 191,
                label="representante legal")
    print_value(page, 445.8, 227.2, values["representante_rut"], 9.99, "sans", 103,
                label="RUT representante legal")


def render_contractor_induction(company, site_name, site_address, today: date, *,
                                special_name="", special_rut="") -> bytes:
    values = {widget: company[key].strip() for key, widget in FIELDS.items()}
    current_date = today.strftime("%d-%m-%Y")
    if not site_name.strip() or not site_address.strip() or not all(values.values()):
        raise InductionDataError("Completa los datos obligatorios y la dirección de obra en Configuración de JAVIERA.")
    values.update(obra_nombre=site_name.strip(), obra_direccion=site_address.strip(),
                  contrato_fecha_inicio=current_date, fecha_induccion=current_date,
                  fecha_recepcion_reglamento=current_date, fecha_recepcion_programa=current_date,
                  fecha_recepcion_evaluacion=current_date, test_nombre=values["representante_nombre"],
                  test_rut=values["representante_rut"], test_fecha=current_date)
    if bool(special_name.strip()) != bool(special_rut.strip()):
        raise InductionDataError("Completa nombre y RUT del representante especial o déjalo para completar manualmente.")
    if special_name.strip():
        values.update(representante_especial_nombre=special_name.strip(),
                      representante_especial_rut=special_rut.strip())
    for idx in range(1, 6):
        prefix = f"pts_{idx:02d}_"
        values.update({prefix + "trabajador_nombre": values["representante_nombre"],
                       prefix + "trabajador_rut": values["representante_rut"],
                       prefix + "especialidad": values["especialidad"]})

    # PDF widgets for known data are removed from both the page annotation
    # list and canonical AcroForm tree. Manual widgets remain exactly as in
    # the signed-off master. Values are real text with embedded native fonts.
    automated = set(values) | DATE_PARTS
    with fitz.open(TEMPLATE) as doc:
        if doc.page_count != 13:
            raise RuntimeError("El formato maestro de inducción no tiene 13 páginas.")
        roots_kind, roots_raw = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")
        if roots_kind != "array":
            raise RuntimeError("Falta el árbol del formulario maestro.")
        roots = [int(x) for x in re.findall(r"(\d+)\s+0\s+R", roots_raw)]
        names = {xref: doc.xref_get_key(xref, "T")[1] for xref in roots}
        if not automated.issubset(set(names.values())):
            raise RuntimeError("Faltan campos esperados en el formato maestro de inducción.")
        seen = set()
        for page in doc:
            widgets = list(page.widgets())
            positions = [(w.field_name, fitz.Rect(w.rect)) for w in widgets if w.field_name in values]
            for widget in widgets:
                if widget.field_name in automated:
                    seen.add(widget.field_name)
                    page.delete_widget(widget)
            if 6 <= page.number <= 10:
                print_pts_date(page, current_date)
            for name, rect in positions:
                print_field(page, name, rect, values[name])
            if page.number == 1:
                print_induction_header(page, values)
        if seen != automated:
            raise RuntimeError("Faltan campos esperados en las páginas de inducción.")
        manual_roots = " ".join(f"{xref} 0 R" for xref in roots if names[xref] not in automated)
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{manual_roots}]")
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/NeedAppearances", "false")
        return doc.tobytes(garbage=3, deflate=True)
