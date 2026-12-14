"""Prueba de navegación y carga lenta contra una instalación local de QA."""
import os
import shutil
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def run():
    base = os.getenv("GALANT_QA_URL", "http://127.0.0.1:18612").rstrip("/")
    assert urlsplit(base).hostname in {"localhost", "127.0.0.1"}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1366, "height": 850})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda r: errors.append(r.url) if r.status >= 500 else None)

        # Servir el build local bajo ambos nombres, sin consultar producción.
        def local_asset(route):
            path = urlsplit(route.request.url).path
            if path.startswith("/api/"):
                return route.abort()
            route.fulfill(response=page.request.get(base + path))

        page.route("https://www.galant.lat/**", local_asset)
        page.route("https://galant.lat/**", lambda route: route.fulfill(body="QA"))
        path = "/contratistas?obra=qa#seccion"
        page.goto("https://www.galant.lat" + path, wait_until="commit")
        page.wait_for_url("https://galant.lat" + path)
        page.goto(base)
        page.get_by_label("Correo electrónico", exact=True).fill(os.environ["GALANT_QA_EMAIL"])
        page.get_by_label("Contraseña", exact=True).fill(os.environ["GALANT_QA_PASSWORD"])
        page.get_by_role("button", name="Ingresar a GALANT").click()
        expect(page.locator(".galant-metric")).to_have_count(5, timeout=20000)

        icons = page.locator(".sidebar .nav-item svg")
        positions = "els => els.map(e => [e.getBoundingClientRect().x, e.getBoundingClientRect().y])"
        before = icons.evaluate_all(positions)
        page.mouse.move(30, 350)
        page.wait_for_function("document.querySelector('.sidebar').offsetWidth === 250")
        assert icons.evaluate_all(positions) == before, "Los iconos se movieron al abrir el menú"

        # Interceptar cada respuesta hasta inspeccionar la pantalla intermedia.
        cases = [
            ("Trabajadores", "labor/workers?*", "No hay trabajadores", "Consultando trabajadores…"),
            ("Control documental", "ops/document-reviews?*", "Sin requisitos aplicables", None),
            ("Cotizaciones y pagos", "ops/contributions?*", "Sin registros para estos filtros", None),
        ]
        for label, endpoint, empty, loading in cases:
            pending = []
            pattern = "**/api/v1/" + endpoint
            page.route(pattern, lambda route, *, queue=pending: queue.append(route))
            with page.expect_request(pattern):
                page.locator(".nav-item", has_text=label).click()
            expect(page.locator(".nav-item[aria-current=page]")).to_have_text(label)
            expect(page.locator(".galant-page-view")).to_have_css("transform", "none")
            marker = page.get_by_text(loading) if loading else page.locator(".galant-skeleton-page")
            expect(marker).to_be_visible()
            expect(page.get_by_text(empty, exact=False)).to_have_count(0)
            page.unroute(pattern)
            for route in pending:
                route.continue_()
            expect(marker).to_have_count(0)

        pending = []
        page.route("**/api/v1/admin/ai/max-power", lambda route, *, queue=pending: queue.append(route))
        page.goto(base + "/admin/ia/max-power")
        expect(page.get_by_text("Consultando MAX POWER…")).to_be_visible()
        expect(page.locator(".max-power-switch")).to_have_count(0)
        expect(page.get_by_text("MAX POWER apagado")).to_have_count(0)
        page.unroute("**/api/v1/admin/ai/max-power")
        for route in pending:
            route.continue_()
        expect(page.locator(".max-power-switch")).to_be_visible()
        page.locator(".nav-item", has_text="Red de Obras").click()
        channels = [
            ("Facebook", "facebook/center", ".fbc-connection-square"),
            ("BNE", "bne/status", ".bne-connection-indicator"),
        ]
        for label, endpoint, selector in channels:
            pending = []
            pattern = "**/api/v1/network/" + endpoint
            page.route(pattern, lambda route, *, queue=pending: queue.append(route))
            with page.expect_request(pattern):
                page.locator(".nw-tabs").get_by_role("button", name=label, exact=True).click()
            indicator = page.locator(selector)
            expect(indicator).to_contain_text("Comprobando")
            expect(indicator.locator(".lucide-clock3")).to_be_visible()
            page.unroute(pattern)
            for route in pending:
                route.continue_()
            expect(indicator).not_to_contain_text("Comprobando")

        page.locator(".nav-item", has_text="Inicio").click()
        expect(page.locator(".galant-metric")).to_have_count(5)
        for width in [1440, 1280, 1024, 768, 430, 390, 360, 320]:
            page.set_viewport_size({"width": width, "height": 850})
            page.wait_for_function("""() => {
                const bounds = selector => document.querySelector(selector).getBoundingClientRect();
                const menu = bounds('.topbar .menu-toggle');
                const account = bounds('.topbar .nw-profile-trigger');
                return account.top < menu.bottom && account.bottom > menu.top &&
                    document.documentElement.scrollWidth <= innerWidth;
            }""", timeout=3000)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run()
