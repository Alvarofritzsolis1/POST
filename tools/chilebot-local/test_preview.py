import json
import os
import shutil
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


PORTAL = "https://www.chiletrabajos.cl"
FORM = """
<form>
  <label>Título<input name="title" required></label>
  <label>Descripción<textarea name="description" required></textarea></label>
  <label>Categoría<select name="category" required>
    <option value="">Elige una opción</option>
    <option value="construction">Construcción</option>
  </select></label>
  <label><input type="radio" name="plan" value="free">Publicación gratuita</label>
  <label><input type="radio" name="plan" value="paid" checked>Plan pagado</label>
  <button>Finalizar y Publicar Oferta</button>
</form>
<script>
  window.submissions = 0;
  const form = document.querySelector('form');
  form.addEventListener('submit', event => {
    event.preventDefault();
    window.submissions++;
  });
</script>
"""
OFFER = {
    "titulo": "Carpintero de obra",
    "categoria": "Construcción",
    "descripcion": "Datos para una prueba controlada del formulario.",
}


class PreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        chromium = os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium")
        cls.browser = cls.playwright.chromium.launch(executable_path=chromium)
        cls.addClassCleanup(cls.browser.close)
        cls.script = Path(__file__).with_name("portal.js").read_text(encoding="utf8")

    def form(self, content=FORM, path="/empleadores/publicar"):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.route("**/*", lambda route: route.fulfill(body=content, content_type="text/html; charset=UTF-8"))
        page.goto(PORTAL + path)
        return page

    def preview(self, page, offer=OFFER):
        session = page.context.new_cdp_session(page)
        try:
            result = session.send("Runtime.evaluate", {
                "expression": f"({self.script})({json.dumps(offer)}, {json.dumps(PORTAL)})",
                "returnByValue": True,
            })
            self.assertNotIn("exceptionDetails", result)
            return result["result"]["value"]
        finally:
            session.detach()

    def test_fill_and_verify_without_submitting(self):
        page = self.form()
        self.assertEqual(self.preview(page, offer=None), {"ready": True})
        self.assertEqual(page.locator('[name="title"]').input_value(), "")
        self.assertEqual(self.preview(page), {"ready": True})
        self.assertEqual(page.locator('[name="title"]').input_value(), OFFER["titulo"])
        self.assertEqual(page.locator('[name="category"]').input_value(), "construction")
        self.assertEqual(page.locator('[name="description"]').input_value(), OFFER["descripcion"])
        self.assertTrue(page.locator('[value="free"]').is_checked())
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_rejects_dropdown_value_missing_from_portal(self):
        page = self.form()
        result = self.preview(page, {**OFFER, "categoria": "Opción ausente"})
        self.assertIn("categoria", result["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_rejects_same_option_label_with_different_values(self):
        page = self.form(FORM.replace("</select>", '<option value="other">Construcción</option></select>'))
        self.assertIn("categoria", self.preview(page)["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_rejects_required_field_added_by_portal(self):
        page = self.form(FORM.replace("<button>", '<input name="extra" required><button>'))
        self.assertIn("faltan datos válidos", self.preview(page)["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_rejects_value_overwritten_during_filling(self):
        page = self.form(FORM + """
        <script>
          form.elements.category.addEventListener('change', () => {
            form.elements.title.value = '';
          });
        </script>
        """)
        self.assertIn("Campos modificados por el portal: titulo", self.preview(page)["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_rejects_ambiguous_free_plan(self):
        page = self.form(FORM.replace(
            "<button>",
            '<label><input type="radio" name="plan" value="other">Publicación gratuita</label><button>',
        ))
        self.assertIn("verificar el plan gratuito", self.preview(page)["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)

    def test_ignores_non_employer_page(self):
        page = self.form(path="/chtlogin")
        self.assertEqual(self.preview(page), {"waiting": True})
        self.assertEqual(page.locator('[name="title"]').input_value(), "")

    def test_only_explicit_visible_zero_allows_final_click(self):
        page = self.form("""
        <form id="detalle_oferta" method="post" action="/empleadores/publicar">
          <input name="titulo_oferta" value="Carpintero de obra">
          <label><input type="radio" name="publicacion" value="free" checked>Publicación gratuita</label>
          <label><input type="radio" name="publicacion" value="paid">Plan pagado</label>
          <strong id="total_pago">$0 Pesos</strong>
          <button type="button" id="botonguardar" onclick="window.clicks++">Finalizar y Publicar Oferta</button>
        </form>
        <script>window.clicks=0</script>
        """)
        total = page.locator("#total_pago")

        def check(mode):
            return page.evaluate(f"mode => ({self.script})("
                                 f"{{titulo:'Carpintero de obra'}}, {json.dumps(PORTAL)}, mode)", mode)

        for amount in ("$0 Pesos", "$0", "$ 0 CLP", "CLP $0", "0 pesos", "Total a pagar: $0.-", "$0,00"):
            with self.subTest(amount=amount):
                total.evaluate("(el, text) => el.textContent=text", amount)
                self.assertEqual(check("check"), {"ready": True})
        for amount in ("$1.000", "$0,01", "$0 + IVA", "$0 / $990", "USD $0", "0", "", "Gratis", "$0.500"):
            with self.subTest(amount=amount):
                total.evaluate("(el, text) => el.textContent=text", amount)
                self.assertIn("error", check("publish"))
        total.evaluate("t => t.innerHTML = '$0<span hidden>9000</span>'")
        self.assertIn("error", check("publish"))
        total.evaluate("t => t.textContent='$0'")
        page.locator('[value="paid"]').check()
        audit = check("audit")
        self.assertEqual(audit["totalStatus"], "zero")
        self.assertEqual(audit["freePlan"], "available")
        self.assertTrue(page.locator('[value="paid"]').is_checked())
        self.assertIn("error", check("publish"))
        page.locator('[value="free"]').check()
        self.assertEqual(check("check"), {"ready": True})
        total.evaluate("t => t.textContent='$9900'")
        self.assertEqual(check("publish")["totalStatus"], "nonzero")
        total.evaluate("t => {t.textContent='$0'; document.body.append(t)}")
        self.assertEqual(check("publish")["totalStatus"], "outside")
        self.assertEqual(page.evaluate("window.clicks"), 0)

    def test_preview_random_carpenter_vacancy_using_visible_portal_fields(self):
        page = self.form("""
        <form id="detalle_oferta" method="post" action="/empleadores/publicar">
          <input name="titulo_oferta" placeholder="Titulo de la oferta" required>
          <input name="publicado_por" placeholder="* Nombre de la empresa que saldrá en la publicación" required>
          <input name="email_oferta" type="email" placeholder="Email" required>
          <label>Vacantes<input name="vacantes" type="number" value="1"></label>
          <label>Ciudad *<select name="ciudades" required><option value="">[Elegir]</option>
            <option value="city-1">Santiago</option>
            <option value="city-1">Santiago</option></select></label>
          <label>Categoría *<select name="categoria_oferta" required><option value="">[Elegir]</option>
            <option value="category-1">Operarios</option></select></label>
          <label>Oferta Confidencial *<select name="pueden_comentar"><option>No</option></select></label>
          <label>Pais *<input name="pais" value="Chile" readonly></label>
          <span id="job-type">Tipo Trabajo *</span>
          <select name="tipo_trabajo" aria-labelledby="job-type" required><option value="">[Elegir]</option>
            <option value="ft">Full-time</option></select>
          <label>Ocultar Email<select name="ocultar_email"><option>Si</option><option>No</option></select></label>
          <label>¿Oferta elegible ley inclusión?<select name="inclusion"><option>Si</option><option>No</option></select></label>
          <label>Descripción Oferta *<textarea name="desc_of" required></textarea></label>
          <table>
            <tr><td><input type="radio" name="publicacion" value="paid" checked></td>
              <td><span>Publicación Oro</span><small>Más visitas</small></td><td>$5990 Pesos</td></tr>
            <tr><td><label><input type="radio" name="publicacion" value="free">Publicación Gratuita<p>Visibilidad Normal</p></label></td><td>0 Días</td></tr>
          </table>
          <div id="total_pago">$0 Pesos</div>
          <button>Finalizar y Publicar Oferta</button>
        </form>
        <script>
          window.submissions = 0;
          const form = document.querySelector('form');
          form.addEventListener('submit', event => {
            event.preventDefault();
            window.submissions++;
          });
        </script>
        """)
        result = self.preview(page, {
            "titulo": "Carpintero de obra (ensayo local)",
            "empresa": "Empresa de ensayo",
            "email": "vacantes@example.invalid",
            "vacantes": "2",
            "ubicacion": "Santiago",
            "categoria": "Operarios",
            "confidencial": "No",
            "pais": "Chile",
            "tipo_trabajo": "Full-time",
            "descripcion": "Vacante ficticia para verificar el rellenado en un formulario controlado.",
        })
        self.assertEqual(result, {"ready": True})
        self.assertEqual(page.locator('[name="publicado_por"]').input_value(), "Empresa de ensayo")
        self.assertEqual(page.locator('[name="vacantes"]').input_value(), "2")
        self.assertEqual(page.locator('[name="tipo_trabajo"]').input_value(), "ft")
        self.assertEqual(page.locator('[name="pais"]').input_value(), "Chile")
        self.assertEqual(page.locator('[name="ocultar_email"]').input_value(), "Si")
        self.assertEqual(page.locator('[name="inclusion"]').input_value(), "Si")
        self.assertTrue(page.locator('[value="free"]').is_checked())
        self.assertEqual(page.evaluate("window.submissions"), 0)

        page.locator("#total_pago").evaluate("(total) => total.textContent = '$5990 Pesos'")
        self.assertIn("distinto de $0", self.preview(page, {"titulo": OFFER["titulo"]})["error"])
        self.assertEqual(page.evaluate("window.submissions"), 0)


if __name__ == "__main__":
    unittest.main()
