"""Run with the guide served on port 8765, Python Playwright and Chromium."""
from playwright.sync_api import sync_playwright, expect
import os
import json
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread

def accessibility(page, label, output):
    axe_path=os.environ.get("GUIA_AXE_PATH")
    if not axe_path: return
    page.add_script_tag(path=axe_path)
    result=page.evaluate("""async () => await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})""")
    (output/f"{label}-axe.json").write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8")
    assert not result["violations"], [(x["id"],[n["target"] for n in x["nodes"]]) for x in result["violations"]]

def test(base, output):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
        for width, height in [(390,844),(1440,900),(320,700)]:
            page = browser.new_page(viewport={"width":width,"height":height}, locale="es-CL", reduced_motion="reduce")
            errors=[]
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base+"/contratista/")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.keyboard.press("Tab")
            expect(page.locator(".skip-link")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("#contenido")).to_be_focused()
            assert page.url.endswith("/contratista/")
            page.screenshot(animations="disabled",path=str(output/f"{width}-inicio.png"),full_page=True)
            if width==390: accessibility(page,"inicio",output)
            page.locator("#start").click()
            page.get_by_role("button",name="Quiero crear una empresa").click()
            page.get_by_role("button",name="Contrataré personas").click()
            page.wait_for_url("**/#pasos")
            expect(page.locator(".stage-card")).to_have_count(3)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(animations="disabled",path=str(output/f"{width}-etapas.png"),full_page=True)
            if width==390: accessibility(page,"etapas",output)
            expect(page.locator(".stage-card")).to_have_count(3)
            page.locator(".stage-card").first.get_by_role("link").click()
            page.wait_for_url("**/#claves")
            page.get_by_text("Tengo ClaveÚnica activa",exact=True).click()
            page.get_by_text("Puedo entrar al SII",exact=True).click()
            page.get_by_role("link",name="Siguiente trámite").click()
            page.wait_for_url("**/#empresa")
            expect(page.locator("#lesson h1")).to_have_text("Crea tu empresa")
            page.reload()
            expect(page.locator("#lesson h1")).to_have_text("Crea tu empresa")
            page.get_by_role("link",name="Costos",exact=True).click()
            expect(page.locator("#costos input")).to_have_count(0)
            expect(page.locator("#quote-worker")).to_contain_text("760.997")
            page.get_by_role("button",name="4",exact=True).click()
            expect(page.locator("#worker-count")).to_have_text("4")
            expect(page.locator("#quote-total")).to_contain_text("3.043.988")
            expect(page.locator("#worker-presets [data-count='4']")).to_have_attribute("aria-pressed","true")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(animations="disabled",path=str(output/f"{width}-costos.png"),full_page=True)
            if width==390: accessibility(page,"costos",output)
            page.reload()
            expect(page.locator("#worker-count")).to_have_text("4")
            page.get_by_role("button",name="Agregar un trabajador").click()
            expect(page.locator("#worker-count")).to_have_text("5")
            page.get_by_role("button",name="1",exact=True).click()
            expect(page.get_by_role("button",name="Quitar un trabajador")).to_be_disabled()
            expect(page.locator("#tools")).to_be_hidden()
            page.get_by_role("link",name="Mi lista",exact=True).click()
            expect(page.locator("#tools")).to_be_visible()
            with page.expect_download() as dl:
                page.get_by_role("button",name="Descargar mi lista").click()
            assert "Referencia laboral diciembre 2026" in Path(dl.value.path()).read_text(encoding="utf-8")
            page.get_by_role("link",name="Guías",exact=True).click()
            page.locator("#library button").first.click()
            expect(page.locator("#player")).to_be_visible()
            expect(page.locator("#transcript")).to_be_visible()
            expect(page.locator("#player video")).to_be_hidden()
            if width==390: accessibility(page,"explicacion",output)
            page.get_by_role("button",name="Cerrar explicación").click()
            page.get_by_role("link",name="Mi lista",exact=True).click()
            expect(page.locator("#lesson details")).to_have_count(2)
            expect(page.locator("#lesson input").first).to_be_hidden()
            page.locator("#lesson summary").first.click()
            expect(page.locator("#lesson input").first).to_be_visible()
            expect(page.locator("#lesson input").first).to_be_checked()
            page.screenshot(animations="disabled",path=str(output/f"{width}-lista.png"),full_page=True)
            if width==390: accessibility(page,"lista",output)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
            page.close()
            print(f"OK: {width}x{height} onboarding, progreso, costos, ayuda, lista, persistencia, sin errores JS")
        # All 30 combinations: actual navigation via the public controls, no document/credential writes.
        for person in ["Con mi propio RUT","Quiero crear una empresa","Ya tengo empresa"]:
            for team in ["Trabajaré por mi cuenta","Contrataré personas"]:
                for address in ["Es mío","Lo arriendo","Me lo prestan","Tengo usufructo","Todavía no lo sé"]:
                    page=browser.new_page(viewport={"width":390,"height":844})
                    errors=[]
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(base+"/contratista/")
                    page.locator("#start").click()
                    page.get_by_role("button",name=person).click()
                    page.get_by_role("button",name=team).click()
                    page.wait_for_url("**/#pasos")
                    page.goto(base+"/contratista/#domicilio")
                    page.get_by_role("link",name="Elegir o cambiar dirección").click()
                    page.get_by_role("button",name=address).click()
                    page.wait_for_url("**/#domicilio")
                    expect(page.locator(".next-card")).to_contain_text(address)
                    page.goto(base+"/contratista/#lista")
                    expect(page.locator("#lesson details")).to_have_count(2)
                    all_links=page.locator("#lesson a").evaluate_all("(links)=>links.map(a=>a.hash)")
                    assert ("#contratos" in all_links)==(team=="Contrataré personas")
                    assert ("#empresa" in all_links)==(person!="Con mi propio RUT")
                    assert not errors,errors
                    page.close()
        print("OK: 30 combinaciones reales de interfaz y rutas")
        page=browser.new_page(viewport={"width":390,"height":844})
        page.add_init_script("Object.defineProperty(window.Storage.prototype, 'setItem', {value:()=>{throw new Error('blocked storage')}})")
        page.goto(base+"/contratista/#pregunta-3")
        page.wait_for_url("**/#pregunta-1")
        page.get_by_role("button",name="Con mi propio RUT").click()
        page.get_by_role("button",name="Trabajaré por mi cuenta").click()
        page.wait_for_url("**/#pasos")
        expect(page.locator("#storage-note")).to_contain_text("no permite guardar")
        page.get_by_role("link",name="Costos",exact=True).click()
        page.get_by_role("button",name="4",exact=True).click()
        expect(page.locator("#quote-total")).to_contain_text("3.043.988")
        page.close()
        print("OK: funcionamiento sin almacenamiento y redirección segura")
        browser.close()

if __name__ == "__main__":
    root=Path(__file__).resolve().parents[1]/"apps/frontend/public"
    output=Path(os.environ.get("GUIA_QA_OUTPUT","qa-guia-evidence")).resolve()
    output.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(root)))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        test(f"http://127.0.0.1:{server.server_port}",output)
    finally:
        server.shutdown()
        server.server_close()

