"""Chromium acceptance of the actual studio component with synthetic API responses."""
import base64
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from playwright.sync_api import expect


def check_studio(browser, url: str, output: Path, frontend: Path, pdf: bytes):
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
    def api(route):
        req = route.request
        calls.append(req.url)
        if req.url.endswith("/drafts/Izaje/pdf?expected_revision=1"):
            return route.fulfill(content_type="application/pdf", body=pdf)
        if req.url.endswith("/issued-pts") or "/issued-pts?" in req.url:
            return route.fulfill(json=[])
        if "/javiera/v166/history?" in req.url:
            return route.fulfill(json={"issues":[
                {"id":"recent","code":"ppe_delivery","issued_at":"2026-12-08T10:00:00Z","person_name":"Ana Pérez","person_rut":"12.345.678-5","company_name":"Empresa de prueba","site_name":"Obra"},
                {"id":"older","code":"irl","issued_at":"2026-11-30T10:00:00Z","person_name":"Beta","company_name":"Empresa de prueba","site_name":"Obra"}],
                "batches":[],"legacy_issues":[],"has_more":False})
        if req.url.endswith("/javiera/v166/issues/recent/pdf"):
            return route.fulfill(content_type="application/pdf",body=pdf)
        if req.url.endswith("/catalog"):
            return route.fulfill(json=[{"code":"pts","title":"PTS de prueba","area":"Prevención",
                                        "roles":["CARPINTERO"], "fields":[{"key":"role","label":"Cargo","type":"text"}]}])
        if "/javiera/v166/sources?" in req.url:
            # The default lot also queries documentary-only workers for the exact selected company.
            if "active_only=false" in req.url:
                assert "company_id=company" in req.url
                return route.fulfill(json={"sites":[{"id":"site","name":"Obra"}],
                    "companies":[], "people":[], "operational_companies":[], "operational_people":[]})
            assert "active_only=true" in req.url
            return route.fulfill(json={"sites":[{"id":"site","name":"Obra"}],
                "companies":[], "people":[], "operational_companies":[
                    {"id":"op-company","name":"Empresa de prueba","rut":"123","origin":"operational"}],
                "operational_people":[{"id":n,"name":n,"rut":"123","role":"CARPINTERO","origin":"operational"}
                                      for n in ("Alfa","Beta")] if "company_id=" in req.url else []})
        if req.url.endswith("/javiera/v166/companies") and req.method=="POST":
            assert req.post_data_json["active_only"]
            return route.fulfill(json={"id":"company","name":"Empresa de prueba","rut":"123","origin":"documentary","source_contractor_id":"op-company"})
        if req.url.endswith("/javiera/v166/people") and req.method=="POST":
            assert req.post_data_json["active_only"] and req.post_data_json["source_id"]=="Beta"
            return route.fulfill(json={"id":"Beta","name":"Beta","rut":"123","origin":"documentary"})
        if "/javiera/v166/dossiers/lookup?" in req.url:
            assert "person_id=Beta" in req.url
            return route.fulfill(json={"found":True,"dossier":{"id":"Beta","person_name":"Beta",
                "company_name":"Empresa de prueba","site_name":"Obra","shared":{"role":"CARPINTERO"}}})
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
        expect(page.locator(".jx-start-card")).to_have_count(2)
        button("Historial de emisiones").click()
        library=page.get_by_role("dialog",name="Biblioteca de documentos emitidos")
        expect(library.get_by_text("Ana Pérez",exact=True)).to_be_visible()
        expect(library.locator("tbody").get_by_text("Entrega de equipos de protección personal (EPP)",exact=True)).to_be_visible()
        library.get_by_label("Buscar documentos").fill("ana perez")
        expect(library.locator("tbody tr")).to_have_count(1)
        library.get_by_role("button",name="Ver PDF").click()
        expect(page.locator(".jx-pdf-dialog[open] .jx-page-host canvas")).to_be_visible(timeout=20000)
        button("Cerrar visor").click()
        expect(library).to_be_visible()
        expect(library.get_by_label("Buscar documentos")).to_have_value("ana perez")
        page.screenshot(path=output / "studio-biblioteca.png", full_page=True)
        library.get_by_role("button",name="Cerrar biblioteca").click()
        expect(library).to_have_count(0)
        page.get_by_role("button", name=re.compile("^Contratista activo")).click()
        page.get_by_placeholder("Buscar razón social o RUT").fill("Empresa de prueba")
        page.locator(".jx-company-row").filter(has_text="Empresa de prueba").click()
        expect(page.locator(".jx-company-context")).to_contain_text("Empresa de prueba")
        page.get_by_role("button", name="Edición individual avanzada (compatibilidad)", exact=True).click()
        expect(page.get_by_role("heading",name="Documentos de empresa")).to_be_visible()
        expect(page.get_by_role("heading",name="Documentos de trabajador")).to_be_visible()
        expect(button("Continuar")).to_be_disabled()
        page.get_by_role("checkbox", name=re.compile("PTS de prueba")).check()
        expect(button("Continuar")).to_be_disabled()
        page.get_by_label("Actividad del PTS").fill("Izaje")
        button("Continuar").click()
        alfa = page.locator(".js-roster-option").filter(has_text="Alfa")
        expect(alfa).to_be_visible()
        page.get_by_placeholder("Buscar nombre o RUT").fill("Beta")
        expect(alfa).to_have_count(0)
        page.locator(".js-roster-option").filter(has_text="Beta").get_by_role("radio").check()
        expect(page.locator(".js-role-grid label").filter(has_text="CARPINTERO").get_by_role("radio")).to_be_checked()
        with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/dossiers/Beta/drafts")) as creation:
            button("Preparar documentos").click()
        payload = creation.value.post_data_json
        assert payload["guided"] and payload["code"] == "pts" and payload["activity"] == "Izaje"
        assert not any("/dossiers/Alfa/" in url for url in calls)
        expect(page.locator(".js-context strong")).to_have_text("Beta")
        expect(page.locator(".js-side-list")).to_contain_text("PTS Izaje")
        button("Vista previa").click()
        viewer=page.locator(".jx-pdf-dialog[open]")
        expect(viewer).to_be_visible()
        expect(viewer.locator(".jx-page-host canvas")).to_be_visible(timeout=20000)
        link=viewer.get_by_role("link",name="Descargar",exact=True)
        encoded = page.evaluate("""async url => {
            const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
            return btoa(String.fromCharCode(...bytes));
        }""", link.get_attribute("href"))
        assert base64.b64decode(encoded) == pdf
        viewer.get_by_role("button",name="Página siguiente",exact=True).click()
        expect(viewer.locator('canvas[aria-label="Página 2 del PDF"]')).to_be_visible()
        viewer.get_by_role("button",name="Acercar",exact=True).click()
        expect(viewer.get_by_text("125%")).to_be_visible()
        page.screenshot(path=output / "studio-visor-pdf.png", full_page=True)
        button("Cerrar visor").click()
        assert not any("original-pdf" in url for url in calls)
        for width in (1366, 390):
            page.set_viewport_size({"width":width,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=output / f"studio-{width}.png", full_page=True)
        assert not errors, errors
        print("PASS Javiera Studio Chromium: dossier selection, PTS, native PDF, desktop/mobile")
    finally:
        page.close()
        path.unlink(missing_ok=True)

