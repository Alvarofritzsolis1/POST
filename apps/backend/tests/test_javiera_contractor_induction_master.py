"""The 2026 PDF master must preserve the manual pages and synchronized fields."""
from datetime import date
import unittest
import fitz

from app.javiera_contractor_induction import FIELDS, TEMPLATE, render_contractor_induction


class ContractorInductionMasterTests(unittest.TestCase):
    def setUp(self):
        self.company = dict(name="Constructora Ejemplo SpA", rut="76.000.000-0",
                            representative_name="Juan Pérez González", representative_rut="12.345.678-5",
                            address="Av. Ejemplo 120", email="contacto@example.cl",
                            phone="+56 9 1234 5678", specialty="Carpintería")

    def test_master_widgets_and_manual_pages(self):
        raw = render_contractor_induction(self.company, "Obra Ejemplo", "Calle Ejemplo 10", date(2026, 12, 24))
        expected = {v: self.company[k] for k, v in FIELDS.items()}
        expected.update(obra_nombre="Obra Ejemplo", obra_direccion="Calle Ejemplo 10",
                        contrato_fecha_inicio="24-12-2026", fecha_induccion="24-12-2026",
                        fecha_recepcion_reglamento="24-12-2026",
                        fecha_recepcion_programa="24-12-2026",
                        fecha_recepcion_evaluacion="24-12-2026",
                        test_nombre="Juan Pérez González", test_rut="12.345.678-5",
                        test_fecha="24-12-2026")
        for i in range(1, 6):
            expected.update({
                f"pts_{i:02d}_trabajador_nombre": "Juan Pérez González",
                f"pts_{i:02d}_trabajador_rut": "12.345.678-5",
                f"pts_{i:02d}_especialidad": "Carpintería",
                f"pts_{i:02d}_fecha_dia": "24",
                f"pts_{i:02d}_fecha_mes": "12",
                f"pts_{i:02d}_fecha_anio_ultimo_digito": "6",
            })
        seen = set()
        with fitz.open(TEMPLATE) as template, fitz.open(stream=raw, filetype="pdf") as filled:
            self.assertEqual(len(filled), 13)
            self.assertEqual(sum(len(list(p.widgets())) for p in filled), 178)
            for idx, page in enumerate(filled):
                self.assertEqual(page.rect, template[idx].rect)
                self.assertEqual(page.get_text(clip=fitz.Rect(0,0,page.rect.width,170)),
                                 template[idx].get_text(clip=fitz.Rect(0,0,page.rect.width,170)))
                # All original printed content (including the blank signature lines)
                # must remain pixel-identical. Only the allowed form widgets change.
                self.assertEqual(page.get_pixmap(annots=False).samples,
                                 template[idx].get_pixmap(annots=False).samples)
                original_widgets = list(template[idx].widgets())
                actual_widgets = list(page.widgets())
                self.assertEqual([(w.field_name, w.rect, w.field_type) for w in actual_widgets],
                                 [(w.field_name, w.rect, w.field_type) for w in original_widgets])
                for widget in actual_widgets:
                    self.assertEqual(widget.field_value or "", expected.get(widget.field_name, ""),
                                     f"Página {idx + 1}: {widget.field_name}")
                    seen.add(widget.field_name)
                    if widget.field_name not in expected:
                        self.assertEqual(page.get_pixmap(clip=widget.rect).samples,
                                         template[idx].get_pixmap(clip=widget.rect).samples)
            self.assertTrue(set(expected).issubset(seen))
            self.assertEqual(len(seen), 158)
            self.assertEqual(sum(w.field_name == "test_nombre" for p in filled for w in p.widgets()), 2)

    def test_no_reuse_or_unknown_site_address(self):
        first = render_contractor_induction(self.company, "Obra A", "Calle A", date(2026,12,24))
        other = dict(self.company, name="Otra Empresa", representative_name="Otra Persona",
                     representative_rut="11.111.111-1", specialty="Gasfitería")
        second = render_contractor_induction(other, "Obra B", "", date(2027,1,5))
        with fitz.open(stream=first, filetype="pdf") as a, fitz.open(stream=second,filetype="pdf") as b:
            self.assertIn("Constructora Ejemplo SpA",a[0].get_text())
            self.assertNotIn("Constructora Ejemplo SpA",b[0].get_text())
            self.assertIn("Otra Empresa",b[0].get_text())
            self.assertIn("05-01-2027",b[0].get_text())
            self.assertEqual(next(w.field_value for w in b[0].widgets() if w.field_name=="obra_direccion"),"")
            for page in b:
                self.assertNotIn("Juan Pérez González", page.get_text())
            for i in range(1, 6):
                fields = {w.field_name: w.field_value for w in b[i + 5].widgets()}
                self.assertEqual(fields[f"pts_{i:02d}_trabajador_nombre"], "Otra Persona")
                self.assertEqual(fields[f"pts_{i:02d}_trabajador_rut"], "11.111.111-1")
                self.assertEqual(fields[f"pts_{i:02d}_especialidad"], "Gasfitería")
                self.assertEqual(fields[f"pts_{i:02d}_fecha_dia"], "05")
                self.assertEqual(fields[f"pts_{i:02d}_fecha_mes"], "01")
                self.assertEqual(fields[f"pts_{i:02d}_fecha_anio_ultimo_digito"], "7")
                self.assertEqual(fields[f"pts_{i:02d}_procedimiento_manual"], "")
            for idx, key in [(2, "reglamento"), (4, "programa"), (5, "evaluacion")]:
                self.assertEqual(next(w.field_value for w in b[idx].widgets()
                                      if w.field_name == "fecha_recepcion_" + key), "05-01-2027")
            self.assertEqual(next(w.field_value for w in b[11].widgets()
                                  if w.field_name == "test_fecha"), "05-01-2027")
            self.assertEqual(next(w.field_value for w in b[12].widgets()
                                  if w.field_name == "test_nombre"), "Otra Persona")

    def test_refuses_year_outside_printed_prefix(self):
        with self.assertRaises(ValueError):
            render_contractor_induction(self.company, "Obra", "", date(2030, 1, 1))

    def test_refuses_clipping(self):
        with self.assertRaises(ValueError):
            render_contractor_induction(dict(self.company,name="W"*300), "Obra", "", date(2026,12,24))


if __name__=="__main__":
    unittest.main()
