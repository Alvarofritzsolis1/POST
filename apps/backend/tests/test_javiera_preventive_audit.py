import unittest

from app.javiera_irl_role_drafts import ROLE_ROWS, COMMON_REVIEW_ROWS, occupation_rows, proposal_for
from app.javiera_preventive_audit import (
    matrix_issues, risk_row_issues, parse_risk, task_proposal, catalog_findings, irl_document_issues, hds_reference_issues,
)
from app.javiera_role_scope_drafts import ROLE_SCOPE, role_metadata
from app.javiera_pts_role_drafts import PPE, ACTIVITY_NAMES
from app.javiera_pts_release_checks import CHECKS
from app.javiera_pts_activities import activity_catalog, activity_profile
from app.javiera_role_identity import role_key
from app.javiera_role_risk_details import OUTDOOR, UV_ROW

class PreventiveAuditTests(unittest.TestCase):
    def test_entire_catalog_has_differentiated_role_drafts(self):
        self.assertEqual(len(ROLE_ROWS), 25)
        self.assertEqual(set(ROLE_ROWS), set(ROLE_SCOPE))
        self.assertEqual(set(ROLE_ROWS), set(PPE))
        self.assertEqual(len({rows for rows in ROLE_ROWS.values()}), 25)
        for role in ROLE_ROWS:
            for kind, expected in (("IRL", len(occupation_rows(role)) + len(COMMON_REVIEW_ROWS)), ("PTS", 17),
                                   ("PERFILES", 1), ("PUESTOS", 4)):
                with self.subTest(role=role, kind=kind):
                    proposal = task_proposal(role, kind)
                    self.assertEqual(proposal["status"], "draft_requires_site_validation")
                    self.assertEqual(len(proposal["sections"]), expected)
                    self.assertEqual(matrix_issues(kind, role, proposal["sections"]), [])
            self.assertIsNone(task_proposal(role, "SUSTANCIAS"))

    def test_irl_coverage_crosswalk_and_task_integrity(self):
        from app.javiera_irl_coverage import missing_coverage_tasks
        from app.javiera_role_risk_details import DETAILS, EXPOSURE_GAPS
        activity_count = 0
        self.assertEqual(set(EXPOSURE_GAPS), set(ROLE_ROWS))
        for role, base in ROLE_ROWS.items():
            proposal = proposal_for(role)
            rows = [parse_risk(section) for section in proposal["sections"]]
            coverage = proposal["activity_coverage"]
            self.assertEqual([item["activity"] for item in coverage], activity_catalog()[role])
            self.assertEqual({task for item in coverage for task in item["tasks"]},
                             {row[0] for row in base + DETAILS[role] + (EXPOSURE_GAPS[role],)})
            self.assertEqual(len(set(proposal["required_tasks"])), len(rows))
            self.assertEqual(missing_coverage_tasks(proposal["required_tasks"], rows), [])
            self.assertEqual(missing_coverage_tasks(proposal["required_tasks"], list(reversed(rows))), [])
            mutated = list(rows)
            mutated[0] = ("Tarea no vinculada", *mutated[0][1:])
            self.assertEqual(missing_coverage_tasks(proposal["required_tasks"], mutated), [rows[0][0]])
            activity_count += len(coverage)
        self.assertEqual(activity_count, 53)

    def test_activity_checks_complete_and_distinct(self):
        names = [name for names in ACTIVITY_NAMES.values() for name in names]
        self.assertEqual(len(names), 53)
        self.assertEqual(len(set(names)), 53)
        self.assertEqual(set(names), set(CHECKS))
        self.assertEqual(activity_catalog(), {role: list(activities) for role, activities in ACTIVITY_NAMES.items()})
        for role, activities in activity_catalog().items():
            for name in activities:
                profile = activity_profile(role, name)
                self.assertTrue(all(all(str(value).strip() for value in stage) for stage in profile["stages"]))
                self.assertIn(CHECKS[name][0], profile["prerequisites"])
                self.assertIn(CHECKS[name][1], profile["stop"])
                self.assertIn(CHECKS[name][2], profile["stages"][-1][3])
                profile["stages"][0][3] = "modified"
                self.assertIn(CHECKS[name][0], activity_profile(role, name)["stages"][0][3])
        self.assertIsNone(activity_profile("PINTOR", "Instalación de paneles SIP"))
        self.assertEqual(len(set(CHECKS.values())), 53)
        for role, activities in ACTIVITY_NAMES.items():
            pts = task_proposal(role, "PTS")["sections"]
            for activity in activities:
                self.assertIn(activity, pts[7])
                self.assertIn(CHECKS[activity][0], pts[10])
                self.assertIn(CHECKS[activity][1], pts[12])
                self.assertIn(CHECKS[activity][2], pts[15])
            self.assertNotEqual(pts[2], task_proposal(role, "PERFILES")["sections"][0])
            self.assertNotEqual(pts[3], pts[7])

    def test_all_53_native_pts_render_without_text_loss(self):
        import fitz
        from app.javiera_formats import initial
        from app.javiera_pts_profiles import apply_profile
        from app.javiera_studio import render_document
        count = 0
        for role, activities in activity_catalog().items():
            for name in activities:
                with self.subTest(role=role, activity=name):
                    data = {"role": role, "employer": {"name": "EMPRESA QA SINTÉTICA", "rut": "76.000.000-0"},
                            "worker": {"name": "PERSONA FICTICIA QA", "rut": "11.111.111-1"}, "site": {"name": "FAENA QA FICTICIA"},
                            "event": {"date": "2026-12-31", "pts_code": "PTS-QA", "pts_version": "1",
                                      "technical_owner": "QA SIN VALIDEZ", "work_front": "FRENTE QA",
                                      "risk_matrix": "MIPER QA SINTÉTICA",
                                      "control_references": "CONTROLES DE PRUEBA", "pts_scope": "ALCANCE DE PRUEBA",
                                      "emergency_plan": "PLAN QA: alarma A, ruta A, punto A, contacto QA",
                                      "stop_conditions": "DETENER EN PRUEBA", "work_closeout": "CIERRE QA"}}
                    content = initial("pts", data, activity=name)
                    content.header = "QA SINTÉTICA · SIN VALIDEZ"
                    content.title = "PTS — " + name
                    apply_profile(content, activity_profile(role, name))
                    raw = render_document("pts", content)
                    with fitz.open(stream=raw, filetype="pdf") as pdf:
                        self.assertTrue(all(abs(page.rect.width - 595.28) < 1 and abs(page.rect.height - 841.89) < 1 for page in pdf))
                        self.assertTrue(all(page.get_text().strip() for page in pdf))
                        all_text = " ".join(" ".join(page.get_text().split()) for page in pdf)
                        self.assertIn("Evidencia de cierre a registrar:", all_text)
                    count += 1
        self.assertEqual(count, 53)

    def test_all_25_native_irl_render_without_text_loss(self):
        import fitz
        from app.javiera_formats import initial
        from app.javiera_irl_dpr import WORK, COLUMNS
        from app.javiera_role_scope_drafts import ROLE_LIMITS
        from app.javiera_studio import Block, render_document
        for role in ROLE_ROWS:
            with self.subTest(role=role):
                data = {"role": role, "employer": {"name": "EMPRESA QA SINTÉTICA", "rut": "76.000.000-0"},
                        "worker": {"name": "PERSONA FICTICIA QA", "rut": "11.111.111-1"}, "site": {"name": "FAENA QA FICTICIA"},
                        "event": {"date": "2026-12-31", "effective_start_date": "2027-01-01",
                                  "instructor": "QA SIN VALIDEZ", "risk_matrix": "MIPER QA SINTÉTICA",
                                  "preventive_program": "PROGRAMA QA", "work_front": "FRENTE QA",
                                  "emergency_plan": "PLAN QA: alarma A, ruta A, punto A, contacto QA",
                                  "hds_reference": "Acta: QA-01 | Responsable: QA | Fecha: 2026-12-31 | Frente: FRENTE QA"}}
                content = initial("irl", data)
                content.header = "QA SINTÉTICA · SIN VALIDEZ"
                scope = ROLE_SCOPE[role]
                work = [scope[1] + " " + ROLE_LIMITS[role], *scope[2:]]
                content.blocks[0].text = "\n\n".join(f"{label}:\n{value}" for label, value in zip(WORK, work))
                content.blocks[1].text = "Consulte los peligros y riesgos de cada tarea en la matriz siguiente."
                pts = task_proposal(role, "PTS")["sections"]
                content.blocks[2].text = pts[3] + "\n\n" + pts[7] + "\n\nAntes de empezar, verificar los controles de la matriz y los criterios del PTS específico asignado; detener ante cambios o controles críticos ausentes."
                content.blocks[3].text = "Sin productos ni sustancias aplicables: EXCLUSIVAMENTE EJEMPLO SINTÉTICO DE MAQUETACIÓN, NO CORRESPONDE A UNA FAENA REAL."
                rows = [list(parse_risk(s)) for s in proposal_for(role)["sections"]]
                content.blocks.insert(3, Block(kind="table", title="Matriz IRL · riesgos y medidas", rows=[COLUMNS, *rows]))
                with fitz.open(stream=render_document("irl", content), filetype="pdf") as pdf:
                    self.assertEqual(len(pdf), 7 + (len(rows) + 3) // 4)
                    self.assertTrue(all(abs(page.rect.width - 595.28) < 1 and abs(page.rect.height - 841.89) < 1 for page in pdf))
                    self.assertTrue(all(page.get_text().strip() for page in pdf))

    def test_role_distinctions_and_uv(self):
        self.assertEqual(role_key(" Carpintero de terminaciones "), "CARPINTERIA EN TERMINACIONES")
        self.assertNotEqual(role_key("Carpintero"), role_key("Carpintero de terminaciones"))
        self.assertNotEqual(role_key("Soldador"), role_key("Estructurero metálico"))
        self.assertNotEqual(role_key("Gasfíter"), role_key("Camarero de redes sanitarias"))
        self.assertEqual(role_key("Instalador de panderetas/vibrados"), "INSTALADOR DE PANDERETAS / VIBRADOS")
        for role in ROLE_ROWS:
            self.assertEqual(UV_ROW in occupation_rows(role), role in OUTDOOR)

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

    def test_evidence_metadata_is_not_generic_confirmation(self):
        fields = ["Producto QA"] + ["Campo de ficha QA"] * 11
        self.assertTrue(hds_reference_issues(fields, "Ficha revisada"))
        self.assertTrue(hds_reference_issues(fields, "Producto: Otro | Fabricante: QA | Revisión: 1 | HDS: QA-001"))
        self.assertFalse(hds_reference_issues(fields, "Producto: Producto QA | Fabricante: QA | Revisión: 1 | HDS: QA-001"))
        absence = ["Actividad sin productos documentada"] + ["No aplica"] * 11
        self.assertTrue(hds_reference_issues(absence, "No usa productos"))
        self.assertFalse(hds_reference_issues(absence, "Acta: QA-001 | Responsable: QA | Fecha: 2026-12-31 | Frente: QA", work_front="QA"))
        self.assertTrue(hds_reference_issues(absence, "Acta: QA-001 | Responsable: QA | Fecha: 2026-12-31 | Frente: QA", work_front="Otra obra"))
        self.assertTrue(hds_reference_issues(["Producto QA\nSegundo QA"] + fields[1:], "Producto: Producto QA | Fabricante: QA | Revisión: 1 | HDS: QA-001"))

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
