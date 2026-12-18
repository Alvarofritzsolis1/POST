"""Verify the actual GALANT form and confirmation flow with offline responses."""

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
app = root / "apps/frontend"
bundle = subprocess.run(
    [
        "node_modules/.bin/esbuild",
        "--bundle",
        "--loader=tsx",
        "--jsx=automatic",
        '--define:process.env.NODE_ENV="production"',
    ],
    cwd=app,
    input="""import { createRoot } from 'react-dom/client';
import NetworkChiletrabajos from './src/NetworkChiletrabajos';
createRoot(document.querySelector('main')).render(<NetworkChiletrabajos admin />)""",
    text=True,
    capture_output=True,
    check=True,
).stdout
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ.get("CHILEBOT_TEST_CHROMIUM")
        or shutil.which("chromium")
    )
    for connection in ("not_connected", "connected"):
        page = browser.new_page(
            viewport={"width": 1363, "height": 720}, timezone_id="America/Santiago"
        )
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        calls = []

        def serve(route):
            path = urlsplit(route.request.url).path
            if path == "/":
                return route.fulfill(body="<main></main>", content_type="text/html")
            calls.append((route.request.method, path.rsplit("/", 1)[-1]))
            if path.endswith("/connection"):
                return route.fulfill(json={"state": connection})
            if path.endswith("/requirements"):
                return route.fulfill(
                    json={
                        "rows": [
                            dict(
                                state="published",
                                title="Pintura",
                                id="demo",
                                site="QA",
                                workers=1,
                                public_summary="Trabajos en obra",
                            )
                        ]
                    }
                )
            if path.endswith("/demo"):
                return route.fulfill(
                    json={
                        "state": "verification_pending",
                        "attemptedAt": "2026-12-18T13:57:00Z",
                    }
                )
            if path.endswith("/verify"):
                if calls.count(("POST", "verify")) == 1:
                    return route.fulfill(
                        json={"state": "verification_pending", "reason": "login"}
                    )
                if calls.count(("POST", "verify")) == 2:
                    return route.fulfill(
                        json={
                            "state": "verification_pending",
                            "reason": "receipt_pending",
                        }
                    )
                if calls.count(("POST", "verify")) == 3:
                    return route.fulfill(
                        json={
                            "state": "under_review",
                            "portalStatus": "En revisión",
                            "offerId": "765",
                        }
                    )
                return route.fulfill(
                    json={
                        "state": "published",
                        "portalStatus": "Activa",
                        "url": "https://www.chiletrabajos.cl/trabajo/765",
                        "offerId": "765",
                    }
                )
            raise AssertionError(path)

        page.route("**/*", serve)
        page.goto("https://example.test/")
        page.add_style_tag(path=app / "src/network.css")
        page.add_script_tag(content=bundle)
        page.locator("#chiletrabajos-requirement").select_option("demo")
        expect(
            page.get_by_text("Publicación sin confirmar", exact=False)
        ).to_be_visible()
        expect(
            page.get_by_role("button", name="Publicar en Chiletrabajos")
        ).to_have_count(0)
        expect(
            page.get_by_role("link", name="Revisar Ofertas creadas en Chiletrabajos")
        ).to_have_attribute("href", "https://www.chiletrabajos.cl/empleadores/ofertas")
        check = page.get_by_role("button", name="Consultar estado")
        check.click()
        expect(page.get_by_role("button", name="Conectar cuenta")).to_be_visible()
        check.click()
        expect(
            page.get_by_text("devolvió un identificador", exact=False)
        ).to_be_visible()
        check.click()
        expect(
            page.get_by_text("Estado en Ofertas creadas: En revisión")
        ).to_be_visible()
        expect(page.get_by_role("link", name="Ver aviso 765")).to_have_count(0)
        expect(
            page.get_by_role("button", name="Publicar en Chiletrabajos")
        ).to_have_count(0)
        check.click()
        expect(page.get_by_role("link", name="Ver aviso 765")).to_be_visible()
        expect(page.get_by_text("Estado en Ofertas creadas: Activa")).to_be_visible()
        assert [c for c in calls if c[0] == "POST"] == [("POST", "verify")] * 4, calls
        assert not errors, errors
        print(connection, calls)
        page.close()
    page = browser.new_page()
    timestamp = "2026-12-18T15:42:00.000Z"
    sent = []

    def retry_api(route):
        path = urlsplit(route.request.url).path
        if path.endswith("/connection"):
            return route.fulfill(json={"state": "connected"})
        if path.endswith("/demo"):
            return route.fulfill(
                json={"state": "correction_required", "attemptedAt": timestamp}
            )
        if path.endswith("/publish"):
            sent.append(route.request.post_data_json)
            return route.fulfill(
                json={"state": "verification_pending", "reason": "no_post"}
            )
        return serve(route)

    page.route("**/*", retry_api)
    page.goto("https://example.test/")
    page.add_script_tag(content=bundle)
    page.locator("#chiletrabajos-requirement").select_option("demo")
    page.locator("[name=empresa]").fill("Equipo QA")
    page.locator("[name=email]").fill("contact@example.test")
    for field in ("ubicacion", "categoria", "tipo_trabajo", "confidencial"):
        page.locator("[name=" + field + "]").select_option(index=1)
    page.locator("#chiletrabajos-reviewed").check()
    submit = page.get_by_role("button", name="Confirmar envío corregido")
    page.once("dialog", lambda dialog: dialog.dismiss())
    submit.click()
    assert sent == []
    page.once("dialog", lambda dialog: dialog.accept())
    submit.click()
    expect(page.get_by_text("El navegador no detectó", exact=False)).to_be_visible()
    assert len(sent) == 1 and sent[0]["retryOf"] == timestamp and sent[0]["confirmed"]
    expect(submit).to_have_count(0)
    browser.close()
