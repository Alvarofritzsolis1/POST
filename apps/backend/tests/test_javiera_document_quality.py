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
    assert report["pages"] == report["rendered_pages"] == 1
    assert report["page_sizes"] == [[612.0, 792.0]]
    assert report["warnings"] == []
    assert report["page_details"][0]["min_font_pt"] == 12
    assert not report["paper_profile_checked"]


def test_blank_final_page_is_blocked():
    with pytest.raises(LayoutError, match="Página 2 visualmente vacía"):
        inspect_pdf(make_pdf(blank=True))


def test_small_font_warns_without_claiming_failure():
    assert len(inspect_pdf(make_pdf(small=True))["warnings"]) == 1


def test_rotated_page_uses_actual_dimensions():
    assert inspect_pdf(make_pdf(rotated=True))["page_sizes"] == [[792.0, 612.0]]


def test_reviewed_paper_size_is_enforced():
    assert inspect_pdf(make_pdf(), expected_size=(612, 792))["paper_profile_checked"]
    with pytest.raises(LayoutError, match="tamaño de papel"):
        inspect_pdf(make_pdf(), expected_size=(595, 842))


def test_dates_in_spanish_words():
    assert printed_dates("Fecha: 29 de noviembre de 2026") == {date(2026, 11, 29)}


def test_overlap_and_tight_margin_are_review_warnings():
    with fitz.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((5, 100), "Primera frase", fontsize=12)
        page.insert_text((5, 100), "Segunda frase", fontsize=12)
        report = inspect_pdf(doc.tobytes())
    assert report["page_details"][0]["possible_overlap"]
    assert any("márgenes" in warning for warning in report["warnings"])
    assert any("superposición" in warning for warning in report["warnings"])


def test_invalid_pdf_is_a_layout_error():
    with pytest.raises(LayoutError, match="PDF"):
        inspect_pdf(b"not a PDF")


def test_irl_header_date_requires_correct_labeled_value_on_first_page():
    from app.javiera_document_quality import verify_irl_event_date
    def make_header(value):
        with fitz.open() as document:
            page = document.new_page()
            page.insert_text((50, 50), value)
            page.insert_text((50, 100), "Fecha contrato: 29/11/2026")
            return document.tobytes()
    verify_irl_event_date(make_header("FECHA: 29/11/2026"), "2026-11-29")
    with pytest.raises(LayoutError, match="C40"):
        verify_irl_event_date(make_header("FECHA: 28/11/2026"), "2026-11-29")
    with pytest.raises(LayoutError, match="C40"):
        verify_irl_event_date(make_header("IRL sin fecha efectiva"), "2026-11-29")
    with pytest.raises(LayoutError, match="C40"):
        verify_irl_event_date(make_header("FECHA: 29/11/2026\nFECHA: 28/11/2026"), "2026-11-29")


def test_print_scope_review_distinguishes_explicit_and_inferred_settings():
    import io
    from openpyxl import Workbook
    from app.javiera_workbook import print_scope_review
    book = Workbook()
    first = book.active
    first.title = "IRL"
    first["A1"] = "synthetic"
    first.print_area = "A1:D20"
    first.page_setup.paperSize = first.PAPERSIZE_LETTER
    second = book.create_sheet("PTS.")
    second["A1"] = "synthetic"
    buffer = io.BytesIO()
    book.save(buffer)
    actual = print_scope_review(buffer.getvalue(), ["IRL", "PTS."])
    assert actual[0]["explicit_area"] is True
    assert actual[0]["paper_code"] == "1"
    assert actual[1]["explicit_area"] is False
    assert actual[1]["paper_code"] is None


