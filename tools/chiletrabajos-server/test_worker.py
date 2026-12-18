import base64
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
                        service_workers="block",
                        args=["--remote-debugging-port=0",
                              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]) as browser:
                    saved = []
                    auxiliary = []
                    delayed = False
                    expire_session = False
                    change_before_click = False
                    price_change = None
                    title_link = False
                    listing_available = True
                    fail_form = False
                    redirect_to_plan = False
                    bare_requests = []
                    fail_list = False
                    resources = []
                    hold_image = False
                    screenshot = '<form action="/empleadores/login"><input type="password"></form>'
                    form = FORM.replace('action="/empleadores/publicar"', f'action="{PORTAL}/empleadores/publicar"').replace("</form>",
                        '<button id="botonguardar" type="button">Finalizar y Publicar Oferta</button></form>'
                        '<a href="/empleadores/salir">Cerrar sesión</a>'
                        '<script>document.querySelector("#botonguardar").onclick=async()=>{'
                        'const receipt=await fetch("/empleadores/publicar",{method:"POST",body:new FormData(document.forms[0])});'
                        'await fetch("/evento",{method:"POST"});'
                        'location.href=await receipt.text();};</script>')

                    # A slow image keeps readyState interactive. The real form is usable.
                    form += '<img src="/delayed-image"><a href="http://[">bad link</a>'
                    form = form.replace(
                        '<label>Título', '<input type="hidden" name="method" value="unused"><label>Título')
                    form = form.replace('<option>Full-time</option>', '<option>Full-time</option><option>Part-time &amp; Full-time</option>')
                    form = form.replace('</form>', '<select name="ocultar_email"><option>Si</option></select></form>')

                    def detail(id):
                        return "/empleadores/detalle/" + base64.b64encode(str(id).encode()).decode()

                    def listing_row(id):
                        if title_link:
                            return (f'<tr><td></td><td>En revisión</td><td><a href="{detail(id)}">{TITLE}</a></td>'
                                    '<td><button>Acciones</button></td></tr>')
                        return (f'<tr><td><input type="checkbox"></td><td>Activa</td>'
                                f'<td><div>{TITLE}</div><div>2026-12-16 / Concepción</div></td>'
                                f'<td><a href="{detail(id)}">Ver Detalle</a></td></tr>')

                    def intercept(route):
                        url = route.request.url
                        if url == "https://chiletrabajos.cl/empleadores/welcome":
                            bare_requests.append(url)
                            route.fulfill(body=screenshot, content_type="text/html")
                        elif url.startswith("https://chiletrabajos.cl/"):
                            bare_requests.append(url)
                            route.fulfill(body=f'<script>location.replace("{EMPLOYER}bienvenido")</script>', content_type="text/html")
                        elif url == EMPLOYER + "bienvenido":
                            route.fulfill(body='<a href="/empleadores/salir">Cerrar sesión</a>', content_type="text/html")
                        elif url == EMPLOYER + "welcome":
                            route.fulfill(body=screenshot, content_type="text/html")
                        elif url == EMPLOYER + "publicar" and route.request.method == "GET":
                            if redirect_to_plan:
                                route.fulfill(body='<script>location.replace("/empleadores/planes/landing")</script>', content_type="text/html")
                            elif fail_form:
                                route.abort()
                            else:
                                route.fulfill(body='<script>location.replace("/empleadores/publicar/")</script>', content_type="text/html")
                        elif url == EMPLOYER + "planes/landing":
                            route.fulfill(body='<a href="/empleadores/salir">Cerrar sesión</a>', content_type="text/html")
                        elif url == EMPLOYER + "publicar/":
                            route.fulfill(body=form, content_type="text/html; charset=utf-8")
                        elif url == PORTAL + "/delayed-image":
                            if hold_image:
                                resources.append(route)
                            else:
                                route.abort()
                        elif url == EMPLOYER + "ofertas":
                            if expire_session:
                                route.fulfill(body=screenshot, content_type="text/html")
                                return
                            if change_before_click:
                                page.locator("#botonguardar").evaluate("(button) => button.disabled = true")
                            if price_change and not saved:
                                page.locator("#total_pago").evaluate(price_change)
                            if fail_list:
                                route.abort()
                                return
                            row = listing_row(765) if saved else ""
                            if delayed:
                                row += listing_row(766) + listing_row(767)
                            table = ('<table><tr><th></th><th>Estado</th><th>Título</th><th>Acciones</th></tr>'
                                     + row + '</table>') if listing_available else ''
                            route.fulfill(body='<a href="/empleadores/salir">Cerrar sesión</a>' + table,
                                          content_type="text/html; charset=utf-8")
                        elif url == EMPLOYER + "publicar" and route.request.method == "POST":
                            saved.append(url)
                            route.fulfill(body=detail(764 + len(saved)))
                        elif url == PORTAL + "/evento" and route.request.method == "POST":
                            auxiliary.append(url)
                            route.fulfill(status=204)
                        elif url.startswith(EMPLOYER + "detalle/"):
                            route.fulfill(body='<h1>Tu oferta fue publicada correctamente</h1>', content_type="text/html")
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
                    page.goto(EMPLOYER + "publicar", wait_until="domcontentloaded")
                    page.wait_for_url(EMPLOYER + "publicar/", wait_until="domcontentloaded")
                    check = subprocess.Popen(["node", str(WORKER), "--check-portal"],
                                             env={**os.environ, "CHILETRABAJOS_DATA_DIR": root},
                                             stdout=subprocess.PIPE, text=True)
                    deadline = time.monotonic() + 25
                    while check.poll() is None and time.monotonic() < deadline:
                        page.wait_for_timeout(70)
                    output = check.communicate(timeout=2)[0]
                    self.assertEqual(check.returncode, 0, output)
                    self.assertIn("EMPLOYER_FORM=ready", output)
                    self.assertIn("EMPLOYER_FREE_PLAN=available INITIAL_TOTAL=zero", output)
                    self.assertIn("EMPLOYER_LISTING=ready", output)
                    self.assertIn("EMPLOYER_FREE_PLAN=available AFTER_LISTING_TOTAL=zero", output)
                    self.assertEqual(saved, [])
                    self.assertEqual(page.locator('[name="titulo_oferta"]').input_value(), "")
                    self.assertEqual(bare_requests, [])
                    self.assertIn("EMPLOYER_ROUTE=expected HOST=www", output)
                    redirect_to_plan = True
                    plan = call("/publish", {"id": "qa-1", "offer": OFFER})
                    self.assertIn("pantalla de planes", plan["message"])
                    self.assertEqual(call("/record?id=qa-1"), {"state": "new"})
                    self.assertEqual(saved, [])
                    redirect_to_plan = False
                    fail_form = True
                    failed = call("/publish", {"id": "qa-1", "offer": OFFER})
                    self.assertEqual(failed["stage"], "form")
                    self.assertIn("No se envió", failed["message"])
                    fail_form = False
                    hold_image = True
                    fail_list = True
                    failed = call("/publish", {"id": "qa-1", "offer": OFFER})
                    self.assertEqual(failed["stage"], "listing")
                    self.assertIn("No se envió", failed["message"])
                    fail_list = False
                    hold_image = False
                    self.assertTrue(resources)
                    for resource in resources:
                        resource.abort()
                    self.assertEqual(saved, [])
                    self.assertEqual(call("/record?id=qa-1"), {"state": "new"})
                    listing_available = False
                    self.assertEqual(call("/publish", {"id": "qa-1", "offer": OFFER})["state"], "validation_error")
                    self.assertEqual(saved, [])
                    self.assertEqual(call("/record?id=qa-1"), {"state": "new"})
                    listing_available = True
                    # The portal can still change while the worker reads the baseline.
                    change_before_click = True
                    blocked = call("/publish", {"id": "qa-1", "offer": OFFER})
                    self.assertEqual(blocked["state"], "validation_error", blocked)
                    self.assertIn("No se envió", blocked["message"])
                    self.assertEqual(call("/record?id=qa-1"), {"state": "new"})
                    self.assertEqual(saved, [])
                    change_before_click = False
                    # The listing opens between the initial free-plan check and the click.
                    for price_change, expected in [
                        ("t => t.textContent = '$5.990 Pesos'", "distinto de $0"),
                        ("t => t.textContent = '$0 + IVA'", "formato"),
                        ("t => t.textContent = 'Calculando…'", "calcular"),
                        ("t => t.remove()", "no muestra"),
                        ("t => t.after(t.cloneNode(true))", "varios"),
                        ("t => t.hidden = true", "visible"),
                        ("t => setTimeout(() => t.textContent = '$999', 410)", "distinto de $0"),
                    ]:
                        with self.subTest(expected=expected):
                            blocked = call("/publish", {"id": "qa-1", "offer": OFFER})
                            self.assertEqual(blocked["state"], "validation_error", blocked)
                            self.assertIn(expected, blocked["message"])
                            self.assertIn("No se envió", blocked["message"])
                            self.assertEqual(call("/record?id=qa-1"), {"state": "new"})
                            self.assertEqual(saved, [])
                    price_change = """t => {
                        t.textContent = 'Calculando…';
                        setTimeout(() => t.textContent = '$ 0 CLP', 820);
                    }"""
                    result = call("/publish", {"id": "qa-1", "offer": {
                        **OFFER, "tipo_trabajo": "Part-time & Full-time", "ocultar_email": "Si",
                        "descripcion": "Se busca equipo con experiencia en pintura de casas.\nDisponibilidad inmediata.",
                    }})
                    self.assertEqual(result["state"], "published", result)
                    self.assertEqual(result["offerId"], "765")
                    self.assertEqual(result["url"], PORTAL + "/trabajo/765")
                    self.assertEqual(result["portalStatus"], "Activa")
                    self.assertEqual(call("/publish", {"id": "qa-1", "offer": OFFER}), result)
                    self.assertEqual(call("/record?id=qa-1"), result)
                    self.assertEqual(len(saved), 1)
                    self.assertEqual(len(auxiliary), 1)
                    self.assertEqual(result["httpStatus"], 200)

                    # A real row and receipt still cannot prove a successful
                    # transport if the historical record lacks that evidence.
                    for key, metadata, reason in [
                        ("legacy", {}, "legacy_unverified"),
                        ("partial", {"transport": "responded"}, "response_missing"),
                    ]:
                        rid = "qa-receipt-" + key
                        record = Path(root) / "attempts" / (rid + ".json")
                        record.write_text(json.dumps({"state": "verification_pending", "title": TITLE,
                                                     "baseline": [], "receiptId": "765", **metadata}))
                        blocked = call("/verify", {"id": rid})
                        self.assertEqual(blocked["state"], "verification_pending", blocked)
                        self.assertEqual(blocked["reason"], reason)
                        self.assertNotIn("url", blocked)
                        self.assertEqual(call("/publish", {"id": rid, "offer": OFFER}), blocked)
                        self.assertEqual(len(saved), 1)
                        self.assertEqual(len(auxiliary), 1)

                    price_change = None
                    uncertain = call("/publish", {"id": "qa-2", "offer": OFFER})
                    self.assertEqual(uncertain["state"], "verification_pending")
                    self.assertEqual(uncertain["reason"], "receipt_pending")
                    self.assertNotIn(TITLE, json.dumps(uncertain))
                    self.assertEqual(call("/publish", {"id": "qa-2", "offer": OFFER}), uncertain)
                    self.assertEqual(uncertain["httpStatus"], 200)
                    page.goto(EMPLOYER + "bienvenido")
                    self.assertEqual(call("/status")["state"], "connected")
                    expire_session = True
                    disconnected = call("/verify", {"id": "qa-2"})
                    self.assertEqual(disconnected["state"], "verification_pending")
                    self.assertEqual(disconnected["reason"], "login")
                    self.assertEqual(call("/status")["state"], "not_connected")
                    self.assertEqual(call("/login/open", {})["state"], "login")
                    expire_session = False
                    fail_list = True
                    self.assertEqual(call("/verify", {"id": "qa-2"})["reason"], "listing_unavailable")
                    fail_list = False
                    self.assertEqual(len(saved), 2)
                    delayed = True
                    title_link = True
                    verified = call("/verify", {"id": "qa-2"})
                    self.assertEqual(verified["state"], "under_review")
                    self.assertEqual(verified["offerId"], "766")
                    self.assertEqual(verified["portalStatus"], "En revisión")
                    # Repeated status reads open fresh background targets. A target
                    # listed before its document can run must not stall or resubmit.
                    for _ in range(12):
                        result = call("/verify", {"id": "qa-2"})
                        self.assertEqual(result["state"], "under_review", result)
                        self.assertEqual(result["offerId"], "766")
                        self.assertEqual(len(saved), 2)
                    # Old attempts have no receipt. Never guess between two matching offers.
                    legacy = Path(root) / "attempts" / "qa-legacy.json"
                    legacy.write_text(json.dumps({"state": "verification_pending", "title": TITLE,
                                                  "baseline": [PORTAL + "/trabajo/765/"]}))
                    ambiguous = call("/verify", {"id": "qa-legacy"})
                    self.assertEqual(ambiguous["reason"], "ambiguous")
                    self.assertEqual(call("/publish", {"id": "qa-legacy", "offer": OFFER}), ambiguous)
                    self.assertEqual(len(saved), 2)
                    self.assertEqual(bare_requests, [])
                    page.wait_for_timeout(100)
            finally:
                process.terminate()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
