"""The supplied RIHS master: immutable body, company identity only.

The source expressly covers employers with fewer than ten employees.  It is
not a substitute for a site-specific applicable regulation or legal review.
"""
from __future__ import annotations

from pathlib import Path
import re
from hashlib import sha256
import fitz

from .javiera_logic import rut_valid

SOURCE = Path(__file__).parent / "templates" / "rihs_maestro.pdf"
PAGE_COUNT = 109
FIELDS = {"[RAZON SOCIAL]": "name", "[RUBRO]": "specialty",
          "[RUT EMPRESA]": "rut", "[DOMICILIO]": "address",
          "[CORREO ELECTRONICO]": "email"}
FONT = fitz.Font("helv")
BOLD = fitz.Font("hebo")
SERIF = fitz.Font("tiro")
SERIF_BOLD = fitz.Font("tibo")
OTHER_MEASURES_MARKER = "Especificar aquí"
OTHER_MEASURES_PAGE = 74
CONTACT_PAGE = 71
CONTACT_MARKER = "FELIPE ANDRES HENRIQUEZ CARTES"
BODY_REFERENCE = "(identificada en portada)"
INLINE_REFERENCE = "contratista identificada en portada"


def _wrapped(text, font, size, width):
    """Break at word boundaries, and split only words wider than the row."""
    lines, current = [], ""
    for word in text.split():
        if current and font.text_length(current + " " + word, fontsize=size) <= width:
            current += " " + word
            continue
        if current:
            lines.append(current)
        current = ""
        for char in word:
            if current and font.text_length(current + char, fontsize=size) > width:
                lines.append(current)
                current = ""
            current += char
    if current:
        lines.append(current)
    return lines


def _line(page, text, x, y, right, *, size=11, fontname="helv", align="left"):
    font = fitz.Font(fontname)
    width = font.text_length(text, fontsize=size)
    if width > right - x + .01:
        raise ValueError("Un dato excede el área de impresión.")
    left = x if align == "left" else right-width if align == "right" else (x+right-width)/2
    page.insert_text((left, y), text, fontname=fontname, fontsize=size, color=(0, 0, 0))


def _block(page, text, x, y, right, *, max_lines, size=11, fontname="helv", align="left", max_height=50):
    font = fitz.Font(fontname)
    for point in range(size, 8, -1):
        lines = _wrapped(text, font, point, right-x)
        if len(lines) <= max_lines and (len(lines)-1)*(point+1) <= max_height:
            for i, line in enumerate(lines):
                _line(page, line, x, y+i*(point+1), right, size=point,
                      fontname=fontname, align=align)
            return
    raise ValueError("Un dato excede el área de impresión.")


def _header(page, name):
    _line(page, "CONTRATISTA", 85, 29, 527, size=9, fontname="tiro", align="right")
    _block(page, name, 85, 42, 527, max_lines=5, size=11,
           fontname="tiro", align="right", max_height=40)


def _body_value(value, width, inline):
    # The full legal identity appears on the cover and every header. Where
    # an inline placeholder is too short, identify the same entity by an
    # explicit reference rather than shrink, truncate, or obscure an article.
    if FONT.text_length(value, fontsize=11) <= width:
        return value, 11
    if FONT.text_length(value, fontsize=9) <= width:
        return value, 9
    reference = INLINE_REFERENCE if inline else BODY_REFERENCE
    for size in (11, 10, 9):
        if FONT.text_length(reference, fontsize=size) <= width:
            return reference, size
    raise ValueError("No se pudo identificar la empresa en el texto del reglamento.")

def _identity(values):
    names = ("name", "rut", "specialty", "address", "email", "administrator")
    data = {key: str(values.get(key) or "").strip() for key in names}
    for key, value in data.items():
        if not value or len(value) > 240 or any(ord(c) < 32 or ord(c) > 255 for c in value):
            raise ValueError("Completa los datos de empresa con texto compatible y sin saltos de línea.")
    if not rut_valid(data["rut"]):
        raise ValueError("El RUT de la empleadora no es válido.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", data["email"]):
        raise ValueError("El correo de la empleadora no es válido.")
    measures = str(values.get("other_measures") or "").strip()
    if not 2 <= len(measures) <= 60 or any(ord(c) < 32 or ord(c) > 255 for c in measures) or measures.casefold() in {"especificar aquí", "pendiente", "por completar"}:
        raise ValueError("Indica otras medidas de prevención (máximo 60 caracteres) o escribe Ninguna adicional si corresponde.")
    if BOLD.text_length(measures, fontsize=10) > 344:
        raise ValueError("El texto de otras medidas no cabe en la fila del reglamento; usa una descripción más breve.")
    data["other_measures"] = measures
    contact = str(values.get("complaint_contact") or "").strip()
    if (not 2 <= len(contact) <= 120 or any(ord(c) < 32 or ord(c) > 255 for c in contact)
            or contact.casefold() in {"pendiente", "por completar", "no aplica", "ninguno"}):
        raise ValueError("Identifica a la persona designada para la prevención y recepción de denuncias.")
    data["complaint_contact"] = contact
    return data


