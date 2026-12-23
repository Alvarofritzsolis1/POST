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
        if req.url.endswith("/issued-pts"):
            return route.fulfill(json=[])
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
        page.get_by_role("button", name=re.compile("^No, ya está registrado")).click()
        expect(button("Continuar")).to_be_disabled()
        page.get_by_role("checkbox", name=re.compile("PTS de prueba")).check()
        expect(button("Continuar (1)")).to_be_disabled()
        page.get_by_label("¿Qué actividad cubre el PTS?").fill("Izaje")
        button("Continuar (1)").click()
        alfa = page.get_by_role("button", name=re.compile("^Alfa"))
        expect(alfa).to_be_visible()
        page.get_by_role("searchbox").fill("Beta")
        expect(alfa).to_have_count(0)
        with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/dossiers/Beta/drafts")) as creation:
            page.get_by_role("button", name=re.compile("^Beta")).click()
        payload = creation.value.post_data_json
        assert payload["guided"] and payload["code"] == "pts" and payload["activity"] == "Izaje"
        assert not any("/dossiers/Alfa/" in url for url in calls)
        expect(page.locator(".js-context strong")).to_have_text("Beta")
        expect(page.locator(".js-side-list")).to_contain_text("PTS Izaje")
        with page.expect_popup() as popup:
            button("Vista previa").click()
        expect(popup.value).to_have_url(re.compile("^blob:"))
        encoded = page.evaluate("""async url => {
            const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
            return btoa(String.fromCharCode(...bytes));
        }""", popup.value.url)
        assert base64.b64decode(encoded) == pdf
        popup.value.close()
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
