"""Regresión: impresión IRL según fórmulas de la plantilla, no filas fijas.

Verifica maquetas antiguas, del Excel fuente y de la revisión del usuario.
Los ejemplos utilizan únicamente datos sintéticos.
"""
import io
import re
import shutil
from xml.etree import ElementTree as ET

import pytest
from openpyxl import load_workbook

from app.javiera_excel import LayoutError, Q
from app.javiera_workbook import irl_risk_print_rows, irl_continuations, irl_letter_profile, read_sheet
from test_javiera_workbook import master


SOURCE_LAYOUT = (40, 42, 44, 46, 48, 50, 52, 54, 56, 63, 65, 67)
CURRENT_LAYOUT = (39, 41, 43, 45, 47, 49, 52, 54, 56, 63, 65, 67)
REPORTED_LAYOUT = tuple(range(45, 69, 2))


def test_reviewed_irl_letter_profile_fits_width_on_calc_25():
    # Fixed 96% alone produced two physical pages per section on the private
    # LibreOffice 25.2 service. The front and every continuation use this profile.
    page = ET.Element(Q("worksheet"))
    irl_letter_profile(page)
    assert page.find(Q("sheetPr") + "/" + Q("pageSetUpPr")).get("fitToPage") == "1"
    assert page.find(Q("pageSetup")).attrib.items() >= {
        "paperSize": "1", "orientation": "portrait", "fitToWidth": "1", "fitToHeight": "0"
    }.items()


def sheet_with_risks(rows):
    root = ET.Element(Q("worksheet"))
    data = ET.SubElement(root, Q("sheetData"))
    for number in rows:
        row = ET.SubElement(data, Q("row"), {"r": str(number)})
        for dest, source in zip("ABCD", "CDEF"):
            cell = ET.SubElement(row, Q("c"), {"r": f"{dest}{number}"})
            ET.SubElement(cell, Q("f")).text = (
                f"IF('MATRIZ IRL'!$B$2='Datos Contrato'!$C$29,"
                f"'MATRIZ IRL'!${source}$2,\"\")"
            )
    return root


@pytest.mark.parametrize("rows", [SOURCE_LAYOUT, CURRENT_LAYOUT, REPORTED_LAYOUT])
def test_full_irl_layouts_are_accepted_from_actual_formula_positions(rows):
    assert irl_risk_print_rows(sheet_with_risks(rows)) == (rows, True)


def test_legacy_single_risk_marker_keeps_synthetic_compatibility():
    # Fixtures v20 only represent one row of a twelve-row original.
    expected = (tuple(range(45, 69, 2)), False)
    assert irl_risk_print_rows(sheet_with_risks((45,))) == expected
    root = sheet_with_risks((45,))
    row = root.find(".//" + Q("row"))
    for cell in list(row):
        if cell.get("r") != "A45":
            row.remove(cell)
    assert irl_risk_print_rows(root) == expected


def test_incomplete_risk_row_is_rejected_instead_of_misaligned_pdf():
    root = sheet_with_risks(REPORTED_LAYOUT)
    row = root.find(".//" + Q("c") + "[@r='B55']")
    row.remove(row.find(Q("f")))
    with pytest.raises(LayoutError, match="55: faltan B"):
        irl_risk_print_rows(root)


def test_12_risk_rows_cannot_overwrite_merged_cells():
    root = sheet_with_risks(REPORTED_LAYOUT)
    merges = ET.SubElement(root, Q("mergeCells"))
    ET.SubElement(merges, Q("mergeCell"), {"ref": "A45:D45"})
    with pytest.raises(LayoutError, match="celdas combinadas"):
        irl_risk_print_rows(root)


def test_merges_in_far_columns_are_not_mistaken_for_risk_columns():
    root = sheet_with_risks(REPORTED_LAYOUT)
    merges = ET.SubElement(root, Q("mergeCells"))
    ET.SubElement(merges, Q("mergeCell"), {"ref": "AA45:AB45"})
    assert irl_risk_print_rows(root) == (REPORTED_LAYOUT, True)


