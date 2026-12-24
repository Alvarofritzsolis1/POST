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
                        contrato_fecha_inicio="24-12-2026", fecha_induccion="24-12-2026")
        with fitz.open(TEMPLATE) as template, fitz.open(stream=raw, filetype="pdf") as filled:
            self.assertEqual(len(filled), 13)
            self.assertEqual(sum(len(list(p.widgets())) for p in filled), 178)
            for idx, page in enumerate(filled):
                self.assertEqual(page.rect, template[idx].rect)
                self.assertEqual(page.get_text(clip=fitz.Rect(0,0,page.rect.width,170)),
                                 template[idx].get_text(clip=fitz.Rect(0,0,page.rect.width,170)))
                for widget in page.widgets():
                    self.assertEqual(widget.field_value or "", expected.get(widget.field_name, ""))
                if idx >= 6:
                    self.assertEqual(page.get_pixmap().samples,template[idx].get_pixmap().samples)

    def test_no_reuse_or_unknown_site_address(self):
        first = render_contractor_induction(self.company, "Obra A", "Calle A", date(2026,12,24))
        other = dict(self.company, name="Otra Empresa", representative_name="Otra Persona")
        second = render_contractor_induction(other, "Obra B", "", date(2026,12,25))
        with fitz.open(stream=first, filetype="pdf") as a, fitz.open(stream=second,filetype="pdf") as b:
            self.assertIn("Constructora Ejemplo SpA",a[0].get_text())
            self.assertNotIn("Constructora Ejemplo SpA",b[0].get_text())
            self.assertIn("Otra Empresa",b[0].get_text())
            self.assertIn("25-12-2026",b[0].get_text())
            self.assertEqual(next(w.field_value for w in b[0].widgets() if w.field_name=="obra_direccion"),"")

    def test_refuses_clipping(self):
        with self.assertRaises(ValueError):
            render_contractor_induction(dict(self.company,name="W"*300), "Obra", "", date(2026,12,24))


if __name__=="__main__":
    unittest.main()
