import json
import os
import shutil
import socket
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright

WORKER = Path(__file__).with_name("worker.mjs")
PORTAL = "https://www.chiletrabajos.cl"
EMPLOYER = PORTAL + "/empleadores/"
TOKEN = "test-token-for-a-local-fixture-only"
TITLE = "Carpintero de obra"
OFFER = {
    "titulo": TITLE, "empresa": "Empresa QA", "email": "contact@example.test",
    "vacantes": "1", "ubicacion": "Santiago", "categoria": "Operarios", "pais": "Chile",
    "tipo_trabajo": "Full-time", "confidencial": "No", "descripcion": "Labores de carpintería de obra.",
}
FORM = Path(__file__).parents[1].joinpath("chilebot-local/demo.html").read_text(encoding="utf8")


class WorkerTest(unittest.TestCase):
    def test_hosted_browser_connection_publishes_and_confirms_once(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            port = server.getsockname()[1]
        address = f"http://127.0.0.1:{port}"
        with TemporaryDirectory(dir=Path.cwd()) as root, ThreadPoolExecutor() as pool, sync_playwright() as pw:
            process = subprocess.Popen(["node", str(WORKER)], env={**os.environ,
                "CHILETRABAJOS_DATA_DIR": root, "CHILETRABAJOS_PORT": str(port),
                "CHILETRABAJOS_WORKER_TOKEN": TOKEN,
            })

            def request(path, payload=None):
                req = Request(address + path, data=json.dumps(payload).encode() if payload is not None else None,
                              headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
                with urlopen(req, timeout=45) as response:
                    return json.load(response)

            try:
                for _ in range(80):
                    try:
                        if request("/record?id=qa-1") == {"state": "new"}:
                            break
                    except URLError:
                        time.sleep(.1)
                else:
                    self.fail("El worker no se inició.")
                with pw.chromium.launch_persistent_context(Path(root) / "profile",
                        executable_path=os.environ.get("CHILEBOT_TEST_CHROMIUM") or shutil.which("chromium"),
                        args=["--remote-debugging-port=0"]) as browser:
                    saved = []
                    delayed = False
                    screenshot = '<form action="/empleadores/login"><input type="password"></form>'
                    form = FORM.replace("</form>",
                        '<button id="botonguardar" type="button">Finalizar y Publicar Oferta</button></form>'
                        '<a href="/empleadores/salir">Cerrar sesión</a>'
                        '<script>document.querySelector("#botonguardar").onclick=()=>fetch("/empleadores/fixture-submit",{method:"POST"});</script>')

                    def intercept(route):
                        url = route.request.url
                        if url == EMPLOYER + "welcome":
                            route.fulfill(body=screenshot, content_type="text/html")
                        elif url == EMPLOYER + "publicar":
                            route.fulfill(body=form, content_type="text/html; charset=utf-8")
                        elif url == EMPLOYER + "ofertas":
                            row = f'<a href="/trabajo/carpintero-de-obra-765">{TITLE}</a>' if saved else ""
                            if delayed:
                                row += f'<a href="/trabajo/carpintero-de-obra-766">{TITLE}</a>'
                            route.fulfill(body='<a href="/empleadores/salir">Cerrar sesión</a>' + row, content_type="text/html; charset=utf-8")
                        elif url == EMPLOYER + "fixture-submit":
                            saved.append(url)
                            route.fulfill(body="accepted")
                        else:
                            route.abort()

                    browser.route("**/*", intercept)
                    page = browser.pages[0]

                    def call(path, payload=None):
                        future = pool.submit(request, path, payload)
                        deadline = time.monotonic() + 40
                        while not future.done() and time.monotonic() < deadline:
                            page.wait_for_timeout(70)
                        return future.result(timeout=2)

                    result = call("/login/open", {})
                    self.assertEqual(result["state"], "login")
                    self.assertGreater(len(result["image"]), 100)
                    page.goto(EMPLOYER + "publicar")
                    result = call("/publish", {"id": "qa-1", "offer": OFFER})
                    self.assertEqual(result["state"], "published", result)
                    self.assertEqual(result["offerId"], "765")
                    self.assertEqual(result["url"], PORTAL + "/trabajo/carpintero-de-obra-765")
                    self.assertEqual(call("/publish", {"id": "qa-1", "offer": OFFER}), result)
                    self.assertEqual(call("/record?id=qa-1"), result)
                    self.assertEqual(len(saved), 1)

                    uncertain = call("/publish", {"id": "qa-2", "offer": OFFER})
                    self.assertEqual(uncertain["state"], "verification_pending")
                    self.assertEqual(call("/publish", {"id": "qa-2", "offer": OFFER}), uncertain)
                    self.assertEqual(len(saved), 2)
                    delayed = True
                    verified = call("/verify", {"id": "qa-2"})
                    self.assertEqual(verified["state"], "published")
                    self.assertEqual(verified["offerId"], "766")
                    self.assertEqual(len(saved), 2)
            finally:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
