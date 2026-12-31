"""Normalize generated Letter-format PDFs to A4 without rasterization or loss of form fields."""
import fitz

A4 = (595.2756, 841.8898)
LETTER = (612.0, 792.0)
SCALE = A4[0] / LETTER[0]
OFFSET = (A4[1] - LETTER[1] * SCALE) / 2


def letter_rect_to_a4(rect):
    return fitz.Rect(rect.x0 * SCALE, rect.y0 * SCALE + OFFSET,
                     rect.x1 * SCALE, rect.y1 * SCALE + OFFSET)


def normalize_letter_pages(doc):
    """Scale the PDF content and widget coordinates together, preserving AcroForm."""
    for page in doc:
        if abs(page.rect.width - A4[0]) < 1 and abs(page.rect.height - A4[1]) < 1:
            continue
        if (page.rotation or page.rect != fitz.Rect(0, 0, *LETTER)
                or page.mediabox != page.rect or page.cropbox != page.rect):
            raise ValueError("Formato de página inesperado; no se puede adaptar a A4 sin pérdida.")
        # Our generated pages have no link or non-widget annotations. Reject
        # unknown geometry rather than silently misaligning its coordinates.
        if page.get_links() or list(page.annots() or []):
            raise ValueError("Anotación no compatible con la adaptación A4.")
        widgets = [(widget.xref, letter_rect_to_a4(widget.rect))
                   for widget in page.widgets() or []]
        page.wrap_contents()
        contents = page.get_contents()
        prefix, suffix = doc.get_new_xref(), doc.get_new_xref()
        for xref, data in ((prefix, f"q {SCALE:.10f} 0 0 {SCALE:.10f} 0 {OFFSET:.10f} cm\n".encode()),
                           (suffix, b"\nQ\n")):
            doc.update_object(xref, "<<>>")
            doc.update_stream(xref, data)
        doc.xref_set_key(page.xref, "Contents", "[" + " ".join(
            f"{xref} 0 R" for xref in [prefix, *contents, suffix]) + "]")
        page.set_mediabox(fitz.Rect(0, 0, *A4))
        for xref, rect in widgets:
            # Existing appearance streams are mapped automatically to /Rect;
            # do not recreate widgets or change field names, values or parents.
            doc.xref_set_key(xref, "Rect", f"[{rect.x0:.6f} {A4[1]-rect.y1:.6f} "
                             f"{rect.x1:.6f} {A4[1]-rect.y0:.6f}]")