def test_fixed_record_between_formula_rows_is_rebound_without_moving_headers():
    """The supplied Excel has a fixed CARPINTERO row at 61 among 11 formulas."""
    root = sheet_with_risks(tuple(row for row in REPORTED_LAYOUT if row != 61))
    data = root.find(Q("sheetData"))
    for number in (44, 60):
        heading = ET.SubElement(data, Q("row"), {"r": str(number)})
        for col in "ABCD":
            cell = ET.SubElement(heading, Q("c"), {"r": f"{col}{number}", "s": "4", "t": "inlineStr"})
            ET.SubElement(ET.SubElement(cell, Q("is")), Q("t")).text = "Actividad"
    fixed = ET.SubElement(data, Q("row"), {"r": "61"})
    for col in "ABCD":
        cell = ET.SubElement(fixed, Q("c"), {"r": f"{col}61", "t": "inlineStr"})
        ET.SubElement(ET.SubElement(cell, Q("is")), Q("t")).text = "Contenido fijo que debe sustituirse"
    assert irl_risk_print_rows(root) == (REPORTED_LAYOUT, True)
    fixed.find(Q("c") + "[@r='D61']").remove(
        fixed.find(Q("c") + "[@r='D61']/" + Q("is")))
    with pytest.raises(LayoutError, match="incompletas o desordenadas"):
        irl_risk_print_rows(root)


def test_13th_risk_uses_same_detected_rows_in_continuation_sheet():
    workbook = load_workbook(io.BytesIO(master()))
    matrix = workbook["MATRIZ IRL"]
    for index in range(2, 14):
        matrix.append([index, "CARPINTERO", f"TAREA {index}", "PELIGRO",
                       "RIESGO", "MEDIDA"])
    sheet = workbook["IRL"]
    for number in REPORTED_LAYOUT:
        for dest, source in zip("ABCD", "CDEF"):
            sheet[f"{dest}{number}"] = (
                f"=IF('MATRIZ IRL'!$B$2='Datos Contrato'!$C$29,"
                f"'MATRIZ IRL'!${source}$2,\"\")"
            )
    source = io.BytesIO()
    workbook.save(source)
    result, names = irl_continuations(source.getvalue(), "CARPINTERO")
    assert names == ["IRL continuación 1"]
    first = {cell["cell"]: cell for cell in read_sheet(result, "IRL", 45, 23)["cells"]}
    continued = {cell["cell"]: cell for cell in read_sheet(result, names[0], 45, 23)["cells"]}
    assert "'MATRIZ IRL'!$C$13" in first["A67"]["formula"]
    assert "'MATRIZ IRL'!$C$14" in continued["A45"]["formula"]
    assert "'MATRIZ IRL'!$E$14" in continued["C45"]["formula"]


