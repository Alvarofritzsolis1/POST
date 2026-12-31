import unittest

from app.javiera_irl_role_drafts import ROLE_ROWS, COMMON_REVIEW_ROWS, proposal_for
from app.javiera_preventive_audit import (
    matrix_issues, risk_row_issues, parse_risk, task_proposal, catalog_findings, irl_document_issues,
)
from app.javiera_role_scope_drafts import ROLE_SCOPE, role_metadata
from app.javiera_pts_role_drafts import PPE

class PreventiveAuditTests(unittest.TestCase):
    def test_entire_catalog_has_differentiated_role_drafts(self):
        self.assertEqual(len(ROLE_ROWS), 25)
        self.assertEqual(set(ROLE_ROWS), set(ROLE_SCOPE))
        self.assertEqual(set(ROLE_ROWS), set(PPE))
        self.assertEqual(len({rows for rows in ROLE_ROWS.values()}), 25)
        for role in ROLE_ROWS:
            for kind, expected in (("IRL", len(ROLE_ROWS[role]) + len(COMMON_REVIEW_ROWS)), ("PTS", 17),
                                   ("PERFILES", 1), ("PUESTOS", 4)):
                with self.subTest(role=role, kind=kind):
                    proposal = task_proposal(role, kind)
                    self.assertEqual(proposal["status"], "draft_requires_site_validation")
                    self.assertEqual(len(proposal["sections"]), expected)
                    self.assertEqual(matrix_issues(kind, role, proposal["sections"]), [])
            self.assertIsNone(task_proposal(role, "SUSTANCIAS"))

    def test_aliases_do_not_clone_chemical_records(self):
        self.assertEqual(role_metadata("ELETRICO")["display_name"], "Eléctrico")
        self.assertEqual(role_metadata("GASFITERIA")["canonical_role"], "GASFITER")
        for role in ("HOJALATERIA (ALIAS)", "PAISAJISMO (REVISAR HDS)"):
            self.assertTrue(role_metadata(role)["source_only"])
            self.assertIsNone(task_proposal(role, "IRL"))
            self.assertIsNone(task_proposal(role, "SUSTANCIAS"))

    def test_gas_duplicate_is_detected_with_row_number_and_alias(self):
        rows = [
            ("Fila 1 · Despliegue y preparación de frentes para GASFITER", "P", "R", "M"),
            ("Fila 14 · Despliegue y preparación de frentes para GASFITERIA", "P", "R", "M"),
        ]
        self.assertTrue(any("1 tareas repetidas" in i for i in risk_row_issues("GASFITER", rows)))

    def test_inappropriate_tasks_and_unsafe_wording_block(self):
        sections = ["Tarea: Uso de maquinaria vibratoria (Vibrador de hormigón)\nPeligro: Ruido\nRiesgo: Daño auditivo\nMedidas: Uso obligatorio de fajas lumbares"]
        issues = matrix_issues("IRL", "ALFOMBRERO", sections)
        self.assertTrue(any("vibrador de hormigón" in i for i in issues))
        self.assertTrue(any("fajas" in i for i in issues))
        rows = [("Tarea", "Peligro", "", "Medida")]
        self.assertTrue(risk_row_issues("CARPINTERO", rows))

    def test_reference_hds_is_not_evidence(self):
        hds = ["Productos inherentes a la labor específica"] + ["texto"] * 11
        self.assertTrue(matrix_issues("SUSTANCIAS", "IMPERMEABILIZADOR", hds))
        rows = [parse_risk(section) for section in proposal_for("CARPINTERO")["sections"]]
        self.assertTrue(irl_document_issues("CARPINTERO", rows, hds, ""))
        self.assertTrue(irl_document_issues("CARPINTERO", rows, ["Producto identificado"] * 12, "Ficha", unchanged_catalog=True))
        # No se puede convertir ausencia de hallazgos heurísticos en aprobación técnica.
        self.assertEqual(proposal_for("CARPINTERO")["status"], "draft_requires_site_validation")

    def test_same_products_flag_for_cross_role_review(self):
        current = {"sections": ["Pintura"] * 12}
        roles = [{"cargo": name, "cells": [{"kind": "SUSTANCIAS", "current": current}]} for name in ("PINTOR", "PAISAJISMO (REVISAR HDS)")]
        alerts = catalog_findings(roles)
        self.assertEqual(len(alerts), 2)

    def test_pts_duplicate_task_place(self):
        sections = ["texto"] * 17
        self.assertTrue(any("lugares" in issue for issue in matrix_issues("PTS", "ALBANIL", sections)))

if __name__ == "__main__":
    unittest.main()
