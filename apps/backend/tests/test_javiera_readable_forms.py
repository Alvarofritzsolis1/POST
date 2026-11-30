"""Reviewed declaration/EPP widths and induction page boundaries, synthetic only."""
import io
import shutil
from xml.etree import ElementTree as ET

import fitz
import pytest
from openpyxl import Workbook
from openpyxl.styles import Font

from app.javiera_excel import Q, DOC_SHEETS, protect_induction_evaluation_header, set_text, cell_text
from app.javiera_workbook import cached_pdf, readable_form_profile
from test_javiera_2024_all_documents import complete_data


def wide_form(code, *, extra=False):
    book = Workbook()
    book.active.title = "Datos Contrato"
    book.create_sheet("GALANT Datos")
    book.create_sheet("MATRIZ IRL")
    sheet = book.create_sheet(DOC_SHEETS[code])
    if code == "sworn_declaration":
        sheet.print_area = "A1:S35"
        sheet.column_dimensions["A"].width = 104
        for col in "BCDEFGHIJKLMNOPQRS":
            sheet.column_dimensions[col].width = 12
        sheet["A1"] = "DECLARACION SINTETICA"
        sheet.merge_cells("A1:A2")
        sheet["A4"] = '=\"YO, \" & \'Datos Contrato\'!C7 & \" RUT \" & \'Datos Contrato\'!C8 & \" EMPRESA \" & \'Datos Contrato\'!C5 & \" RUT EMPRESA \" & \'Datos Contrato\'!C6'
        sheet["A5"] = "CLAUSULA SINTETICA QUE DEBE CONSERVARSE. " * 8
        sheet["A15"] = "FIRMA REPRESENTANTE"
        sheet["A16"] = "FIN DEL DOCUMENTO"
        if extra:
            sheet["B20"] = "NO EXCLUIR ESTE ANTECEDENTE"
    else:
        sheet.print_area = "A1:E30"
        for col in "ABCDE":
            sheet.column_dimensions[col].width = 35
        sheet.column_dimensions["D"].width = 8
        sheet["A2"] = "REGISTRO SINTETICO EPP"
        sheet.merge_cells("A2:E2")
        for ref, source in {"B4":"C17","D4":"C18","B7":"C5","D7":"C6"}.items():
            sheet[ref] = "='Datos Contrato'!" + source
        sheet.merge_cells("D4:E4")
        sheet.merge_cells("D7:E7")
        sheet["D11"] = "Cantidad"
        sheet["A9"] = "CLAUSULA SINTETICA QUE DEBE CONSERVARSE. " * 8
        sheet.merge_cells("A9:E9")
        sheet["B12"] = "Casco de Seguridad"
        sheet["A23"] = "FIRMA DE RECEPCION"
        sheet.merge_cells("A23:E23")
    for row in sheet:
        for cell in row:
            cell.font = Font(name="Arial", size=12)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


@pytest.mark.parametrize("code", ["sworn_declaration", "ppe_delivery"])
@pytest.mark.skipif(shutil.which("libreoffice") is None, reason="Requiere Calc real")
def test_reviewed_forms_print_complete_readable_text(code, tmp_path):
    data = complete_data(code)
    pdf, report = cached_pdf(wide_form(code), code, data, "synthetic-forms", tmp_path, False)
    assert not report["quality"]["warnings"]
    assert all(p["min_font_pt"] >= 7 for p in report["quality"]["page_details"])
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
        assert text.count("CLAUSULA SINTETICA QUE DEBE CONSERVARSE.") == 8
        assert data["employer"]["name"] in text
        assert all(abs(p.rect.width - 595.28) < 1 for p in doc)
        if code == "ppe_delivery":
            assert data["worker"]["name"] in text and "FIRMA DE RECEPCION" in text
            spans = [s["text"].strip() for p in doc for b in p.get_text("dict")["blocks"]
                     for line in b.get("lines",[]) for s in line["spans"]]
            assert "Cantidad" in spans
        else:
            assert "FIN DEL DOCUMENTO" in text


def test_declaration_does_not_exclude_unreviewed_content():
    raw = wide_form("sworn_declaration", extra=True)
    assert readable_form_profile(raw, "sworn_declaration") == raw


def test_induction_protects_recognized_procedure_header_without_blank_page():
    root = ET.Element(Q("worksheet"))
    data = ET.SubElement(root, Q("sheetData"))
    row = ET.SubElement(data, Q("row"), {"r":"304"})
    cell = ET.SubElement(row, Q("c"), {"r":"A304","t":"inlineStr"})
    ET.SubElement(ET.SubElement(cell, Q("is")), Q("t")).text = "DECLARACIÓN Y ACUSO DE RECIBO DE PROCEDIMIENTOS DE TRABAJO SEGURO"
    ET.SubElement(root, Q("drawing"))
    assert protect_induction_evaluation_header(root, [])
    assert [b.get("id") for b in root.findall(".//" + Q("brk"))] == ["297"]
    assert not protect_induction_evaluation_header(root, [])


@pytest.mark.parametrize("occupied", [False, True])
def test_induction_spacer_keeps_title_below_header_without_overwriting_data(occupied):
    root = ET.Element(Q("worksheet"))
    ET.SubElement(root,Q("sheetData"))
    set_text(root,"A452","IDENTIFICACION PERSONAL")
    set_text(root,"A458","TEST DE APRENDIZAJE")
    set_text(root,"A470","ENFERMEDADES PROFESIONALES")
    if occupied:
        set_text(root,"A450","ANTECEDENTE QUE NO SE DEBE CAMBIAR")
    ET.SubElement(root,Q("drawing"))
    assert protect_induction_evaluation_header(root,[])
    row = root.find(".//"+Q("row")+"[@r='450']")
    if occupied:
        assert row.get("ht") is None
        assert cell_text(row.find(Q("c")),[]) == "ANTECEDENTE QUE NO SE DEBE CAMBIAR"
    else:
        assert row.get("ht") == "40"
    assert not protect_induction_evaluation_header(root,[])