def reviewed_print_source():
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    book = Workbook()
    sheet = book.active
    sheet.title = "IRL"
    for col, width in zip("ABCD", (24, 40, 31, 47)):
        sheet.column_dimensions[col].width = width
    for index, row in enumerate((2, 39, 71, 100, 136, 168), 1):
        sheet[f"A{row}"] = "DEPARTAMENTO DE PREVENCION DE RIESGOS"
        sheet.merge_cells(f"A{row}:A{row+1}")
        sheet[f"B{row}"] = "INFORMACION DE RIESGOS LABORALES"
        sheet[f"C{row+1}"] = "DPR-IRL-03"
        sheet[f"D{row+1}"] = f"Página: {index}"
        sheet.row_dimensions[row].height = 24
        sheet.row_dimensions[row+1].height = 24
    sheet["A5"] = "DATOS SINTETICOS DEL IRL"
    sheet.merge_cells("A5:D5")
    sheet["A42"] = "2 - RIESGOS Y MEDIDAS PREVENTIVAS"
    sheet.merge_cells("A42:D42")
    matrix = book.create_sheet("MATRIZ IRL")
    matrix.append(["N", "Cargo", "Actividad", "Peligro", "Riesgo", "Medida"])
    for index in range(1, 14):
        matrix.append([index, "ALFOMBRERO", f"TAREA SINTETICA {index}",
                       f"PELIGRO SINTETICO {index} " + "Peligro y control del entorno. " * 4,
                       f"RIESGO SINTETICO {index} " + "Consecuencia del trabajo. " * 4,
                       f"MEDIDA SINTETICA {index} " + "Medida preventiva documentada. " * 8])
    book.create_sheet("Datos Contrato")["C29"] = "ALFOMBRERO"
    for row in REPORTED_LAYOUT:
        for dest, source in zip("ABCD", "CDEF"):
            sheet[f"{dest}{row-1}"] = {"A":"Actividad", "B":"Riesgos Detectados", "C":"Consecuencias Potenciales", "D":"Medidas Preventivas Obligatorias"}[dest]
            sheet[f"{dest}{row}"] = f'=IF(\'MATRIZ IRL\'!$B$2=\'Datos Contrato\'!$C$29,\'MATRIZ IRL\'!${source}$2,"")'
    sheet["A75"] = "CARACTERÍSTICAS DE PRODUCTOS Y SUSTANCIAS"
    sheet.merge_cells("A75:D75")
    sheet["A103"] = "CONTENIDO PREVENTIVO SINTETICO"
    sheet.merge_cells("A103:D103")
    sheet["A140"] = "REGISTRO DE INFORMACION SINTETICO"
    sheet.merge_cells("A140:D140")
    sheet["A173"] = "REGISTRO ADICIONAL SINTETICO"
    sheet.merge_cells("A173:D173")
    sheet["A200"] = "OBLIGACIONES SINTETICAS QUE DEBEN CONSERVARSE " + "Control preventivo documentado. " * 15
    sheet.merge_cells("A200:D207")
    sheet["A210"] = "FIRMA TRABAJADOR"
    sheet.merge_cells("A210:D210")
    sheet["A212"] = "PERSONA SINTETICA"
    sheet.merge_cells("A212:D212")
    for row in sheet:
        for cell in row:
            cell.font = Font(name="Arial", size=7)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    for number in REPORTED_LAYOUT:
        for cell in sheet[number-1]:
            cell.font = Font(name="Arial", size=7, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="234B79")
            cell.border = Border(bottom=Side(style="thin", color="234B79"))
    sheet.column_dimensions["A"].font = Font(name="Arial", size=10, color="123456")
    sheet["A6"] = "ESTILO HEREDADO DE COLUMNA"
    sheet["A6"]._style = None
    sheet.print_area = "A1:D214"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_readable_irl_prints_complete_records_without_overwriting_signature_text():
    from app.javiera_workbook import irl_print_sections
    output, pages = irl_print_sections(reviewed_print_source(), "ALFOMBRERO", [])
    book = load_workbook(io.BytesIO(output))
    assert len(pages) >= 4
    assert "RIESGOS Y MEDIDAS" in book[pages[0]]["A42"].value
    assert book["IRL"]["A6"].font.sz == 10
    assert book["IRL"]["A6"].font.color.rgb == "00123456"
    assert book["IRL"].column_dimensions["A"].font.color.rgb == "00123456"
    assert any("OBLIGACIONES SINTETICAS" in str(sheet["A200"].value) for sheet in book if sheet.title in pages)
    for sheet in (book["IRL"], *(book[name] for name in pages)):
        for row in sheet:
            for cell in row:
                if cell.value is not None:
                    assert cell.font.sz >= 8
    assert any(book[name]["A44"].fill.fgColor.rgb == "00234B79" for name in pages)
    assert any("$168:$169" in str(book[name].print_title_rows) for name in pages)


