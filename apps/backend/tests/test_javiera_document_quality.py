from datetime import date

import fitz
import pytest

from app.javiera_document_quality import inspect_pdf, printed_dates
from app.javiera_excel import LayoutError


def make_pdf(*, blank=False, small=False, rotated=False):
    with fitz.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((50, 70), "Documento sintetico", fontsize=6 if small else 12)
        if rotated:
            page.set_rotation(90)
        if blank:
            doc.new_page(width=595, height=842)
        return doc.tobytes()


def test_exact_dates():
    assert printed_dates("11/11/2026, 2-11-2026; 2026.11.29; 31/02/2026") == {
        date(2026, 11, 11), date(2026, 11, 2), date(2026, 11, 29)
    }


def test_real_pdf_preserves_original_paper_and_checks_all_pages():
    report = inspect_pdf(make_pdf())
    assert report == {"pages": 1, "page_sizes": [[612.0, 792.0]],
                      "rendered_pages": 1, "warnings": []}


def test_blank_final_page_is_blocked():
    with pytest.raises(LayoutError, match="Página 2 visualmente vacía"):
        inspect_pdf(make_pdf(blank=True))


def test_small_font_warns_without_claiming_failure():
    assert len(inspect_pdf(make_pdf(small=True))["warnings"]) == 1


def test_rotated_page_uses_actual_dimensions():
    assert inspect_pdf(make_pdf(rotated=True))["page_sizes"] == [[792.0, 612.0]]