def test_missing_print_area_repair_keeps_merged_and_styled_cells():
    import io
    from zipfile import ZipFile
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from app.javiera_workbook import repair_missing_print_areas, print_scope_review
    book = Workbook()
    first = book.active
    first.title = "Contrato Imprimible"
    first["A1"] = "=1+1"
    first.merge_cells("B6:E8")
    first["F12"].font = Font(bold=True)
    second = book.create_sheet("PTS.")
    second["A1"] = "Synthetic approved scope"
    second.print_area = "A1:D10"
    buffer = io.BytesIO()
    book.save(buffer)
    raw = buffer.getvalue()
    repaired, changes = repair_missing_print_areas(raw, ["Contrato Imprimible", "PTS."])
    assert changes == [{"sheet": "Contrato Imprimible", "area": "$A$1:$F$12",
                        "method": "all_cells_and_merges", "requires_visual_review": True}]
    assert print_scope_review(repaired, ["Contrato Imprimible", "PTS."])[0]["explicit_area"]
    with ZipFile(io.BytesIO(raw)) as before, ZipFile(io.BytesIO(repaired)) as after:
        for name in before.namelist():
            if name != "xl/workbook.xml":
                assert before.read(name) == after.read(name), name
    assert repair_missing_print_areas(repaired, ["Contrato Imprimible", "PTS."]) == (repaired, [])


def test_missing_print_area_repair_skips_graphics_and_excessive_extent():
    import io
    from openpyxl import Workbook
    from openpyxl.chart import BarChart
    from app.javiera_workbook import repair_missing_print_areas
    book = Workbook()
    first = book.active
    first.title = "IRL"
    first["A1"] = 1
    first.add_chart(BarChart(), "E8")
    second = book.create_sheet("PTS.")
    second["A3000"] = "Outside repair limit"
    buffer = io.BytesIO()
    book.save(buffer)
    raw = buffer.getvalue()
    assert repair_missing_print_areas(raw, ["IRL", "PTS."]) == (raw, [])


@pytest.mark.parametrize("original_valid", [True, False])
def test_rejected_print_repair_revalidates_original_before_caching(monkeypatch, tmp_path, original_valid):
    import io
    from openpyxl import Workbook
    from app import javiera_layout_api, javiera_workbook

    source = Workbook()
    sheet = javiera_workbook.DOC_SHEETS["labor_contract"]
    source.active.title = sheet
    source.active["A1"] = "Documento sintetico"
    buffer = io.BytesIO()
    source.save(buffer)
    original = buffer.getvalue()
    attempts = []

    def convert(raw, *_args, **_kwargs):
        attempts.append(raw)
        repaired = javiera_workbook.print_scope_review(raw, [sheet])[0]["explicit_area"]
        return make_pdf(blank=repaired or not original_valid), {}

    monkeypatch.setattr(javiera_workbook, "fill_workbook", lambda raw, *_: raw)
    monkeypatch.setattr(javiera_workbook, "convert_pdf", convert)
    monkeypatch.setattr(javiera_layout_api, "source_leaks", lambda *_: [])
    args = (original, "labor_contract", {}, "org-1", tmp_path, False)

    if original_valid:
        _, report = javiera_workbook.cached_pdf(*args)
        assert report["quality"]["pages"] == 1
        assert report["quality"]["print_repairs"] == []
        assert not report["quality"]["print_scope"][0]["explicit_area"]
        assert any("Se descartó" in warning for warning in report["quality"]["warnings"])
        assert javiera_workbook.cached_pdf(*args)[1]["cache_hit"]
    else:
        with pytest.raises(LayoutError, match="Página 2 visualmente vacía"):
            javiera_workbook.cached_pdf(*args)
        assert not list(tmp_path.rglob("*.pdf"))

    assert len(attempts) == 2
    assert attempts[0] != original
    assert attempts[1] == original


def test_irl_blocks_unreadable_body_and_header_border_collision():
    from app.javiera_document_quality import verify_irl_print_layout
    with fitz.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.insert_text((30, 140), "Texto preventivo sintetico demasiado pequeno", fontsize=5.4)
        with pytest.raises(LayoutError, match="inferior a 7"):
            verify_irl_print_layout(doc.tobytes())
    with fitz.open() as doc:
        page = doc.new_page(width=612, height=792)
        page.draw_line((18, 50), (594, 50))
        page.draw_line((18, 95), (594, 95))
        page.insert_text((30, 70), "DEPARTAMENTO DE PREVENCION")
        page.insert_text((330, 85), "DPR-IRL-03")
        page.insert_text((30, 100), "Obligaciones preventivas sinteticas", fontsize=9)
        with pytest.raises(LayoutError, match="borde del encabezado"):
            verify_irl_print_layout(doc.tobytes())
