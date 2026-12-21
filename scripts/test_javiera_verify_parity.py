"""Run from repo root with python -m unittest scripts.test_javiera_verify_parity."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import fitz

from scripts.javiera_verify_parity import SHEETS, compare, inventory, verify


def write_pdf(path, title="", pages=1, width=595):
    with fitz.open() as doc:
        for _ in range(pages):
            page = doc.new_page(width=width, height=842)
            if title:
                page.insert_text((50, 50), title)
        path.write_bytes(doc.tobytes())


class TestParity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.ref, self.new = self.base / "ref", self.base / "new"
        self.ref.mkdir()
        self.new.mkdir()
        self.xlsx = self.base / "test.xlsx"
        with zipfile.ZipFile(self.xlsx, "w") as book:
            rels, sheets = [], []
            for code, name in SHEETS.items():
                rels.append(f'<Relationship Id="{code}" Target="worksheets/{code}.xml"/>')
                sheets.append(f'<sheet name="{name}" r:id="{code}"/>')
                book.writestr(f"xl/worksheets/{code}.xml", "<worksheet><c><f>1</f></c></worksheet>")
            book.writestr("xl/workbook.xml",
                          '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                          '<sheets>' + ''.join(sheets) + '</sheets></workbook>')
            book.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + ''.join(rels) + "</Relationships>")

    def test_ten_pairs_then_missing_induction(self):
        for code in SHEETS:
            for location in (self.ref, self.new):
                write_pdf(location / f"{code}.pdf", "Hidden text " + code)
        result = verify(self.xlsx, self.ref, self.new)
        self.assertTrue(result["verified"])
        self.assertEqual(result["matches"], 10)
        self.assertEqual(result["documents"]["irl"]["formulas"], 1)
        self.assertNotIn("Hidden text", json.dumps(result))
        (self.new / "induction.pdf").unlink()
        self.assertFalse(verify(self.xlsx, self.ref, self.new)["verified"])

    def test_formula_inventory_is_private_and_detects_changes(self):
        original = inventory(self.xlsx)
        self.assertEqual(original["formula_inventory"]["formula_cells"], 10)
        self.assertEqual(original["formula_inventory"]["sheets"], 10)
        self.assertEqual(original["formula_inventory"]["cached_formula_errors"], 0)
        members = {}
        with zipfile.ZipFile(self.xlsx) as book:
            members.update((name, book.read(name)) for name in book.namelist())
        members["xl/worksheets/induction.xml"] = (
            b'<worksheet><c r="A1" t="e"><f>PRIVATE_LITERAL</f><v>PRIVATE_VALUE</v></c></worksheet>'
        )
        with zipfile.ZipFile(self.xlsx, "w") as book:
            for name, raw in members.items():
                book.writestr(name, raw)
        changed = inventory(self.xlsx)
        self.assertEqual(changed["formula_inventory"]["formula_cells"], 10)
        self.assertEqual(changed["formula_inventory"]["cached_formula_errors"], 1)
        self.assertNotEqual(original["formula_inventory"]["formula_sha256"],
                            changed["formula_inventory"]["formula_sha256"])
        self.assertNotEqual(original["documents"]["induction"]["formula_sha256"],
                            changed["documents"]["induction"]["formula_sha256"])
        self.assertNotIn("PRIVATE_", json.dumps(changed))

    def test_visual_page_and_file_integrity(self):
        a, b = self.ref / "irl.pdf", self.new / "irl.pdf"
        write_pdf(a, "A")
        self.assertEqual(compare(a, a)["status"], "same_file")
        write_pdf(b, "B")
        self.assertIn("rgb_sha256", compare(a, b)["pages"][0]["differences"])
        write_pdf(b, "A", pages=2)
        self.assertEqual(compare(a, b)["status"], "pagination_mismatch")
        write_pdf(b, "A", width=612)
        self.assertFalse(compare(a, b)["a4"])
        write_pdf(a, "A", width=612)
        self.assertEqual(compare(a, b)["status"], "match")
        self.assertFalse(compare(a, b)["a4"])
        write_pdf(b)
        self.assertEqual(compare(a, b)["pages"][0]["differences"], ["blank_page"])

