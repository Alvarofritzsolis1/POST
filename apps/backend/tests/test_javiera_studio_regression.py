"""Regression cases for the native editor and actual extracted PDF text."""
import unittest
from unicodedata import normalize

import fitz

from app.javiera_studio import Block, Content, ExtraField, catalog, render_draft, seed_content, status


class StudioRegressionTests(unittest.TestCase):
    def test_native_and_custom_calendar_fields(self):
        draft = seed_content("transfer_addendum", {})
        draft.extra_fields = [ExtraField(key="custom.vence", label="Vence", type="date")]
        for key in ("contract.transfer_date", "event.date", "custom.vence"):
            for invalid in ("2026-02-31", "2026-02-29", "20260405", "2026-05-01x"):
                draft.values[key] = invalid
                self.assertTrue(any(e.startswith(key + ":") for e in status("transfer_addendum", draft)["errors"]))
                with self.assertRaises(ValueError):
                    render_draft("transfer_addendum", draft)
            draft.values[key] = "2028-02-29"
        self.assertEqual(status("transfer_addendum", draft)["errors"], [])

    def test_removed_sections_cannot_look_complete(self):
        for code in ("irl", "pts"):
            draft = seed_content(code, {})
            required = next(d["required_sections"] for d in catalog() if d["code"] == code)
            self.assertEqual([b.section for b in draft.blocks], required)
            for block in draft.blocks:
                block.title = "Título personalizado"
                block.text = "Contenido"
            draft.blocks.reverse()
            self.assertFalse(status(code, draft)["missing_sections"])
            draft.blocks.pop()
            self.assertEqual(status(code, draft)["missing_sections"], [required[0]])
            draft.blocks.clear()
            self.assertTrue(status(code, draft)["errors"])
            self.assertFalse(status(code, draft)["can_issue"])

    def test_legacy_and_empty_table_sections(self):
        draft = seed_content("irl", {})
        draft.blocks = [Block(title=b.title, text="Contenido") for b in draft.blocks]
        draft.blocks[1] = Block(title=draft.blocks[1].title, kind="table", rows=[["Riesgo"], [" "]])
        result = status("irl", draft)
        self.assertFalse(result["missing_sections"])
        self.assertEqual(result["missing_blocks"], [1])

    def test_all_twelve_columns_print_in_a4(self):
        header = [f"Campo{i}" for i in range(12)]
        row = [f"Identificador{i}" for i in range(12)]
        draft = Content(title="Tabla", blocks=[Block(kind="table", rows=[header, row])])
        with fitz.open(stream=render_draft("irl", draft), filetype="pdf") as pdf:
            text = normalize("NFKC", "".join(p.get_text() for p in pdf))
            for item in header + row:
                self.assertIn(item, text.splitlines())
            for page in pdf:
                self.assertAlmostEqual(page.rect.width, 595, delta=2)
                self.assertAlmostEqual(page.rect.height, 842, delta=2)

    def test_long_cells_and_paragraphs_do_not_disappear(self):
        draft = Content(title="Tabla", blocks=[
            Block(text="Contenido de prueba.\n" * 300),
            Block(kind="table", rows=[["Riesgo", "Medida"], ["W" * 5000, "Cierre"]]),
        ])
        with fitz.open(stream=render_draft("irl", draft), filetype="pdf") as pdf:
            text = "".join(page.get_text() for page in pdf)
            self.assertEqual(text.count("W"), 5000)
            self.assertEqual(text.count("Contenido de prueba."), 300)
            self.assertIn("Cierre", text)
