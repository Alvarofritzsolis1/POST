"""Run isolated worker probes with controlled responses and no real portal access."""

import json
import os
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from urllib.error import URLError
from playwright.sync_api import sync_playwright

origin = "https://www.chiletrabajos.cl"
base = origin + "/empleadores/"
token = "local-audit-only-no-real-credentials"
name = "Carpintería de interiores"
offer = dict(
    titulo=name,
    empresa="Empresa QA",
    email="equipo@example.test",
    vacantes="1",
    ubicacion="Santiago",
    categoria="Operarios",
    pais="Chile",
    tipo_trabajo="Full-time",
    confidencial="No",
    ocultar_email="Si",
    descripcion="Trabajo de carpintería en interiores.\nRequisitos solicitados",
)
tools = Path(__file__).resolve().parents[1]
form = (tools / "chilebot-local/demo.html").read_text()
logout = '<a href="/empleadores/salir">Salir</a>'
button = '<button id="botonguardar" type="button">Finalizar y Publicar Oferta</button>'
form = form.replace(
    "</form>",
    '<select name="ocultar_email"><option>Si</option></select>'
    + button
    + "</form>"
    + logout,
)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]


def request(path, body):
    req = Request(
        "http://127.0.0.1:" + str(port) + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
    )
    with urlopen(req, timeout=50) as response:
        return json.load(response)


