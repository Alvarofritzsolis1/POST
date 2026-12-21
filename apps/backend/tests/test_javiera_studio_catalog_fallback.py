"""Regression of both versioned catalog extracts and private-source precedence."""
from copy import deepcopy
import json
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from app.javiera_studio import import_reference, reference_warnings
from app.javiera_studio_archive import example
from app.javiera_studio_catalog import DATA, SOURCE_SHA, catalog_reference, reference_row_provenance
from app.javiera_studio_sources import reference_source


class CatalogFallbackTests(unittest.TestCase):
    def test_all_338_irl_rows_are_preserved_by_source_role_and_source_row(self):
        source = catalog_reference()
        reference = json.loads((DATA / "irl_25_cargos_excel_reference.json").read_text())
        self.assertEqual(source["source_sha256"], SOURCE_SHA)
        self.assertEqual(source["status"], "REFERENCE_PENDING_REVIEW")
        risks = [item for item in source["matrices"] if item["kind"] == "IRL"]
        self.assertEqual(len(source["matrices"]), 444)
        self.assertEqual(len(risks), 338)
        for role in reference["role_order"]:
            expected = sorted((row for row in reference["rows"] if row["cargo"] == role),
                              key=lambda row: row["excel_row"])
            actual = [row for row in risks if row["cargo"] == role]
            self.assertEqual([row["row"] for row in actual], [row["excel_row"] for row in expected])
            self.assertEqual([row["sections"] for row in actual], [
                [row[field] for field in ("tarea", "peligro", "riesgo", "medidas")]
                for row in expected])
            blocks = import_reference("irl", role, source)
            table = next(b for b in blocks if b.kind == "table")
            self.assertEqual(len(table.rows), len(expected) + 1)
            metadata = [item for item in reference_row_provenance("irl", role, source)
                        if item["kind"] == "IRL"]
            self.assertEqual([row["row"] for row in metadata], [row["excel_row"] for row in expected])
            self.assertTrue(all(row["sha256"] == SOURCE_SHA and row["sheet"] == "MATRIZ IRL"
                                for row in metadata))

    def test_blanks_and_duplicate_source_rows_are_not_erased(self):
        source = catalog_reference()
        table = next(b for b in import_reference("irl", "Carpintero", source) if b.kind == "table")
        last = next(row for row in table.rows if row[0].startswith("Fila 40"))
        self.assertEqual(last[2:], ["", ""])
        self.assertTrue(any("fila 40" in warning for warning in reference_warnings("irl", "Carpintero", source)))
        gasfiter = next(b for b in import_reference("irl", "Gasfiter", source) if b.kind == "table")
        self.assertEqual(len(gasfiter.rows), 27)
        self.assertEqual(import_reference("irl", "Cargo inexistente", source), [])

    def test_private_active_source_never_combines_or_overrides_with_catalog(self):
        fallback = catalog_reference()
        api = ModuleType("app.javiera_workbook_api")
        private = SimpleNamespace(org_id="org", sha256="a" * 64, revision=9)
        api.active_workbook = lambda db, org, **kwargs: private if kwargs.get("published") else None
        api.raw_for = lambda obj: b"private"
        private_rows = [{"kind": "IRL", "cargo": "CARPINTERO", "sheet": "MATRIZ IRL", "row": 1,
                         "sections": ["Tarea local", "Peligro local", "", ""]}]
        with patch.dict("sys.modules", {"app.javiera_workbook_api": api}):
            with patch("app.javiera_studio_sources.workbook_matrices", return_value=private_rows):
                source = reference_source(None, "org", "irl", fallback)
                self.assertEqual(source["matrices"], private_rows)
                self.assertEqual(source["source_sha256"], private.sha256)
                self.assertEqual(source["revision"], 9)
                self.assertNotIn("catalog_sha256", source)
                rows = reference_row_provenance("irl", "Carpintero", source)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["sha256"], private.sha256)
                self.assertEqual(rows[0]["row"], 1)
            api.active_workbook = lambda *args, **kwargs: None
            self.assertIs(reference_source(None, "org", "irl", fallback), fallback)

    def test_exported_reference_points_keep_sha_sheet_and_row(self):
        source = catalog_reference()
        records = [dict(row, origin="Referencia sin aprobar", sha256=source["source_sha256"])
                   for row in source["matrices"] if row["kind"] == "IRL" and row["cargo"] == "CARPINTERO"]
        result = example("CARPINTERO", "irl", records, source["columns"])
        self.assertEqual(len(result["puntos"]), 13)
        missing = next(row for row in result["filas_con_faltantes"] if row["fila"] == 40)
        self.assertEqual(missing["hoja"], "MATRIZ IRL")
        self.assertEqual(missing["sha256"], SOURCE_SHA)
        self.assertEqual(missing["faltantes"], ["Riesgo", "Medida preventiva"])

    def test_corrupt_source_hash_or_missing_rows_is_rejected(self):
        from app import javiera_studio_catalog as loader

        read = loader._read
        for kind in ("hash", "row"):
            def damaged(name):
                source, digest = read(name)
                source = deepcopy(source)
                if "irl_25_" in name:
                    if kind == "hash":
                        # This scenario is rejected by the reader itself; test
                        # invalid inventory here too rather than mocking its validation.
                        source["source_sheet"] = "OTRA"
                    else:
                        source["rows"].pop()
                return source, digest
            with patch.object(loader, "_read", side_effect=damaged):
                with self.assertRaises(ValueError):
                    catalog_reference()


if __name__ == "__main__":
    unittest.main()
