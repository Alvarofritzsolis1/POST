import json
import unittest
from pathlib import Path

from app.javiera_studio import import_reference, reference_warnings, studio_role
from app.javiera_studio_catalog import catalog_reference, reference_row_provenance


class StudioSources(unittest.TestCase):
    def setUp(self):
        self.source = json.loads((Path(__file__).resolve().parents[1] /
            "app/data/javiera_25_cargos_related_matrices.json").read_text(encoding="utf-8"))

    def test_all_roles_and_aliases(self):
        roles = {studio_role(r["cargo"]) for r in self.source["matrices"]}
        self.assertEqual(len(roles), 25)
        for role in roles | {"Gasfíter", "Eléctrico", "Paisajista", "Soldador", "Carpintero"}:
            for code in ("irl", "pts"):
                with self.subTest(role=role, code=code):
                    expected = 5 if code == "irl" and studio_role(role) == "PAISAJISTA" else 17
                    self.assertEqual(len(import_reference(code, role, self.source)), expected)
        self.assertTrue(any("HDS" in w for w in reference_warnings("irl", "Paisajista", self.source)))

    def test_unresolved_hds_alias_is_excluded_but_source_evidence_remains(self):
        source = catalog_reference()
        for role in ("Paisajista", "PAISAJISMO", "PAISAJISMO (REVISAR HDS)"):
            with self.subTest(role=role):
                blocks = import_reference("irl", role, source)
                self.assertTrue(any(block.kind == "table" for block in blocks))
                self.assertFalse(any(block.title.startswith("SUSTANCIAS") for block in blocks))
                warnings = reference_warnings("irl", role, source)
                self.assertTrue(any("no se importó PAISAJISMO (REVISAR HDS)" in warning and
                                    "fila 5" in warning for warning in warnings))
                excluded = [item for item in reference_row_provenance("irl", role, source)
                            if item["kind"] == "SUSTANCIAS"]
                self.assertEqual(excluded, [{
                    "kind": "SUSTANCIAS", "source_role": "PAISAJISMO (REVISAR HDS)",
                    "sheet": "Base_Datos_Sustancias", "row": 5,
                    "sha256": source["source_sha256"], "revision": None,
                    "status": "EXCLUDED_PENDING_HDS_REVIEW"}])
        # HOJALATERO has its own source row, so it remains imported; the
        # explicitly uncertain HOJALATERIA alias is retained only as evidence.
        items = [item for item in reference_row_provenance("irl", "HOJALATERO", source)
                 if item["kind"] == "SUSTANCIAS"]
        self.assertEqual({(item["row"], item["status"]) for item in items},
                         {(17, "REFERENCE_PENDING_REVIEW"), (18, "EXCLUDED_PENDING_HDS_REVIEW")})
        self.assertEqual(sum(block.title.startswith("SUSTANCIAS") for block in
                             import_reference("irl", "HOJALATERO", source)), 12)

    def test_private_unresolved_alias_never_overrides_an_exact_substances_row(self):
        source = {"source_sha256": "a" * 64, "revision": 9, "columns": {"SUSTANCIAS": ["Producto"]},
                  "matrices": [
                      {"kind": "SUSTANCIAS", "cargo": "PAISAJISMO", "sheet": "Base_Datos_Sustancias",
                       "row": 11, "sections": ["Producto ajeno, pendiente"]},
                      {"kind": "SUSTANCIAS", "cargo": "PAISAJISTA", "sheet": "Base_Datos_Sustancias",
                       "row": 12, "sections": ["Producto exacto de referencia"]}]}
        blocks = import_reference("irl", "PAISAJISTA", source)
        self.assertEqual([block.text for block in blocks], ["Producto exacto de referencia"])
        evidence = reference_row_provenance("irl", "PAISAJISTA", source)
        self.assertEqual({(item["row"], item["status"]) for item in evidence},
                         {(11, "EXCLUDED_PENDING_HDS_REVIEW"), (12, "REFERENCE_PENDING_REVIEW")})
        self.assertTrue(all(item["revision"] == 9 and item["sha256"] == "a" * 64
                            for item in evidence))
        self.assertTrue(any("no se importó PAISAJISMO" in w for w in
                            reference_warnings("irl", "PAISAJISTA", source)))

    def test_independent_risk_rows_even_if_text_matches(self):
        for i in (39, 40):
            self.source["matrices"].append(dict(kind="IRL", cargo="CARPINTERO", row=i,
                                               sections=["Tarea", "Peligro", "", ""]))
        blocks = import_reference("irl", "Carpintero", self.source)
        self.assertEqual(len(blocks[-1].rows), 3)
        self.assertIn("Fila 40", blocks[-1].rows[-1][0])
        self.assertTrue(any("fila 40" in w for w in reference_warnings("irl", "Carpintero", self.source)))

    def test_distinct_controls_survive_duplicate_titles(self):
        self.source["matrices"].append(dict(kind="PTS", cargo="GASFITERIA", sections=["Otro control"]))
        self.assertEqual(len(import_reference("pts", "Gasfíter", self.source)), 18)
        self.assertTrue(reference_warnings("pts", "Gasfíter", self.source))

    def test_summary_alias_is_limited_to_workplace_data(self):
        from app.javiera_studio_sources import link_summaries
        records = [{"cargo": "ALUMINERO", "kind": "IRL"},
                   {"cargo": "ALUMINIOS", "kind": "PUESTOS"},
                   {"cargo": "ALUMINIOS", "kind": "SUSTANCIAS"},
                   {"cargo": "MEMBRANA ASFALTICA", "kind": "PUESTOS"},
                   {"cargo": "IMPERMEABILIZADOR", "kind": "IRL"}]
        result = link_summaries(records)
        self.assertEqual(result[1]["source_role"], "ALUMINIOS")
        self.assertEqual(result[1]["cargo"], "ALUMINERO")
        self.assertEqual(result[2]["cargo"], "ALUMINIOS")
        self.assertEqual(result[3]["cargo"], "MEMBRANA ASFALTICA")
