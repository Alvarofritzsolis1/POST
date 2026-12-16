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


if __name__ == "__main__":
    unittest.main()
