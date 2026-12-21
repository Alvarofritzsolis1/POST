"""A complete 12-slot layout must not receive a duplicate risk under a heading."""
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from app.javiera_excel import Q, R, ensure_cell
from app.javiera_workbook import repair_master, irl_risk_print_rows


def fixture(rows):
    book = ET.Element(Q("workbook"))
    sheets = ET.SubElement(book, Q("sheets"))
    rels = ET.Element("Relationships")
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for index, name in enumerate(("Datos Contrato", "IRL"), 1):
            ident = "r" + str(index)
            path = f"worksheets/sheet{index}.xml"
            ET.SubElement(sheets, Q("sheet"), {"name":name, f"{{{R}}}id":ident})
            ET.SubElement(rels, "Relationship", Id=ident, Target=path)
            root = ET.Element(Q("worksheet"))
            ET.SubElement(root, Q("sheetData"))
            if name == "IRL":
                for row in sorted(set(rows) | {61}):
                    for col in "ABCD":
                        cell = ensure_cell(root, col + str(row))
                        if row in rows:
                            ET.SubElement(cell, Q("f")).text = (
                                "INDEX('MATRIZ IRL'!C2:C339,MATCH(B1,'MATRIZ IRL'!B2:B339,0)+9)")
            z.writestr("xl/" + path, ET.tostring(root))
        z.writestr("xl/workbook.xml", ET.tostring(book))
        z.writestr("xl/_rels/workbook.xml.rels", ET.tostring(rels))
    return buf.getvalue()


class Geometry(unittest.TestCase):
    def test_keep_complete_layout_and_repair_legacy_only(self):
        layouts = [(39,41,43,45,47,49,52,54,56,63,65,67),
                   (40,42,44,46,48,50,52,54,56,63,65,67),
                   (45,47,49,51,53,55,57,59,63,65,67)]
        for rows in layouts:
            with self.subTest(rows=rows):
                first, notes = repair_master(fixture(rows))
                again, repeated = repair_master(first)
                self.assertFalse(repeated)
                self.assertEqual(len(notes), 4 if len(rows)==11 else 0)
                with ZipFile(BytesIO(again)) as z:
                    sheet = ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
                    actual, complete = irl_risk_print_rows(sheet)
                    self.assertTrue(complete)
                    self.assertEqual(actual, tuple(sorted((*rows,61))) if len(rows)==11 else rows)

    def test_cached_formula_line_separators_preserve_every_other_character(self):
        from app.javiera_workbook import _matrix_text_matches
        self.assertTrue(_matrix_text_matches("• Uno• Dos", "• Uno\n• Dos"))
        self.assertTrue(_matrix_text_matches("Texto\ncompleto", "Texto completo"))
        self.assertFalse(_matrix_text_matches("• UnoDos", "• Uno\n• Dos"))
        self.assertFalse(_matrix_text_matches("100", "10 0"))
        self.assertFalse(_matrix_text_matches("dosuno", "uno\ndos"))

    def test_growth_preserves_custom_heights_and_hidden_rows(self):
        from app.javiera_workbook import _grow_print_rows
        root = ET.Element(Q("worksheet"))
        ET.SubElement(root, Q("sheetFormatPr"), defaultRowHeight="15")
        data = ET.SubElement(root, Q("sheetData"))
        first = ET.SubElement(data, Q("row"), r="82", ht="35")
        second = ET.SubElement(data, Q("row"), r="83")
        hidden = ET.SubElement(data, Q("row"), r="84", hidden="1")
        _grow_print_rows(root, 82, 83, 90)
        _grow_print_rows(root, 82, 83, 60)
        _grow_print_rows(root, 83, 84, 400)
        self.assertEqual(float(first.get("ht")), 55)
        self.assertEqual(float(second.get("ht")), 35)
        self.assertEqual(second.get("customHeight"), "1")
        self.assertIsNone(hidden.get("ht"))

    def test_pts_only_grows_reviewed_merged_sections_on_copy(self):
        from unittest.mock import patch
        from app.javiera_workbook import _fit_pts_sections, PTS_CELLS
        from app.javiera_workbook import pack
        with ZipFile(BytesIO(fixture([]))) as z:
            root = ET.Element(Q("worksheet"))
            data = ET.SubElement(root, Q("sheetData"))
            for n in range(54, 190):
                ET.SubElement(data, Q("row"), r=str(n), ht="15")
            merges = ET.SubElement(root, Q("mergeCells"))
            ends = (54, 56, 58, 71, 79, 86, 97, 105, 119, 134, 144, 154, 158, 163, 167, 171, 189)
            for key, end in zip(PTS_CELLS, ends):
                ET.SubElement(merges, Q("mergeCell"), ref=f"{key}:G{end}")
            raw = pack(z, {"xl/workbook.xml": z.read("xl/workbook.xml").replace(b'"IRL"', b'"PTS."'),
                           "xl/worksheets/sheet2.xml": ET.tostring(root)})
        with patch("app.javiera_workbook.matrix_records", return_value=[{"values": {"I": "Control\n" * 10}}]):
            result = _fit_pts_sections(raw, "CARPINTERO")
        with ZipFile(BytesIO(result)) as z:
            sheet = ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
            heights = {r.get("r"):float(r.get("ht")) for r in sheet.iter(Q("row"))}
            self.assertGreater(heights["82"], 15)
            self.assertEqual(heights["81"], 15)
            self.assertEqual(heights["87"], 15)

    def test_exact_workplace_wins_and_duplicate_rows_stay_ambiguous(self):
        from app.javiera_workbook import _summary_matches
        rows = {"ALBANILERIA": [5]}
        self.assertEqual(_summary_matches("Albañil", rows), [5])
        rows["ALBANIL"] = [12]
        self.assertEqual(_summary_matches("Albañil", rows), [12])
        rows["ALBANIL"].append(17)
        self.assertEqual(_summary_matches("Albañil", rows), [12, 17])
        self.assertEqual(_summary_matches("Impermeabilizador", {"MEMBRANA ASFALTICA": [9]}), [])

    def test_pts_duplicate_must_reference_exact_source_to_lose_line_break(self):
        from app.javiera_workbook import validate_matrix_results, pack, set_text, LayoutError
        root = ET.Element(Q("worksheet"))
        ET.SubElement(root, Q("sheetData"))
        for n in (3, 9):
            set_text(root, "A" + str(n), "GASFITER")
            for col in "DEFGHIJKLMNOPQRST":
                set_text(root, col + str(n), "Uno\nDos")
        linked = ensure_cell(root, "F9")
        for element in list(linked):
            linked.remove(element)
        linked.set("t", "str")
        formula = ET.SubElement(linked, Q("f"))
        cache = ET.SubElement(linked, Q("v"))
        with ZipFile(BytesIO(fixture([]))) as z:
            def validate(reference, value):
                formula.text, cache.text = reference, value
                raw = pack(z, {"xl/workbook.xml": z.read("xl/workbook.xml").replace(b'"IRL"', b'"MATRIZ PTS"').replace(b'Datos Contrato', b'MATRIZ IRL'),
                               "xl/worksheets/sheet2.xml": ET.tostring(root)})
                validate_matrix_results(raw, "GASFITER", "pts_receipt", [])
            validate("$F$3", "UnoDos")
            for ref, value in [("F4", "UnoDos"), ("G3", "UnoDos"), ("F3", "Uno"), ("", "UnoDos")]:
                with self.assertRaisesRegex(LayoutError, "duplicadas"):
                    validate(ref, value)