@pytest.mark.skipif(shutil.which("libreoffice") is None, reason="Requiere Calc real")
def test_readable_irl_real_calc_keeps_all_thirteen_risks_and_signatures(tmp_path):
    import fitz
    from app.javiera_workbook import irl_print_sections, convert_pdf
    from app.javiera_document_quality import verify_irl_print_layout
    prepared, continuation = irl_continuations(reviewed_print_source(), "ALFOMBRERO")
    raw, names = irl_print_sections(prepared, "ALFOMBRERO", continuation)
    pdf, report = convert_pdf(raw, "IRL", extra_sheets=names, matrix_sheets=continuation, role="ALFOMBRERO", code="irl")
    assert verify_irl_print_layout(pdf)
    (tmp_path / "readable-irl.pdf").write_bytes(pdf)
    with fitz.open(stream=pdf, filetype="pdf") as document:
        text = " ".join(" ".join(page.get_text() for page in document).split())
        assert "OBLIGACIONES SINTETICAS" in text
        assert "FIRMA TRABAJADOR" in text
        assert text.count("Control preventivo documentado.") == 15
        for number in range(1, 14):
            assert re.search(rf"\bTAREA SINTETICA {number}\b", text)
        assert report["pages"] == len(document) == len(names)+1


@pytest.mark.skipif(shutil.which("libreoffice") is None, reason="Requiere Calc real")
def test_irl_measures_recalculated_identity_and_prints_effective_date(tmp_path):
    import fitz
    from app.javiera_workbook import cached_pdf
    book = load_workbook(io.BytesIO(reviewed_print_source()))
    sheet = book["IRL"]
    sheet["A8"] = '=\"Trabajador: \" & \'Datos Contrato\'!C17'
    sheet.merge_cells("A8:B8")
    sheet["C8"] = '=\"RUT: \" & \'Datos Contrato\'!C18'
    sheet["A9"] = '=\"FECHA: \" & DAY(TODAY()) & \"/\" & MONTH(TODAY()) & \"/\" & YEAR(TODAY())'
    sheet["C9"] = '=\"CARGO: \" & \'Datos Contrato\'!C29'
    sheet["A10"] = '=\"EMPRESA: \" & \'Datos Contrato\'!C5 & \"                      RUT EMPRESA: \" & \'Datos Contrato\'!C6'
    sheet["A21"] = "RIESGOS INHERENTES A LA ACTIVIDAD REALIZADA"
    buffer = io.BytesIO()
    book.save(buffer)
    data = {"role":"ALFOMBRERO", "worker":{"name":"PERSONA SINTETICA DE NOMBRE EXTENSO PARA VERIFICAR EL AJUSTE", "rut":"12.345.678-5"},
            "employer":{"name":"EMPRESA SINTETICA CON RAZON SOCIAL COMPLETA PARA VERIFICAR EL AJUSTE", "rut":"76.543.210-3"},
            "event":{"date":"2026-04-17"}}
    pdf, report = cached_pdf(buffer.getvalue(), "irl", data, "synthetic-org", tmp_path, False)
    assert report["quality"]["irl_event_date_verified"]
    assert not report["quality"]["warnings"]
    with fitz.open(stream=pdf, filetype="pdf") as document:
        text = " ".join(" ".join(page.get_text() for page in document).split())
        for value in (data["worker"]["name"], data["employer"]["name"], "17/4/2026", "12.345.678-5", "76.543.210-3"):
            assert value in text


def test_irl_does_not_merge_over_adjacent_field_content():
    from app.javiera_workbook import irl_print_sections
    book = load_workbook(io.BytesIO(reviewed_print_source()))
    book["IRL"]["C8"] = '=\"RUT: \" & \'Datos Contrato\'!C18'
    book["IRL"]["D8"] = "ANTECEDENTE ADYACENTE QUE NO DEBE PERDERSE"
    buffer = io.BytesIO()
    book.save(buffer)
    with pytest.raises(LayoutError, match="contenido adyacente"):
        irl_print_sections(buffer.getvalue(), "ALFOMBRERO", [])
