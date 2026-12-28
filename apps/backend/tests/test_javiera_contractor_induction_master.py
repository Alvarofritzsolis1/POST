"""Preserve exact manual widgets and printed layout; verify real native text."""
from datetime import date
import re
import unittest

import fitz
from PIL import Image, ImageChops, ImageDraw

from app.javiera_contractor_induction import DATE_PARTS, FIELDS, TEMPLATE, render_contractor_induction


class ContractorInductionMasterTests(unittest.TestCase):
    def setUp(self):
        self.company = dict(name="Constructora Ejemplo SpA", rut="76.000.000-0",
                            representative_name="Juan Pérez González", representative_rut="12.345.678-5",
                            address="Av. Ejemplo 120", email="contacto@example.cl",
                            phone="+56 9 1234 5678", specialty="Carpintería")

    def expected_values(self):
        expected = {v: self.company[k] for k, v in FIELDS.items()}
        expected.update(obra_nombre="Obra Ejemplo", obra_direccion="Calle Ejemplo 10",
                        contrato_fecha_inicio="24-12-2026", fecha_induccion="24-12-2026",
                        fecha_recepcion_reglamento="24-12-2026", fecha_recepcion_programa="24-12-2026",
                        fecha_recepcion_evaluacion="24-12-2026",
                        test_nombre="Juan Pérez González", test_rut="12.345.678-5",
                        test_fecha="24-12-2026",
                        representante_especial_nombre="Juan Pérez González",
                        representante_especial_rut="12.345.678-5")
        for i in range(1, 6):
            expected.update({f"pts_{i:02d}_trabajador_nombre": "Juan Pérez González",
                             f"pts_{i:02d}_trabajador_rut": "12.345.678-5",
                             f"pts_{i:02d}_especialidad": "Carpintería"})
        return expected

    def test_master_widgets_and_manual_pages(self):
        raw = render_contractor_induction(self.company, "Obra Ejemplo", "Calle Ejemplo 10",
                                         date(2026, 12, 24), special_name="Juan Pérez González",
                                         special_rut="12.345.678-5")
        expected = self.expected_values()
        automatic = set(expected) | DATE_PARTS
        seen = set()
        with fitz.open(TEMPLATE) as template, fitz.open(stream=raw, filetype="pdf") as filled:
            self.assertEqual(len(filled), 13)
            self.assertEqual(sum(len(list(p.widgets())) for p in template), 178)
            self.assertEqual(sum(len(list(p.widgets())) for p in filled), 108)
            roots = re.findall(r"(\d+)\s+0\s+R", filled.xref_get_key(filled.pdf_catalog(), "AcroForm/Fields")[1])
            names = {filled.xref_get_key(int(x), "T")[1] for x in roots}
            self.assertEqual(len(names), 108)
            self.assertFalse(names & automatic)
            for idx, page in enumerate(filled):
                self.assertEqual(page.rect, template[idx].rect)
                self.assertEqual(page.get_text(clip=fitz.Rect(0, 0, page.rect.width, 170)),
                                 template[idx].get_text(clip=fitz.Rect(0, 0, page.rect.width, 170)))
                original_widgets = list(template[idx].widgets())
                actual_widgets = list(page.widgets())
                self.assertEqual([(w.field_name, w.rect, w.field_type) for w in actual_widgets],
                                 [(w.field_name, w.rect, w.field_type) for w in original_widgets
                                  if w.field_name not in automatic])
                # Preserve every genuinely manual widget and its appearance.
                for w in actual_widgets:
                    self.assertEqual(w.field_value or "", "")
                    self.assertEqual(page.get_pixmap(clip=w.rect).samples,
                                     template[idx].get_pixmap(clip=w.rect).samples)
                # The only changes to printed content are the values, the
                # missing representative row, and the complete PTS date.
                a, b = template[idx].get_pixmap(annots=False), page.get_pixmap(annots=False)
                before = Image.frombytes("RGB", (a.width, a.height), a.samples)
                after = Image.frombytes("RGB", (b.width, b.height), b.samples)
                diff = ImageChops.difference(before, after)
                mask = ImageDraw.Draw(diff)
                for w in original_widgets:
                    if w.field_name in expected:
                        seen.add(w.field_name)
                        self.assertIn(expected[w.field_name], page.get_text(),
                                      f"Página {idx+1}: {w.field_name}")
                        r = w.rect + (-5, -5, 5, 5)
                        mask.rectangle(tuple(r), fill=(0, 0, 0))
                if idx == 1:
                    mask.rectangle((64, 217, 553, 231), fill=(0, 0, 0))
                    self.assertIn("REPRESENTANTE LEGAL", page.get_text())
                    self.assertIn("Juan Pérez González", page.get_text())
                if 6 <= idx <= 10:
                    mask.rectangle((177, 546, 375, 572), fill=(0, 0, 0))
                    self.assertIn("24-12-2026", page.get_text())
                    self.assertNotIn("202.......", page.get_text())
                self.assertIsNone(diff.getbbox(), f"Cambios fuera de la zona autorizada: página {idx+1}")
            self.assertEqual(set(expected), seen)
            self.assertIn("Juan Pérez González", filled[12].get_text())
            # Fonts and baselines of native data match nearby printed labels.
            for idx, baseline, font in [(2, 427.79, "LiberationSans"), (3, 336.05, "LiberationSerif"),
                                        (4, 305.17, "LiberationSans"), (5, 451.40, "LiberationSans"),
                                        (6, 352.404, "LiberationSans"), (11, 197.09, "LiberationSans")]:
                spans = [s for b in filled[idx].get_text("dict")["blocks"] if "lines" in b
                         for line in b["lines"] for s in line["spans"]]
                self.assertTrue(any("Juan Pérez González" in s["text"] and font in s["font"]
                                    and abs(s["origin"][1] - baseline) <= 1 for s in spans), idx+1)

    def test_no_reuse_complete_date_unknown_address(self):
        first = render_contractor_induction(self.company, "Obra A", "Calle A", date(2026, 12, 24))
        other = dict(self.company, name="Otra Empresa", representative_name="Otra Persona",
                     representative_rut="11.111.111-1", specialty="Gasfitería")
        with self.assertRaises(ValueError):
            render_contractor_induction(other, "Obra B", "", date(2030, 1, 5))
        second = render_contractor_induction(other, "Obra B", "Calle B", date(2030, 1, 5))
        with fitz.open(stream=first, filetype="pdf") as a, fitz.open(stream=second, filetype="pdf") as b:
            self.assertIn("Constructora Ejemplo SpA", a[0].get_text())
            self.assertNotIn("Constructora Ejemplo SpA", b[0].get_text())
            self.assertIn("Otra Empresa", b[0].get_text())
            self.assertIn("Calle B", b[0].get_text())
            self.assertNotIn("Calle A", b[0].get_text())
            for page in b:
                self.assertNotIn("Juan Pérez González", page.get_text())
            for idx in (0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11):
                self.assertIn("05-01-2030", b[idx].get_text())
            for i in range(1, 6):
                self.assertIn("Otra Persona", b[i+5].get_text())
                self.assertIn("11.111.111-1", b[i+5].get_text())
                self.assertIn("Gasfitería", b[i+5].get_text())
                self.assertEqual([(w.field_name,w.field_value or "") for w in b[i+5].widgets()],
                                 [(f"pts_{i:02d}_procedimiento_manual", "")])
            self.assertIn("Otra Persona", b[12].get_text())
            self.assertEqual({w.field_name for w in b[3].widgets()},
                             {"representante_especial_nombre", "representante_especial_rut"})

    def test_long_typical_values_and_clipping_protection(self):
        cases = {
            "representative_name": "MARÍA DEL CARMEN DE LOS ÁNGELES GONZÁLEZ FERNÁNDEZ",
            "name": "CONSTRUCTORA Y SERVICIOS INTEGRALES DE OBRAS CIVILES SPA",
            "specialty": "INSTALACIONES ELÉCTRICAS Y SISTEMAS DE BAJA TENSIÓN",
        }
        raw = render_contractor_induction(dict(self.company, **cases), "Obra", "Calle", date(2026, 12, 24))
        with fitz.open(stream=raw, filetype="pdf") as doc:
            for value in cases.values():
                self.assertIn(value, doc[0].get_text())
            for idx in range(6, 11):
                self.assertIn(cases["representative_name"], doc[idx].get_text())
                self.assertIn(cases["specialty"], doc[idx].get_text())
        with self.assertRaises(ValueError):
            render_contractor_induction(dict(self.company, name="W"*300), "Obra", "Calle", date(2026, 12, 24))
        with self.assertRaises(ValueError):
            render_contractor_induction(dict(self.company, name="Nombre\nilegible"), "Obra", "Calle", date(2026, 12, 24))


if __name__ == "__main__":
    unittest.main()
