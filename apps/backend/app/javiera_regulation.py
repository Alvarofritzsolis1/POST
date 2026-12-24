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


def _line(page, text, x, y, right, *, size=11, bold=False, color=(.13, .17, .19), align_right=False):
    font = BOLD if bold else FONT
    width = font.text_length(text, fontsize=size)
    if width > right - x:
        size *= (right - x) / width
    if size < 8:
        raise ValueError("Un dato de empresa es demasiado extenso para imprimirlo con legibilidad.")
    width = font.text_length(text, fontsize=size)
    page.insert_text((right-width if align_right else x, y), text,
                     fontname="hebo" if bold else "helv", fontsize=size, color=color)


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
        for index, page in enumerate(original):
            if index == 0:
                continue
            changes = []
            for token, key in FIELDS.items():
                for rect in page.search_for(token):
                    page.add_redact_annot(rect, fill=None)
                    if rect.y0 >= 90:
                        changes.append((rect, data[key], 527))
            for rect in page.search_for("EMPRESA CONTRATISTA XXXXX"):
                page.add_redact_annot(rect, fill=None)
                changes.append((rect, data["name"], rect.x1))
            for rect in page.search_for("CONTRATISTA"):
                if rect.y0 < 90:
                    page.add_redact_annot(rect, fill=None)
            page.apply_redactions(images=0, graphics=0, text=0)
            replacements[index] = changes
        source_bytes = original.tobytes(garbage=4, deflate=True)
    with fitz.open(stream=source_bytes, filetype="pdf") as source, fitz.open() as output:
        page = output.new_page(width=612, height=792)
        page.draw_line((72, 91), (540, 91), color=(.13,.35,.33), width=1)
        _line(page, "CONTRATISTA", 72, 54, 200, size=10, bold=True)
        _line(page, data["name"], 205, 54, 540, size=11, bold=True, align_right=True)
        _line(page, "REGLAMENTO INTERNO DE", 72, 183, 540, size=25, bold=True)
        _line(page, "HIGIENE Y SEGURIDAD", 72, 216, 540, size=25, bold=True)
        _line(page, "(PARA EMPRESAS CON MENOS DE 10 TRABAJADORES)", 72, 249, 540, size=11, bold=True)
        labels = (("EMPRESA CONTRATISTA:", "name"), ("RUBRO:", "specialty"),
                  ("RUT EMPRESA.", "rut"), ("DIRECCION:", "address"),
                  ("ORGANISMO ADMINISTRADOR LEY 16.744", "administrator"),
                  ("CORREO ELECTRONICO:", "email"))
        for i, (label, key) in enumerate(labels):
            y = 326+i*57
            _line(page, label, 72, y, 540, size=10, bold=True, color=(.13,.35,.33))
            _line(page, data[key], 72, y+21, 540, size=13)
        _line(page, "1", 72, 773, 540, size=10, align_right=True)
        for index in range(1, len(source)):
            source_page = source[index]
            page = output.new_page(width=source_page.rect.width, height=source_page.rect.height)
            page.show_pdf_page(page.rect, source, index)
            _line(page, "CONTRATISTA", 85, 48, 200, size=9, bold=True)
            _line(page, data["name"], 205, 48, 527, size=11, bold=True, align_right=True)
            page.draw_line((85, 61), (527, 61), color=(.13,.35,.33), width=.5)
            for rect, val, right in replacements[index]:
                _line(page, val, rect.x0, rect.y1-2.7, right, size=11)
        output.set_metadata({"title": "Reglamento interno de higiene y seguridad"})
        return output.tobytes(garbage=4, deflate=True)
