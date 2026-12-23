"""Run with the guide served on port 8765, Python Playwright and Chromium."""
from playwright.sync_api import sync_playwright
import os

def test():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
        for width, height in [(390,844),(1440,900),(320,700)]:
            page = browser.new_page(viewport={"width":width,"height":height}, locale="es-CL")
            errors=[]
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto("http://127.0.0.1:8765/contratista/")
            page.locator("#start").click()
            page.get_by_role("button",name="Quiero crear una empresa").click()
            page.get_by_role("button",name="Contrataré personas").click()
            page.get_by_role("button",name="Todavía no lo sé").click()
            page.wait_for_url("**/#pasos")
            assert page.locator(".stage-card").count()==3
            page.locator(".stage-card").first.get_by_role("link").click()
            page.get_by_role("link",name="Hacer ahora").click()
            page.get_by_text("Tengo ClaveÚnica activa",exact=True).click()
            page.get_by_text("Puedo entrar al SII",exact=True).click()
            page.get_by_role("link",name="Continuar",exact=True).click()
            page.wait_for_url("**/#negocio")
            assert page.locator(".next-card h2").inner_text()=="Crea tu empresa"
            page.reload()
            assert page.locator(".next-card h2").inner_text()=="Crea tu empresa"
            page.get_by_role("link",name="Costos",exact=True).click()
            page.get_by_role("button",name="Desglosar trabajadores y gastos").click()
            data=["2","500000","100000","2","400000","200000","25","1000000"]
            for i,val in enumerate(data):
                page.locator("#quote-fields input").nth(i).fill(val)
            assert page.locator("#quote-price").inner_text().replace(".","").replace(" ","")=="$4000000"
            assert page.locator("#quote-profit").inner_text().replace(".","").replace(" ","")=="$1000000"
            page.reload()
            assert "4.000.000" in page.locator("#quote-price").inner_text()
            page.get_by_role("link",name="Guías",exact=True).click()
            page.locator("#library button").first.click()
            assert page.locator("#player").is_visible()
            assert page.locator("#transcript").is_visible()
            assert not page.locator("#player video").is_visible()
            page.get_by_role("button",name="Cerrar explicación").click()
            page.get_by_role("link",name="Mi lista",exact=True).click()
            assert page.locator("#lesson details").count()==2
            assert not page.locator("#lesson input").first.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
            page.close()
            print(f"OK: {width}x{height} onboarding, progreso, costos, ayuda, lista, persistencia, sin errores JS")
        browser.close()

if __name__ == "__main__": test()
