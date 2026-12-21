"""Chromium acceptance of the actual studio component with synthetic API responses."""
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
from playwright.sync_api import expect


def check_studio(browser, url: str, output: Path, frontend: Path):
    entry = """import React from 'react';
import {createRoot} from 'react-dom/client';
import Studio from './src/JavieraStudio';
createRoot(document.getElementById('root')).render(<Studio onBack={()=>{}}/>);"""
    with NamedTemporaryFile(mode='w', suffix='.tsx', prefix='qa-studio-', dir=frontend, delete=False) as f:
        f.write(entry)
        path = Path(f.name)
    page = browser.new_page(viewport={"width": 1366, "height": 768}, accept_downloads=True)
    errors, calls = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    archive = BytesIO()
    with ZipFile(archive, "w") as z:
        z.writestr("inventario.json", "{}")

    def api(route):
        req = route.request
        calls.append(req.url)
        if req.url.endswith("/drafts/Izaje/original-pdf"):
            assert req.method == "POST" and req.post_data_json == {"expected_revision": 1}
            return route.fulfill(status=409, json={"detail": "Libro de prueba sin publicar"})
        if "/export?" in req.url:
            return route.fulfill(content_type="application/zip", body=archive.getvalue())
        if req.url.endswith("/catalog"):
            return route.fulfill(json=[{"code":"pts","title":"PTS de prueba","area":"Prevención",
                                        "fields":[{"key":"role","label":"Cargo","type":"text"}]}])
        if req.url.endswith("/dossiers"):
            return route.fulfill(json=[dict(id=n, person_name=n, company_name="Empresa de prueba",
                                            site_name="Obra", shared={"role":"Carpintero"}) for n in ("Alfa", "Beta")])
        if "/dossiers/Beta/drafts" in req.url:
            activity = req.post_data_json["activity"] if req.method == "POST" else "Corte"
            data = dict(id=activity, revision=1, code="pts", provenance={"reference":None},
                        content=dict(title="PTS "+activity, values={"role":"Carpintero","extra.activity":activity},
                                     blocks=[], header="", footer=""),
                        status=dict(missing_fields=[], missing_blocks=[], errors=[]))
            return route.fulfill(json=data if req.method == "POST" else [data])
        errors.append("Unexpected request " + req.url)
        route.abort()

    try:
        page.route("**/api/v1/**", api)
        page.route("**/__studio_qa.html", lambda route: route.fulfill(content_type="text/html", body=
            """<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
            <div id="root"></div><script type="module">
            import RefreshRuntime from '/@react-refresh';
            RefreshRuntime.injectIntoGlobalHook(window);
            window.$RefreshReg$=()=>{}; window.$RefreshSig$=()=>type=>type;
            window.__vite_plugin_react_preamble_installed__=true;
            </script><script type="module" src="/@vite/client"></script>"""
            f'<script type="module" src="/{path.name}"></script>'))
        page.goto(url + "/__studio_qa.html")
        def button(name):
            return page.get_by_role("button", name=name, exact=True)
        expect(button("Configuración")).to_be_visible(timeout=20000)
        button("Configuración").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        dialog.get_by_role("combobox").select_option("interno")
        expect(button("Descargar ZIP")).to_be_disabled()
        dialog.get_by_role("combobox").select_option("revision")
        dialog.get_by_placeholder("Todos los cargos").fill("Carpintero")
        page.screenshot(path=output / "studio-export.png")
        with page.expect_download() as download:
            button("Descargar ZIP").click()
        assert download.value.suggested_filename == "javiera-revision.zip"
        assert download.value.path().read_bytes() == archive.getvalue()
        assert any(c.endswith("/export?role=Carpintero") for c in calls)
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        page.locator(".js-doc-grid input").check()
        button("Continuar").click()
        page.get_by_role("radio", name="Alfa", exact=False).check()
        page.get_by_placeholder("Buscar expediente…").fill("Beta")
        expect(button("Abrir centro de edición")).to_be_disabled()
        page.get_by_role("radio", name="Beta", exact=False).check()
        button("Abrir centro de edición").click()
        page.get_by_label("Actividad del PTS").fill("Izaje")
        button("Preparar seleccionados").click()
        expect(page.locator(".js-side-list")).to_contain_text("PTS Izaje")
        expect(page.locator(".js-count")).to_have_class("js-count red")
        expect(button("PDF con formato del libro")).to_be_enabled()
        button("PDF con formato del libro").click()
        expect(page.locator(".js-original [role=alert]")).to_have_text("Libro de prueba sin publicar")
        for width in (1366, 390):
            page.set_viewport_size({"width":width,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=output / f"studio-{width}.png", full_page=True)
        assert not errors, errors
        print("PASS Javiera Studio Chromium: export, dossier selection, PTS, incomplete status, desktop/mobile")
    finally:
        page.close()
        path.unlink(missing_ok=True)
