import json
import os
import shutil
import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


PANEL = "http://127.0.0.1:8766"
PORTAL = "https://www.chiletrabajos.cl"
APP = Path(__file__).with_name("app.mjs")


class ConnectionTest(unittest.TestCase):
    def start_panel(self, profile_root):
        process = subprocess.Popen(
            ["node", str(APP)],
            env={**os.environ, "LOCALAPPDATA": profile_root},
            stdout=subprocess.DEVNULL,
        )
        self.addCleanup(self.stop_panel, process)
        for _ in range(50):
            if process.poll() is not None:
                self.fail("ChileBot no inició. Comprueba que el puerto 8766 esté libre.")
            try:
                self.status()
            except URLError:
                time.sleep(0.1)
            else:
                return process
        self.fail("El panel no respondió.")

    @staticmethod
    def stop_panel(process):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)

    @staticmethod
    def status():
        with urlopen(PANEL + "/status", timeout=5) as response:
            return json.load(response)

    def test_panel_tracks_session_and_reuses_open_profile_after_restart(self):
        with TemporaryDirectory(dir=Path.cwd()) as root, sync_playwright() as playwright:
            process = self.start_panel(root)
            self.assertEqual(self.status()["connection"], "closed")
            chromium = os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium")
            with playwright.chromium.launch_persistent_context(
                Path(root) / "ChileBot-CDP",
                executable_path=chromium,
                args=["--remote-debugging-port=0"],
            ) as browser:
                def fixture(route):
                    if route.request.url == PORTAL + "/empleadores/welcome":
                        route.fulfill(
                            content_type="text/html",
                            body='<form action="/empleadores/login"><input type="password"></form>',
                        )
                    elif route.request.url == PORTAL + "/empleadores/bienvenido":
                        route.fulfill(
                            content_type="text/html",
                            body='<a href="/empleadores/salir">Cerrar sesión</a>',
                        )
                    elif route.request.url.startswith(PANEL + "/"):
                        route.continue_()
                    else:
                        route.abort()

                browser.route("**/*", fixture)
                portal = browser.pages[0]
                portal.goto(PORTAL + "/empleadores/welcome")
                self.assertEqual(self.status()["connection"], "sign-in")

                panel = browser.new_page()
                panel.goto(PANEL)
                badge = panel.locator("#connection-status")
                expect(badge).to_have_text("Inicia sesión")
                portal.goto(PORTAL + "/empleadores/bienvenido")
                expect(badge).to_have_text("Conectado", timeout=7000)

                self.stop_panel(process)
                self.start_panel(root)
                self.assertEqual(self.status()["connection"], "connected")

                portal.goto(PORTAL + "/empleadores/welcome")
                self.assertEqual(self.status()["connection"], "sign-in")
            self.assertEqual(self.status()["connection"], "closed")

    def test_demo_button_completes_local_form_without_contacting_portal(self):
        with TemporaryDirectory(dir=Path.cwd()) as root, sync_playwright() as playwright:
            self.start_panel(root)
            chromium = os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium")
            with playwright.chromium.launch_persistent_context(
                Path(root) / "ChileBot-CDP",
                executable_path=chromium,
                args=["--remote-debugging-port=0"],
            ) as browser:
                external = []

                def local_only(route):
                    if route.request.url.startswith(PANEL + "/"):
                        route.continue_()
                    else:
                        external.append(route.request.url)
                        route.abort()

                browser.route("**/*", local_only)
                panel = browser.pages[0]
                panel.goto(PANEL)
                with browser.expect_page() as launched:
                    panel.get_by_role("button", name="Probar con un ejemplo de carpintero").click()

                demo = launched.value
                expect(demo).to_have_url(PANEL + "/empleadores/demo")
                expect(demo.get_by_role("status")).to_have_text("Prueba completada · Publicación Gratuita · $0")
                expect(demo.get_by_label("Título")).to_have_value("Carpintero de obra")
                expect(demo.get_by_label("Ciudad")).to_have_value("1022")
                expect(demo.get_by_role("radio", name="Publicación Gratuita")).to_be_checked()
                expect(demo.locator("button")).to_have_count(0)
                expect(panel.locator("#status")).to_contain_text("No se envió ninguna oferta.")
                self.assertEqual(external, [])

    def test_galant_import_requires_confirmation_and_activates_portal_button_once(self):
        with TemporaryDirectory(dir=Path.cwd()) as root, sync_playwright() as playwright:
            self.start_panel(root)
            chromium = os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium")
            with playwright.chromium.launch_persistent_context(
                Path(root) / "ChileBot-CDP",
                executable_path=chromium,
                args=["--remote-debugging-port=0"],
            ) as browser:
                offer_url = PORTAL + "/empleadores/publicar"
                fixture = APP.with_name("demo.html").read_text(encoding="utf8").replace(
                    "</form>",
                    '<button type="button" id="botonguardar">Finalizar y Publicar Oferta</button></form>'
                    '<a href="/empleadores/salir">Cerrar sesión</a>'
                    '<script>window.sent = 0;'
                    'document.querySelector("#botonguardar").onclick = () => window.sent++;</script>',
                )

                def intercept(route):
                    if route.request.url == offer_url:
                        route.fulfill(content_type="text/html; charset=UTF-8", body=fixture)
                    elif route.request.url.startswith(PANEL + "/"):
                        route.continue_()
                    else:
                        route.abort()

                browser.route("**/*", intercept)
                portal = browser.pages[0]
                portal.goto(offer_url)
                panel = browser.new_page()
                panel.goto(PANEL)
                draft = {
                    "schema": "galant.chiletrabajos.offer.v1",
                    "requirementId": "fixture-123",
                    "offer": {
                        "titulo": "Carpintero de obra",
                        "empresa": "Empresa de la simulación",
                        "email": "ensayo@example.test",
                        "vacantes": "1",
                        "ubicacion": "Santiago",
                        "categoria": "Operarios",
                        "pais": "Chile",
                        "tipo_trabajo": "Full-time",
                        "confidencial": "No",
                        "descripcion": "Labores de carpintería de obra.",
                    },
                }
                panel.locator("#galant-offer").set_input_files({
                    "name": "aviso-chiletrabajos.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(draft).encode(),
                })
                expect(panel.locator("[name=titulo]")).to_have_value("Carpintero de obra")
                publish = panel.get_by_role("button", name="Confirmar publicación en Chiletrabajos")
                expect(publish).to_be_hidden()
                panel.get_by_role("button", name="Preparar vista previa").click()
                expect(publish).to_be_visible()
                self.assertEqual(portal.evaluate("window.sent"), 0)

                panel.once("dialog", lambda dialog: dialog.accept())
                publish.click()
                expect(panel.locator("#status")).to_contain_text("Confirma el resultado y el ID o enlace")
                self.assertEqual(portal.evaluate("window.sent"), 1)

                panel.locator("[name=titulo]").fill("Carpintero para obra")
                panel.get_by_role("button", name="Preparar vista previa").click()
                expect(publish).to_be_visible()
                panel.once("dialog", lambda dialog: dialog.accept())
                publish.click()
                expect(panel.locator("#status")).to_contain_text("Ya se registró un intento")
                self.assertEqual(portal.evaluate("window.sent"), 1)


if __name__ == "__main__":
    unittest.main()
