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
