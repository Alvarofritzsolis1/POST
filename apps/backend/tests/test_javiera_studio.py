"""Native studio core tests: run with pytest in CI or unittest without database."""
import json
import unittest
from pathlib import Path

import fitz

from app.javiera_studio import Block, Content, ExtraField, catalog, import_reference, render_draft, required_fields, seed_content, status


class NativeStudioTests(unittest.TestCase):
    def test_ten_formats_request_only_their_own_fields(self):
        self.assertEqual(len(catalog()), 10)
        self.assertIn("contract.salary", required_fields("labor_contract"))
        self.assertNotIn("contract.salary", required_fields("irl"))
        self.assertIn("event.epp_items", required_fields("ppe_delivery"))
        self.assertNotIn("worker.name", required_fields("sworn_declaration"))

    def test_missing_values_are_not_marked_complete(self):
        d = seed_content("irl", {"worker": {"name": "Prueba"}, "role": "  "})
        result = status("irl", d)
        self.assertIn("worker.rut", result["missing_fields"])
        self.assertIn("role", result["missing_fields"])
        self.assertNotIn("worker.name", result["missing_fields"])
        self.assertFalse(result["can_issue"])
        self.assertTrue(result["requires_review"])

    def test_multiple_pts_have_distinct_activity_and_content(self):
        a = seed_content("pts", {"role": "Carpintero"}, activity="Moldaje")
        b = seed_content("pts", {"role": "Carpintero"}, activity="Corte")
        self.assertNotEqual(a.values["extra.activity"], b.values["extra.activity"])

    def test_reference_migration_uses_actual_role_and_keeps_text(self):
        path = Path(__file__).resolve().parents[1]/"app"/"data"/"javiera_25_cargos_related_matrices.json"
        source = json.loads(path.read_text())
        original = next(row for row in source["matrices"] if row["kind"]=="PTS" and row["cargo"]=="CARPINTERO")
        blocks = import_reference("pts", "Carpintero", source)
        self.assertEqual(blocks[0].text, original["sections"][0])
        self.assertEqual(import_reference("pts", "Cargo desconocido", source), [])
        self.assertEqual(import_reference("ppe_delivery", "Carpintero", source), [])

    def test_legacy_dossier_and_source_are_copied_not_mutated(self):
        source = {"worker":{"name":"Nombre original"}, "role":"Carpintero"}
        text = "<p>Cláusula original</p>"
        draft = seed_content("irl", source, text)
        draft.values["worker.name"] = "Nombre de borrador"
        self.assertEqual(source["worker"]["name"], "Nombre original")
        self.assertEqual(draft.blocks[-1].text, text)

    def test_native_pdf_is_a4_and_marks_every_page(self):
        d = Content(title="Documento de prueba", values={"worker.name":"Persona <script>"},
                    blocks=[Block(title="Apartado",text="Contenido de prueba.\n"*300),
                            Block(kind="table",title="Tabla",rows=[["Riesgo","Control"],["A","B"]])])
        raw = render_draft("irl", d)
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            self.assertGreater(pdf.page_count, 1)
            for page in pdf:
                self.assertAlmostEqual(page.rect.width, 595, delta=2)
                self.assertAlmostEqual(page.rect.height, 842, delta=2)
                self.assertIn("BORRADOR - NO VALIDADO", page.get_text())
            self.assertIn("Persona <script>", pdf[0].get_text())

    def test_custom_fields_and_protected_induction(self):
        form = seed_content("irl", {})
        form.extra_fields = [ExtraField(key="custom.licencia", label="Licencia", type="date"),
                             ExtraField(key="custom.observacion", label="Observación", required=False)]
        self.assertIn("custom.licencia", status("irl", form)["missing_fields"])
        self.assertNotIn("custom.observacion", status("irl", form)["missing_fields"])
        form.values["custom.licencia"] = "2026-02-31"
        self.assertIn("custom.licencia: fecha inválida", status("irl", form)["errors"])
        with self.assertRaises(ValueError):
            render_draft("induction", seed_content("induction", {}))

    def test_table_rectangular_limits(self):
        with self.assertRaises(ValueError):
            Block(kind="table",rows=[["a","b"],["c"]])


if __name__ == "__main__":
    unittest.main()
