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


if __name__ == "__main__":
    unittest.main()
