"""Conservative, local PDF checks. A pass is not a certification of layout fidelity."""
from __future__ import annotations

from datetime import date
import re

import fitz

# Match complete tokens, never the tail of another date (e.g. 1/11 in 11/11).
_DATE = re.compile(
    r"(?<![\d/.-])(?:(?P<y>\d{4})\s*[-/.]\s*(?P<m>\d{1,2})\s*[-/.]\s*(?P<d>\d{1,2})|"
    r"(?P<dd>\d{1,2})\s*[-/.]\s*(?P<mm>\d{1,2})\s*[-/.]\s*(?P<yy>\d{4}))(?![\d/.-])"
)


QUALITY_REVISION = "pdf-print-review-v7"
_MONTHS = {name: i for i, name in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"), 1)}
_MONTHS["setiembre"] = 9
_WORD_DATE = re.compile(r"(?<!\w)(\d{1,2})\s+de\s+(" + "|".join(_MONTHS) + r")\s+de(?:l)?\s+(\d{4})(?!\w)", re.I)


def printed_dates(text: str) -> set[date]:
    result = set()
    for match in _DATE.finditer(text):
        groups = match.groupdict()
        try:
            result.add(date(int(groups["y"] or groups["yy"]),
                            int(groups["m"] or groups["mm"]),
                            int(groups["d"] or groups["dd"])))
        except ValueError:
            continue
    for match in _WORD_DATE.finditer(text):
        try:
            result.add(date(int(match[3]), _MONTHS[match[2].casefold()], int(match[1])))
        except ValueError:
            continue
    return result


def verify_irl_event_date(raw: bytes, expected: str) -> None:
    """Positive check for the reviewed IRL header A9, not a global date match."""
    from .javiera_excel import LayoutError
    try:
        wanted = date.fromisoformat(expected)
    except (TypeError, ValueError):
        raise LayoutError("La fecha efectiva del IRL (Datos Contrato!C40) no es válida") from None
    try:
        with fitz.open(stream=raw, filetype="pdf") as document:
            if not document.page_count or document.is_encrypted:
                raise LayoutError("No se puede verificar la fecha efectiva del IRL")
            header = document[0].get_text()
    except (RuntimeError, ValueError):
        raise LayoutError("No se puede leer la primera página del IRL") from None
    # The original formula prints FECHA: d/m/yyyy. Do not accept a date
    # elsewhere in the body, or a date that belongs to a different label.
    labels = re.findall(r"(?im)^\s*FECHA\s*:\s*(\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{4})(?![\d/.-])", header)
    if len(labels) != 1 or printed_dates(labels[0]) != {wanted}:
        raise LayoutError("La fecha impresa del IRL (A9) no coincide de forma inequívoca con Datos Contrato!C40")


def inspect_pdf(raw: bytes, *, expected_size: tuple[float, float] | None = None) -> dict:
    """Check every page from the actual PDF, preserving its paper dimensions.

    Rendering is bounded, does not expose document text or keep page images.
    Small text is a review warning, not proof of clipping or bad formatting.
    """
    from .javiera_excel import LayoutError

    warnings = []
    sizes = []
    page_details = []
    if not raw.startswith(b"%PDF-"):
        raise LayoutError("El motor no devolvió un archivo PDF válido")
    try:
        document = fitz.open(stream=raw, filetype="pdf")
    except (RuntimeError, ValueError):
        raise LayoutError("El PDF está dañado o no se puede abrir") from None
    with document:
        if document.is_repaired:
            raise LayoutError("El PDF está dañado y requiere reparación")
        if not 1 <= document.page_count <= 120:
            raise LayoutError("Cantidad de páginas fuera del límite")
        if document.is_encrypted:
            raise LayoutError("PDF cifrado no verificable")
        for number, page in enumerate(document, 1):
            rect = page.rect
            sizes.append([round(rect.width, 2), round(rect.height, 2)])
            if rect.is_empty or rect.is_infinite:
                raise LayoutError(f"Dimensiones inválidas en página {number}")
            if expected_size and any(abs(actual - expected) > 2 for actual, expected in zip((rect.width, rect.height), expected_size)):
                raise LayoutError(f"Página {number}: tamaño de papel distinto del perfil de impresión")
            for block in page.get_text("blocks"):
                bounds = fitz.Rect(block[:4]) * page.rotation_matrix
                if (bounds.x0 < rect.x0 - 1 or bounds.y0 < rect.y0 - 1 or
                        bounds.x1 > rect.x1 + 1 or bounds.y1 > rect.y1 + 1):
                    raise LayoutError(f"Contenido fuera de la página {number}")
            scale = min(2.0, 1600 / max(rect.width, rect.height))
            rendered = page.get_pixmap(matrix=fitz.Matrix(scale, scale),
                                       colorspace=fitz.csGRAY, alpha=False)
            if not rendered.samples or min(rendered.samples) >= 250:
                raise LayoutError(f"Página {number} visualmente vacía")
            blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
            spans = [span for block in blocks for line in block.get("lines", [])
                     for span in line.get("spans", []) if span["text"].strip()]
            min_font = min((span["size"] for span in spans), default=None)
            if min_font is not None and min_font < 7:
                warnings.append(f"Página {number}: revisar legibilidad de texto inferior a 7 pt.")
            bounds = [fitz.Rect(span["bbox"]) * page.rotation_matrix for span in spans]
            margins = None
            if bounds:
                margins = [min(b.x0 - rect.x0 for b in bounds),
                           min(b.y0 - rect.y0 for b in bounds),
                           min(rect.x1 - b.x1 for b in bounds),
                           min(rect.y1 - b.y1 for b in bounds)]
                if min(margins) < 9:
                    warnings.append(f"Página {number}: texto muy próximo al borde; revisar márgenes de la impresora.")
            # Geometric overlaps are potential defects, not proof of visual collision.
            candidates = sorted(zip(bounds, (s["text"] for s in spans)), key=lambda item: item[0].y0)
            overlaps = False
            active = []
            for box, value in candidates:
                active = [(other, text) for other, text in active if other.y1 > box.y0]
                for other, text in active:
                    if value == text or box.is_empty or other.is_empty:
                        continue
                    intersection = box & other
                    if (not intersection.is_empty and
                        intersection.get_area() >= 0.55 * min(box.get_area(), other.get_area())):
                        overlaps = True
                        break
                if overlaps:
                    break
                active.append((box, value))
            if overlaps:
                warnings.append(f"Página {number}: posible superposición de texto; revisar visualmente.")
            page_details.append({"page": number, "size_pt": sizes[-1],
                                 "min_font_pt": round(min_font, 2) if min_font is not None else None,
                                 "text_margins_pt": [round(v, 2) for v in margins] if margins else None,
                                 "possible_overlap": overlaps})
        return {"pages": document.page_count, "page_sizes": sizes,
                "rendered_pages": document.page_count, "warnings": warnings,
                "page_details": page_details,
                "paper_profile_checked": expected_size is not None,
                "revision": QUALITY_REVISION}


def verify_irl_print_layout(raw: bytes) -> bool:
    """Block unreadable body text and text crossing the IRL header border."""
    from .javiera_excel import LayoutError
    try:
        document = fitz.open(stream=raw, filetype="pdf")
    except (OSError, RuntimeError, ValueError):
        raise LayoutError("No se pudo comprobar la integridad del IRL") from None
    with document:
        if document.is_encrypted or document.is_repaired or not document.page_count:
            raise LayoutError("No se pudo comprobar la integridad del IRL")
        for number, page in enumerate(document, 1):
            spans = [span for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
                     for line in block.get("lines", []) for span in line.get("spans", []) if span["text"].strip()]
            header_bottom = 0.0
            text = " ".join(page.get_text().split())
            if "DEPARTAMENTO DE" in text and "DPR-IRL" in text:
                borders = sorted({round(item["rect"].y0, 1) for item in page.get_drawings()
                                  if item["type"] == "s" and item["rect"].width > page.rect.width * 0.75
                                  and item["rect"].height < 1 and 10 < item["rect"].y0 < 120})
                if len(borders) >= 2:
                    top, header_bottom = borders[:2]
                    if any(top < span["bbox"][1] < header_bottom - 1 and span["bbox"][3] > header_bottom + 1 for span in spans):
                        raise LayoutError(f"Página {number}: texto superpuesto al borde del encabezado IRL. Revisa la distribución de filas del Excel.")
            active = []
            for span in sorted(spans, key=lambda item: item["bbox"][1]):
                box = fitz.Rect(span["bbox"])
                active = [other for other in active if other[0].y1 > box.y0]
                for other, text in active:
                    intersection = box & other
                    if (span["text"] != text and not box.is_empty and not other.is_empty
                            and not intersection.is_empty
                            and intersection.get_area() >= 0.55 * min(box.get_area(), other.get_area())):
                        raise LayoutError(f"Página {number}: superposición de texto en el IRL. Revisa las alturas de las filas del Excel.")
                active.append((box, span["text"]))
            if any(span["size"] < 6.9 and span["bbox"][1] >= header_bottom and len(span["text"].strip()) >= 8 for span in spans):
                raise LayoutError(f"Página {number}: texto del IRL inferior a 7 puntos. La escala de impresión requiere corrección antes de emitir.")
    return True