with (
    TemporaryDirectory(dir=Path.cwd()) as root,
    ThreadPoolExecutor() as pool,
    sync_playwright() as pw,
):
    proc = subprocess.Popen(
        ["node", str(tools / "chiletrabajos-server/worker.mjs")],
        env={
            "PATH": os.environ["PATH"],
            "CHILETRABAJOS_WORKER_TOKEN": token,
            "CHILETRABAJOS_DATA_DIR": root,
            "CHILETRABAJOS_PORT": str(port),
            "CHILETRABAJOS_CHROMIUM": "/nonexistent",
        },
    )
    try:
        for _ in range(50):
            try:
                if request("/record?id=test", None)["state"] == "new":
                    break
            except URLError:
                time.sleep(0.1)
        with pw.chromium.launch_persistent_context(
            Path(root) / "profile",
            executable_path=os.environ.get("CHILEBOT_TEST_CHROMIUM")
            or shutil.which("chromium"),
            service_workers="block",
            args=[
                "--remote-debugging-port=0",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        ) as browser:
            page = browser.pages[0]

            def call(path, body):
                fut = pool.submit(request, path, body)
                while not fut.done():
                    page.wait_for_timeout(50)
                return fut.result()

            def intercept(route):
                req = route.request

                def html(text):
                    route.fulfill(body=text, content_type="text/html; charset=utf-8")

                if req.url == base + "publicar" and req.method == "GET":
                    js = 'const b=document.getElementById("botonguardar");'
                    if case in ("plans", "challenge"):
                        msg = (
                            "Límite de avisos"
                            if case == "plans"
                            else "Verificación de seguridad"
                        )
                        js += (
                            'b.onclick=()=>{document.body.insertAdjacentHTML("beforeend","<div role=alert>'
                            + msg
                            + '</div>")}'
                        )
                    elif case == "validation":
                        js += 'b.onclick=()=>{document.body.insertAdjacentHTML("beforeend","<div role=alert>Datos incompletos</div>")}'
                    elif case not in (
                        "no_handler",
                        "other_offer",
                        "delayed_rows",
                        "preclick",
                    ):
                        js += 'b.onclick=async()=>{const r=await fetch("/empleadores/publicar",{method:"POST",body:new FormData(b.form)});if(!r.ok){document.body.insertAdjacentHTML("beforeend","<div role=alert>Rechazado</div>");return;}'
                        if case == "invalid_fields":
                            js = js.replace("Rechazado", "Campos incompletos")
                        if case not in ("accepted_late", "delayed_receipt"):
                            js += 'location.href="/empleadores/detalle/NzY1";'
                        if case == "delayed_receipt":
                            js += 'setTimeout(()=>location.href="/empleadores/detalle/NzY1",14500);'
                        js += "}"
                    return html(form + "<script>" + js + "</script>")
                if req.url == base + "publicar" and req.method == "POST":
                    posts.append(req.method)
                    return route.fulfill(
                        status=422 if case in ("http422", "invalid_fields") else 201,
                        body="{}",
                        content_type="application/json",
                    )
                if req.url == base + "detalle/NzY1":
                    return html("<h1>Comprobante</h1>")
                if req.url == base + "ofertas":
                    reads.append(True)
                    if case == "preclick":
                        page.locator("#botonguardar").evaluate("(b)=>b.disabled=true")

                    def row(id):
                        return f'<tr><td>{name}</td><td>{status}</td><td><a href="/trabajo/{id}">Abrir</a></td></tr>'

                    visible = (
                        len(reads) > 1
                        and case
                        in (
                            "other_offer",
                            "happy",
                            "rejected",
                            "review",
                            "delayed_rows",
                        )
                    ) or case == "visible_after"
                    rows = row(765) if visible else ""
                    if case == "delayed_rows" and len(reads) == 1:
                        rows = (
                            '<script>setTimeout(()=>document.querySelector("table").insertAdjacentHTML("beforeend",'
                            + json.dumps(row(765))
                            + "),900)</script>"
                        )
                    if case == "two_rows":
                        rows = row(765) + row(766)
                    return html(
                        logout
                        + "<table><tr><th>Título</th><th>Estado</th><th>Acciones</th></tr>"
                        + rows
                        + "</table>"
                    )
                return route.abort()

            browser.route("**/*", intercept)
            # State, diagnosis, observed POST count. The fixture receives all browser requests.
            scenarios = {
                "preclick": ("validation_error", None, 0),
                "happy": ("published", None, 1),
                "review": ("under_review", None, 1),
                "rejected": ("rejected", None, 1),
                "invalid_fields": ("correction_required", "invalid_response", 1),
                "http422": ("verification_pending", "invalid_response", 1),
                "other_offer": ("verification_pending", "unlinked_match", 0),
                "delayed_rows": ("verification_pending", "unlinked_match", 0),
                "accepted_late": ("verification_pending", "receipt_missing", 1),
                "validation": ("verification_pending", "portal_validation", 0),
                "plans": ("verification_pending", "plans", 0),
                "challenge": ("verification_pending", "challenge", 0),
                "no_handler": ("verification_pending", "no_post", 0),
                "delayed_receipt": ("verification_pending", "receipt_missing", 1),
            }
            for case, expected in scenarios.items():
                posts, reads = [], []
                status = {"rejected": "Rechazada", "review": "En revisión"}.get(
                    case, "Activa"
                )
                rid = case.replace("_", "-")
                command = {"id": rid, "offer": offer}
                result = call("/publish", command)
                print(case, result, flush=True)
                assert (
                    result["state"],
                    result.get("reason"),
                    len(posts),
                ) == expected, (case, result, posts)
                assert (result.get("url") is not None) == (case == "happy")
                assert name not in json.dumps(result, ensure_ascii=False)
                if case == "preclick":
                    assert call("/record?id=" + rid, None) == {"state": "new"}
                    continue
                assert call("/publish", command) == result
                assert len(posts) == expected[2]
                if case == "review":
                    case = "visible_after"
                    status = "Activa"
                    active = call("/verify", {"id": rid})
                    assert active["state"] == "published" and active["offerId"] == "765"
                    assert len(posts) == 1
                elif case == "accepted_late":
                    case = "visible_after"
                    assert call("/verify", {"id": rid})["reason"] == "unlinked_match"
                    assert len(posts) == 1
                elif case == "invalid_fields":
                    assert call("/publish", {**command, "retryOf": "stale"}) == result
                    assert len(posts) == 1
                    case = "happy"
                    reads.clear()
                    corrected = {
                        **command,
                        "retryOf": result["attemptedAt"],
                        "offer": {**offer, "vacantes": "2"},
                    }
                    ok = call("/publish", corrected)
                    assert ok["state"] == "published", ok
                    assert call("/publish", corrected) == ok and len(posts) == 2
                elif case == "delayed_receipt":
                    page.wait_for_url(base + "detalle/NzY1", timeout=8000)
                    case = "two_rows"
                    late = call("/verify", {"id": rid})
                    assert late["state"] == "published" and late["offerId"] == "765", (
                        late
                    )
                    assert len(posts) == 1
    finally:
        proc.terminate()
        proc.wait(timeout=5)