def source_fingerprint():
    return sha256(SOURCE.read_bytes()).hexdigest()


def render_regulation(values, *, fewer_than_ten: bool):
    """Generate a complete PDF without altering any article or recording receipt."""
    if fewer_than_ten is not True:
        raise ValueError("El reglamento maestro solo aplica a empresas con menos de diez trabajadores.")
    data = _identity(values)
    with fitz.open(SOURCE) as original:
        if len(original) != PAGE_COUNT:
            raise ValueError("El reglamento maestro no coincide con el documento íntegro.")
        replacements = {}
        measure_rect = None
        contact_rects = []
        for index, page in enumerate(original):
            if index == 0:
                continue
            changes = []
            if index == OTHER_MEASURES_PAGE:
                matches = page.search_for(OTHER_MEASURES_MARKER)
                if len(matches) != 1:
                    raise ValueError("El campo de medidas adicionales del reglamento maestro cambió.")
                measure_rect = matches[0]
                page.add_redact_annot(measure_rect, fill=None)
            if index == CONTACT_PAGE:
                contact_rects = page.search_for(CONTACT_MARKER)
                if len(contact_rects) != 2:
                    raise ValueError("El campo de responsable del reglamento maestro cambió.")
                for rect in contact_rects:
                    page.add_redact_annot(rect, fill=None)
            for token, key in FIELDS.items():
                for rect in page.search_for(token):
                    page.add_redact_annot(rect, fill=None)
                    if rect.y0 >= 90:
                        # The source name markers are on a dedicated line.
                        right = 527
                        for word in page.get_text("words"):
                            if word[0] >= rect.x1 + .5 and word[1] < rect.y1 and word[3] > rect.y0:
                                right = min(right, word[0]-.5)
                        changes.append((rect, data[key], right, False))
            for rect in page.search_for("EMPRESA CONTRATISTA XXXXX"):
                page.add_redact_annot(rect, fill=None)
                changes.append((rect, data["name"], rect.x1, True))
            for rect in page.search_for("CONTRATISTA"):
                if rect.y0 < 90:
                    page.add_redact_annot(rect, fill=None)
            page.apply_redactions(images=0, graphics=0, text=0)
            replacements[index] = changes
        source_bytes = original.tobytes(garbage=4, deflate=True)
    with fitz.open(stream=source_bytes, filetype="pdf") as source, fitz.open() as output:
        page = output.new_page(width=612, height=792)
        _header(page, data["name"])
        _line(page, "REGLAMENTO INTERNO DE", 72, 170, 540, size=25, fontname="tiro", align="center")
        _line(page, "HIGIENE Y SEGURIDAD", 72, 202, 540, size=25, fontname="tiro", align="center")
        _line(page, "(PARA EMPRESAS CON MENOS DE 10 TRABAJADORES)", 72, 234, 540, size=11, fontname="hebo", align="center")
        labels = (("EMPRESA CONTRATISTA:", "name"), ("RUBRO:", "specialty"),
                  ("RUT EMPRESA:", "rut"), ("DIRECCIÓN:", "address"),
                  ("ORGANISMO ADMINISTRADOR LEY 16.744", "administrator"),
                  ("CORREO ELECTRÓNICO:", "email"))
        for i, (label, key) in enumerate(labels):
            y = 275+i*69
            _line(page, label, 85, y, 527, size=10, fontname="tiro")
            _block(page, data[key], 85, y+13, 527, max_lines=5, size=12, fontname="tibo", max_height=44)
        _line(page, "Las referencias a la contratista identificada en portada corresponden a esta empresa.",
              85, 727, 527, size=9)
        _line(page, "1", 85, 773, 527, size=10, align="right")
        for index in range(1, len(source)):
            source_page = source[index]
            page = output.new_page(width=source_page.rect.width, height=source_page.rect.height)
            page.show_pdf_page(page.rect, source, index)
            _header(page, data["name"])
            if index == OTHER_MEASURES_PAGE:
                if measure_rect is None:
                    raise ValueError("Falta el campo de medidas adicionales.")
                _line(page, data["other_measures"], measure_rect.x0, measure_rect.y1-2.7,
                      measure_rect.x0+344, size=10, fontname="hebo")
            if index == CONTACT_PAGE:
                for rect in contact_rects:
                    for size in (11, 10, 9):
                        if FONT.text_length(data["complaint_contact"], fontsize=size) <= 527 - rect.x0:
                            _line(page, data["complaint_contact"], rect.x0, rect.y1-2.7, 527, size=size)
                            break
                    else:
                        raise ValueError("El nombre del responsable no cabe en la línea del reglamento.")
            for rect, val, right, inline in replacements[index]:
                printed, size = _body_value(val, right-rect.x0, inline)
                _line(page, printed, rect.x0, rect.y1-2.7, right, size=size)
        output.set_metadata({"title": "Reglamento interno de higiene y seguridad"})
        from .javiera_paper import normalize_letter_pages
        normalize_letter_pages(output)
        return output.tobytes(garbage=4, deflate=True)

