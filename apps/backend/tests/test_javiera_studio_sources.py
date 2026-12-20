import json
import unittest
from pathlib import Path

from app.javiera_studio import import_reference, reference_warnings, studio_role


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
                    self.assertEqual(len(import_reference(code, role, self.source)), 17)
        self.assertTrue(any("HDS" in w for w in reference_warnings("irl", "Paisajista", self.source)))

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
