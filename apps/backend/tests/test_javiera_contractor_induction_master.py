"""Native 13-page output: content, print size, original text and form integrity."""
from datetime import date
import re
import unittest

import fitz
from PIL import Image, ImageChops, ImageDraw
from app.javiera_contractor_induction import DATE_PARTS, FIELDS, TEMPLATE, render_contractor_induction
from app.javiera_paper import A4, SCALE, letter_rect_to_a4, normalize_letter_pages


def compact(value):
    return re.sub(r"\s+", "", value)


class ContractorInductionMasterTests(unittest.TestCase):
    def setUp(self):
        self.company=dict(name="Constructora Ejemplo SpA",rut="76.123.456-0",
                          representative_name="Juan Pérez González",representative_rut="12.345.678-5",
                          address="Av. Ejemplo 120",email="contacto@example.cl",
                          phone="+56 9 1234 5678",specialty="Carpintería")

    def render(self, company=None, **kwargs):
        return render_contractor_induction(company or self.company,"Obra Ejemplo","Calle Ejemplo 10",
                                           date(2026,12,24),**kwargs)

    def assert_values(self, doc, company, special_name=None, special_rut=None, start=None):
        name,rut,rep,rep_rut,specialty=(company[k] for k in
               ("name","rut","representative_name","representative_rut","specialty"))
        expected=[
            [*company.values(),"Obra Ejemplo","Calle Ejemplo 10"],
            ["Obra Ejemplo",name,rut,rep,rep_rut,"24-12-2026"],
            [name,rep,rep_rut,"24-12-2026"],
            [name,rut,rep,rep_rut,specialty],
            [rep,rep_rut,specialty,"24-12-2026"],
            [name,rut,rep,rep_rut,"24-12-2026"],
            *([[rep,rep_rut,specialty,"24-12-2026"]]*5),
            [rep,rep_rut,"24-12-2026"],[rep]]
        if special_name: expected[3]+=[special_name,special_rut]
        if start: expected[0]+=[start.strftime("%d-%m-%Y")]
        for i,values in enumerate(expected):
            page=doc[i]
            extracted=compact(page.get_text())
            for value in values:
                self.assertIn(compact(value),extracted,(i+1,value))
            self.assertNotIn("202.......",page.get_text())
            for b in page.get_text("dict")["blocks"]:
                for ln in b.get("lines",[]):
                    for span in ln["spans"]:
                        r=fitz.Rect(span["bbox"])
                        self.assertTrue(page.rect.contains(r), (i+1,span["text"],r))
                        if span["origin"][1]>175 and span["text"]!="C O N S T R U C T O R A" and any(len(span["text"].strip())>10 and compact(span["text"].strip()) in compact(v)
                               for v in values):
                            # Native real glyphs: known data must not be
                            # visually shortened by a low font size or x-scale.
                            self.assertGreaterEqual(span["size"],9.0*SCALE-.02,(i+1,span["text"]))
                            self.assertIn("Liberation",span["font"],(i+1,span["font"]))

    def test_master_widgets_and_manual_pages(self):
        start=date(2026,11,2)
        data=self.render(special_name="María González Silva",special_rut="11.111.111-1",contract_start=start)
        with fitz.open(TEMPLATE) as original, fitz.open(TEMPLATE) as scaled, fitz.open(stream=data,filetype="pdf") as doc:
            normalize_letter_pages(scaled)
            self.assertEqual(len(doc),13)
            self.assertEqual(sum(len(list(p.widgets())) for p in original),178)
            self.assertEqual(sum(len(list(p.widgets())) for p in doc),108)
            original_automatic=set(FIELDS.values())|DATE_PARTS|{"obra_nombre","obra_direccion","contrato_fecha_inicio",
                "fecha_induccion","fecha_recepcion_reglamento","fecha_recepcion_programa","fecha_recepcion_evaluacion",
                "test_nombre","test_rut","test_fecha","representante_especial_nombre","representante_especial_rut"}
            original_automatic|={f"pts_{i:02d}_{k}" for i in range(1,6)
                                 for k in ("trabajador_nombre","trabajador_rut","especialidad")}
            roots=re.findall(r"(\d+)\s+0\s+R",doc.xref_get_key(doc.pdf_catalog(),"AcroForm/Fields")[1])
            names={doc.xref_get_key(int(x),"T")[1] for x in roots}
            self.assertEqual(len(names),108)
            self.assertFalse(names&original_automatic)
            for i,p in enumerate(doc):
                self.assertAlmostEqual(p.rect.width,A4[0],places=2)
                self.assertAlmostEqual(p.rect.height,A4[1],places=2)
                self.assertEqual(p.rect,scaled[i].rect)
                manual={w.field_name:w.field_type for w in original[i].widgets()
                        if w.field_name not in original_automatic}
                self.assertEqual({w.field_name:w.field_type for w in p.widgets()},manual)
                for w in p.widgets():
                    self.assertFalse(w.field_value)
                    self.assertTrue(p.rect.contains(w.rect))
                    self.assertGreater(w.rect.width,5)
                # All changes are local to the register/header data, body
                # field sections or translated original block. Logos and
                # upper document-control text must remain pixel-identical.
                a,b=scaled[i].get_pixmap(annots=False),p.get_pixmap(annots=False)
                diff=ImageChops.difference(Image.frombytes("RGB",(a.width,a.height),a.samples),
                                           Image.frombytes("RGB",(b.width,b.height),b.samples))
                allowed=[(63,248,552,779),(63,191,567,783),(65,250,550,567),
                         (94,252,521,690),(65,286,551,677),(65,374,551,681),
                         *([(65,335,551,730)]*5),(92,182,524,779),(94,599,523,774)]
                draw=ImageDraw.Draw(diff)
                def mask(rect):
                    # Apply the same uniform paper transform; outward integer
                    # rounding includes antialiasing at the original boundary.
                    draw.rectangle(tuple(letter_rect_to_a4(fitz.Rect(rect)).irect),fill=(0,0,0))
                mask(allowed[i])
                if i==0: mask((331,123,441,137))
                if i in (11,12): mask((480,89,542,103))
                self.assertIsNone(diff.getbbox(),f"modificación fuera de zona permitida: página {i+1}")
            self.assert_values(doc,self.company,"María González Silva","11.111.111-1",start)
            # Retain the entire educational and prevention content, including
            # every question and PTS acknowledgement, not only header text.
            for i,clip in [(1,fitz.Rect(0,231,612,701)),(11,fitz.Rect(0,241,612,685)),
                           (12,fitz.Rect(0,155,612,575))]:
                original_text=original[i].get_text(clip=clip)
                for line in original_text.splitlines():
                    if line.strip():
                        self.assertIn(compact(line),compact(doc[i].get_text()),(i+1,line))
            for i in range(6,11):
                self.assertIn("P.T.S. RECEPCIONADO:",doc[i].get_text())
                self.assertIn("Firma recepción",doc[i].get_text())
            self.assertIn("N° Pág.: 1 de 2",doc[11].get_text())
            self.assertIn("N° Pág.: 2 de 2",doc[12].get_text())
            # Check actual editable widgets, not merely names or appearance.
            values={"empresa_mutualidad":"Mutual QA","empresa_numero_trabajadores":"12",
                    "pts_01_procedimiento_manual":"Procedimiento QA","test_puntaje_manual":"10",
                    "test_vf_01_manual":"V"}
            for page in doc:
                for w in page.widgets():
                    if w.field_name in values:
                        w.field_value=values[w.field_name];w.update()
            written=doc.tobytes()
        with fitz.open(stream=written,filetype="pdf") as reopened:
            actual={w.field_name:w.field_value for p in reopened for w in p.widgets()
                    if w.field_name in values}
            self.assertEqual(actual,values)

    def test_no_reuse_complete_date_unknown_address(self):
        first=self.render()
        other=dict(self.company,name="Otra Empresa",representative_name="Otra Persona",
                   representative_rut="11.111.111-1",specialty="Gasfitería")
        with self.assertRaises(ValueError): render_contractor_induction(other,"Obra B","",date(2030,1,5))
        second=render_contractor_induction(other,"Obra B","Calle B",date(2030,1,5))
        with fitz.open(stream=first,filetype="pdf") as a,fitz.open(stream=second,filetype="pdf") as b:
            self.assertIn("Constructora Ejemplo SpA",a[0].get_text())
            self.assertNotIn("Constructora Ejemplo SpA",b[0].get_text())
            self.assertIn("Otra Empresa",b[0].get_text())
            self.assertIn("Calle B",b[0].get_text())
            self.assertNotIn("Calle Ejemplo 10",b[0].get_text())
            self.assertNotIn("05-01-2030",b[0].get_text()) # no fictitious start
            start=next(w for w in b[0].widgets() if w.field_name=="contrato_fecha_inicio")
            self.assertFalse(start.field_value)
            for page in b:self.assertNotIn("Juan Pérez González",page.get_text())
            for idx in (1,2,4,5,6,7,8,9,10,11): self.assertIn("05-01-2030",b[idx].get_text())
            for i in range(1,6):
                for v in ("Otra Persona","11.111.111-1","Gasfitería"):
                    self.assertIn(v,b[i+5].get_text())
                self.assertEqual([(w.field_name,w.field_value or "") for w in b[i+5].widgets()],
                                 [(f"pts_{i:02d}_procedimiento_manual","")])
            self.assertIn("Otra Persona",b[12].get_text())
            self.assertEqual({w.field_name for w in b[3].widgets()},
                             {"representante_especial_nombre","representante_especial_rut"})

    def test_long_typical_values_and_clipping_protection(self):
        c=dict(self.company,name="CONSTRUCTORA SERVICIOS INTEGRALES DE INGENIERÍA Y MONTAJES INDUSTRIALES DEL SUR LIMITADA",
                        representative_name="MARÍA DEL CARMEN DE LOS ÁNGELES GONZÁLEZ FERNÁNDEZ",
                        specialty="INSTALACIONES ELÉCTRICAS Y SISTEMAS DE BAJA TENSIÓN")
        raw=self.render(c,special_name=c["representative_name"],special_rut=c["representative_rut"])
        with fitz.open(stream=raw,filetype="pdf") as doc:
            self.assert_values(doc,c,c["representative_name"],c["representative_rut"])
            self.assertEqual(len(doc),13)
        # Accepted lengths must not fail merely because an old field was
        # narrow. Verify substantially longer single-field examples as well.
        for key,limit in (("name",240),("representative_name",180),("specialty",180)):
            long=dict(self.company,**{key:(" ".join([c[key]]*5))[:limit].strip()})
            raw=self.render(long)
            with fitz.open(stream=raw,filetype="pdf") as doc:self.assert_values(doc,long)
        with self.assertRaises(ValueError):
            self.render(dict(self.company,name="Nombre\nilegible"))


if __name__=="__main__":
    unittest.main()
