"""Regression: the real checked-in IRL matrices must not lose continuation rows."""
import re
import unittest
from unicodedata import normalize

import fitz

from app.javiera_studio import Content, _glyphs, catalog, import_reference, render_draft, seed_content, status
from app.javiera_studio_catalog import catalog_reference


class NativeCatalogPdfTests(unittest.TestCase):
    def test_pdf_parity_preserves_literal_angle_brackets(self):
        content = Content(title="Control de obra", header="Medición < 5 y > 2 & <texto>")
        with fitz.open(stream=render_draft("induction", content), filetype="pdf") as pdf:
            self.assertIn(content.header, pdf[0].get_text())

    def test_albanil_and_ceramista_keep_every_matrix_row(self):
        source = catalog_reference()
        for role in ("ALBAÑIL", "CERAMISTA"):
            with self.subTest(role=role):
                blocks = import_reference("irl", role, source)
                rows = next(b.rows for b in blocks if b.kind == "table")
                content = Content(title=f"IRL {role}", blocks=blocks)
                with fitz.open(stream=render_draft("irl", content), filetype="pdf") as pdf:
                    self.assertGreater(len(pdf), 1)
                    text = normalize("NFC", "".join(page.get_text() for page in pdf))
                    expected = [re.match(r"Fila (\d+)", row[0]).group(1) for row in rows[1:]]
                    printed = re.findall(r"Fila\s+(\d+)\s+·", text)
                    self.assertEqual(printed, expected)
                    for i, page in enumerate(pdf, 1):
                        self.assertIn("BORRADOR - NO VALIDADO", page.get_text())
                        self.assertIn(f"Página {i} de {len(pdf)}", page.get_text())

    def test_all_reference_roles_print_without_losing_content(self):
        source = catalog_reference()
        roles = sorted({r["cargo"] for r in source["matrices"] if r["kind"] == "IRL"})
        self.assertEqual(len(roles), 25)
        for code in ("irl", "pts"):
            for role in roles:
                with self.subTest(code=code, role=role):
                    blocks = import_reference(code, role, source)
                    self.assertTrue(blocks)
                    raw = render_draft(code, Content(title=f"{code.upper()} {role}", blocks=blocks))
                    with fitz.open(stream=raw, filetype="pdf") as pdf:
                        self.assertGreater(len(pdf), 0)
                        for number, page in enumerate(pdf, 1):
                            self.assertAlmostEqual(page.rect.width, 595.28, delta=1)
                            self.assertAlmostEqual(page.rect.height, 841.89, delta=1)
                            self.assertIn("BORRADOR - NO VALIDADO", page.get_text())
                            self.assertIn(f"Página {number} de {len(pdf)}", page.get_text())

    def test_induction_asks_for_all_fourteen_source_formula_fields(self):
        bound = {"employer.name", "employer.rut", "extra.representative_name",
                 "extra.representative_rut", "event.date", "extra.specialty",
                 "extra.employer_email", "extra.employer_phone", "extra.employer_address",
                 "site.name", "extra.site_address", "worker.name", "worker.rut", "role"}
        induction = next(item for item in catalog() if item["code"] == "induction")
        self.assertTrue(bound <= {field["key"] for field in induction["fields"]})
        empty = seed_content("induction", {})
        self.assertTrue(bound <= set(empty.values))
        self.assertTrue(bound <= set(status("induction", empty)["missing_fields"]))

    def test_parity_distinguishes_reordered_added_and_semantically_changed_glyphs(self):
        self.assertNotEqual(_glyphs("AB"), _glyphs("BA"))
        self.assertNotEqual(_glyphs("AB"), _glyphs("ABB"))
        self.assertNotEqual(_glyphs("m²"), _glyphs("m2"))
        self.assertEqual(_glyphs("ﬁn"), _glyphs("fin"))


if __name__ == "__main__":
    unittest.main()
