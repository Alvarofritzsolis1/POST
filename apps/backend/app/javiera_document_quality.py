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
    return result


def inspect_pdf(raw: bytes) -> dict:
    """Check every page from the actual PDF, preserving its paper dimensions.

    Rendering is bounded, does not expose document text or keep page images.
    Small text is a review warning, not proof of clipping or bad formatting.
    """
    from .javiera_excel import LayoutError

    warnings = []
    sizes = []
    with fitz.open(stream=raw, filetype="pdf") as document:
        if not 1 <= document.page_count <= 120:
            raise LayoutError("Cantidad de páginas fuera del límite")
        if document.is_encrypted:
            raise LayoutError("PDF cifrado no verificable")
        for number, page in enumerate(document, 1):
            rect = page.rect
            sizes.append([round(rect.width, 2), round(rect.height, 2)])
            if rect.is_empty or rect.is_infinite:
                raise LayoutError(f"Dimensiones inválidas en página {number}")
            for block in page.get_text("blocks"):
                bounds = fitz.Rect(block[:4]) * page.rotation_matrix
                if (bounds.x0 < rect.x0 - 1 or bounds.y0 < rect.y0 - 1 or
                        bounds.x1 > rect.x1 + 1 or bounds.y1 > rect.y1 + 1):
                    raise LayoutError(f"Contenido fuera de la página {number}")
            scale = min(1.0, 1200 / max(rect.width, rect.height))
            rendered = page.get_pixmap(matrix=fitz.Matrix(scale, scale),
                                       colorspace=fitz.csGRAY, alpha=False)
            if not rendered.samples or min(rendered.samples) >= 250:
                raise LayoutError(f"Página {number} visualmente vacía")
            blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
            if any(span["size"] < 7 and span["text"].strip()
                   for block in blocks for line in block.get("lines", [])
                   for span in line.get("spans", [])):
                warnings.append(f"Página {number}: revisar legibilidad de texto inferior a 7 pt.")
        return {"pages": document.page_count, "page_sizes": sizes,
                "rendered_pages": document.page_count, "warnings": warnings}
