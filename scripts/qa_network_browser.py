"""Browser → API → PostgreSQL acceptance. Use only a disposable local QA stack.

GALANT_NETWORK_QA_EMAIL / GALANT_NETWORK_QA_PASSWORD identify its seeded admin.
No production hosts, credentials or documents are included in this test.
"""

import argparse
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from zoneinfo import ZoneInfo

from playwright.sync_api import expect, sync_playwright


def reveal_requirement_details(drawer):
    toggle = drawer.locator(".nwc-header-actions button[aria-controls=nwc-requirement-details]")
    if toggle.count() and toggle.get_attribute("aria-expanded") == "false":
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18745")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if urlparse(args.url).hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Ejecutar únicamente contra QA local descartable")
    email = os.environ["GALANT_NETWORK_QA_EMAIL"]
    password = os.environ["GALANT_NETWORK_QA_PASSWORD"]
    args.output.mkdir(parents=True, exist_ok=True)
    errors, failures = [], []
    root = "/api/v1/network"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        expect.set_options(timeout=20000)

        def context():
            ctx = browser.new_context(
                viewport={"width": 1440, "height": 1000}, reduced_motion="reduce"
            )
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on(
                "console",
                lambda message: (
                    errors.append(message.text)
                    if message.type == "error"
                    and "Failed to load resource" not in message.text
                    else None
                ),
            )
            page.on(
                "response",
                lambda r: (
                    failures.append({"url": r.url, "status": r.status})
                    if r.status >= 500
                    else None
                ),
            )
            return ctx, page

        def login(page, account_email):
            page.goto(args.url)
            page.get_by_label("Correo electrónico", exact=True).fill(account_email)
            page.get_by_label("Contraseña", exact=True).fill(password)
            page.get_by_role("button", name="Ingresar a GALANT").click()
            expect(page.get_by_role("button", name="Menú de usuario")).to_be_visible()

        admin_ctx, admin = context()
        login(admin, email)

        def api(ctx, path):
            result = ctx.request.get(args.url + root + path)
            assert result.ok, (path, result.status, result.text())
            return result.json()

        def mutation(ctx, path, body):
            csrf = next(
                c["value"] for c in ctx.cookies() if c["name"] == "galant_post_csrf"
            )
            result = ctx.request.post(
                args.url + path, data=body, headers={"X-CSRF-Token": csrf}
            )
            assert result.ok, (path, result.status, result.text())
            return result.json()

        def update_requirement(ctx, record_id, body):
            csrf = next(c["value"] for c in ctx.cookies() if c["name"] == "galant_post_csrf")
            response = ctx.request.put(
                args.url + root + "/requirements/" + record_id,
                data=body,
                headers={"X-CSRF-Token": csrf},
            )
            assert response.ok, (response.status, response.text())
            return response.json()

        if args.verify_only:
            report = json.loads((args.output / "browser-report.json").read_text())
            req = api(admin_ctx, "/requirements/" + report["requirement_id"])
            assert req["items"][0]["awarded"] == 100 and req["items"][0]["pending"] == 0
            assert len(req["items"][0]["awards"]) == 2
            workflow = api(admin_ctx, "/requirements/" + report["workflow_id"])
            assert workflow["search_outcome"]["outcome"] == "agreement"
            assert workflow["search_outcome"]["confirmed"][0]["name"] == "Prospecto sintético de Red de Obras"
            site = next(work for work in api(admin_ctx, "/catalog")["sites"] if work["editable"])
            favorites = api(admin_ctx, "/contractors-directory?smart=true&interested=true&site_id=" + site["id"])
            assert [row["name"] for row in favorites["rows"]] == ["Prospecto sintético de Red de Obras"]
            conversation = report["conversation_id"]
            # Admins join explicitly; possession of an ID never grants message access.
            mutation(
                admin_ctx,
                root + "/conversations/" + conversation + "/participants",
                {"user_id": api(admin_ctx, "/profile")["id"]},
            )
            assert (
                len(
                    api(admin_ctx, "/conversations/" + conversation + "/messages")[
                        "rows"
                    ]
                )
                >= 2
            )
            assert api(admin_ctx, "/capacities/" + report["capacity_id"])[
                "contractor_id"
            ]
            admin.get_by_role("button", name="Red de Obras", exact=True).click()
            expect(admin.locator(".nw-home-summary")).to_be_visible()
            expect(admin.get_by_text("Actualizando información compartida…", exact=True)).not_to_be_visible()
            admin.screenshot(path=str(args.output / "administrador.png"), full_page=True)
            admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role("button", name="Requerimientos", exact=True).click()
            admin.get_by_role("button", name="Gestionar " + req["title"], exact=True).click()
            expect(admin.get_by_role("dialog").get_by_role("heading", name="Prospectos del requerimiento")).to_be_visible()
            drawer = admin.get_by_role("dialog")
            assert drawer.locator(".nwc-header-actions .nw-request-delete").count() == 0
            reveal_requirement_details(drawer)
            expect(drawer.locator(".nw-delete-section").get_by_role("button", name="Eliminar solicitud", exact=True)).to_be_visible()
            admin.get_by_role("dialog").get_by_role("button", name="Partidas y documentos", exact=True).click()
            expect(admin.get_by_role("dialog").get_by_text("ADJUDICADO A: " + req["items"][0]["awards"][0]["contractor"], exact=True)).to_be_visible()
            admin.screenshot(path=str(args.output / "adjudicacion.png"), full_page=True)
            resident_email = next(u["email"] for u in api(admin_ctx, "/users") if u["id"] == req["created_by"])
            _, resident = context()
            login(resident, resident_email)
            expect(resident.locator(".nw-home-summary")).to_be_visible()
            expect(resident.get_by_text("Actualizando información compartida…", exact=True)).not_to_be_visible()
            resident.screenshot(path=str(args.output / "residente.png"), full_page=True)
            resident.set_viewport_size({"width": 390, "height": 844})
            assert resident.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            resident.screenshot(path=str(args.output / "movil.png"), full_page=True)
            assert not errors, errors
            assert not failures, failures
            report["restart_persistence"] = "PASS"
            (args.output / "browser-report.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False)
            )
            print(
                "PASS: usuarios, cierre de búsqueda, capacidad, conversación y adjudicaciones persisten después del reinicio"
            )
            browser.close()
            return
        admin.get_by_role("button", name="Red de Obras", exact=True).click()
        expect(
            admin.get_by_role("heading", name="Red de Obras.", exact=True)
        ).to_be_visible()
        expect(admin.get_by_role("heading", name="¿Qué necesitas hoy?")).to_be_visible()
        expect(admin.get_by_role("heading", name="Mis gestiones")).to_be_visible()
        expect(admin.get_by_role("heading", name="Mi red")).to_be_visible()
        home_map = admin.locator(".nw-home-map").get_by_role("region", name="Mapa por comuna")
        expect(home_map).to_be_visible()
        expect(home_map.locator(".nw-map-terrain")).to_be_visible()
        home_map.get_by_role("button", name="Concepción, 1 ficha", exact=True).click()
        expect(admin.get_by_role("combobox", name="Comuna de contratistas")).to_have_value("Concepción")
        expect(admin.locator(".nw-contractor-map-result").filter(has_text="Prospecto sintético de Red de Obras")).to_be_visible()
        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role("button", name="Inicio", exact=True).click()
        expect(admin.get_by_role("heading", name="Mi red")).to_be_visible()
        admin.get_by_role("textbox", name="Buscar contratistas", exact=True).fill("Carpintería")
        admin.get_by_role("button", name="Buscar", exact=True).click()
        expect(admin.get_by_role("textbox", name="Buscar contratistas", exact=True)).to_have_value("Carpintería")
        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Fichas", exact=True).click()
        expect(admin.get_by_role("heading", name="Encuentra contratistas")).to_be_visible()
        expect(admin.get_by_role("combobox", name="Ordenar contratistas")).to_have_value("affinity")
        smart_card = admin.locator(".nw-smart-card").filter(has_text="Prospecto sintético de Red de Obras")
        smart_card.get_by_role("button", name="Me interesa", exact=True).click()
        expect(smart_card.get_by_role("button", name="Me interesa", exact=True)).to_have_attribute("aria-pressed", "true")
        admin.get_by_role("button", name="Me interesan (1)", exact=True).click()
        expect(smart_card).to_be_visible()
        admin.get_by_role("button", name="Ver mapa", exact=True).click()
        contractor_map = admin.get_by_role("region", name="Mapa por comuna")
        expect(contractor_map).to_be_visible()
        expect(admin.get_by_role("heading", name="Contratistas", exact=True)).to_be_visible()
        expect(admin.locator(".nw-smart-card")).to_have_count(0)
        contractor_map.get_by_role("button", name="Concepción, 1 ficha", exact=True).click()
        expect(admin.get_by_role("combobox", name="Comuna de contratistas")).to_have_value("Concepción")
        expect(admin.locator(".nw-contractor-map-result").filter(has_text="Prospecto sintético de Red de Obras")).to_be_visible()
        admin.locator(".nw-directory-heading").get_by_role("button", name="Fichas", exact=True).click()
        expect(admin.get_by_role("heading", name="Encuentra contratistas")).to_be_visible()
        expect(admin.get_by_role("region", name="Mapa por comuna")).to_have_count(0)
        admin.locator(".nw-smart-filters details summary").click()
        expect(admin.get_by_role("combobox", name="Comuna de contratistas")).to_have_value("Concepción")
        admin.get_by_role("button", name="Ver mapa", exact=True).click()
        expect(admin.get_by_role("combobox", name="Comuna de contratistas")).to_have_value("Concepción")
        admin.locator(".nw-directory-heading").get_by_role("button", name="Fichas", exact=True).click()
        admin.locator(".nw-smart-filters details summary").click()
        expect(admin.get_by_role("combobox", name="Comuna de contratistas")).to_have_value("Concepción")
        directory_card = admin.locator(".nw-directory-grid article").filter(has_text="Prospecto sintético de Red de Obras")
        directory_card.get_by_role("button", name="Ver ficha", exact=True).click()
        directory_profile = admin.get_by_role("dialog", name="Prospecto sintético de Red de Obras")
        directory_profile.get_by_role("button", name="Editar ficha", exact=True).click()
        directory_profile.get_by_label("Herramientas", exact=True).fill("Herramientas de instalación")
        directory_profile.get_by_label("Fuente de los cambios", exact=True).fill("Confirmado en entrevista sintética")
        directory_profile.get_by_role("button", name="Guardar ficha", exact=True).click()
        expect(directory_profile.get_by_text("Herramientas de instalación", exact=True)).to_be_visible()
        directory_profile.get_by_role("button", name="Actividad", exact=True).click()
        expect(directory_profile.get_by_text("Ficha actualizada", exact=True)).to_be_visible()
        directory_profile.get_by_role("button", name="Cerrar panel").click()
        navigation = admin.get_by_role("navigation", name="Red de Obras", exact=True)
        navigation.get_by_role("button", name="Requerimientos", exact=True).click()
        expect(admin.get_by_role("heading", name="Gestión de requerimientos")).to_be_visible()
        expect(admin.get_by_role("table", name="Requerimientos por gestionar")).to_be_visible()
        expect(admin.get_by_role("button", name="Fichas por aprobar")).to_contain_text("0")
        expect(admin.get_by_role("navigation", name="Seguimiento de las necesidades")).to_have_count(0)
        central_button = navigation.get_by_role("button", name="Central de publicaciones", exact=False)
        expect(central_button).to_be_visible()
        publication_counts = api(admin_ctx, "/publication-queue?limit=1")["counts"]
        pending = publication_counts.get("review", 0) + publication_counts.get("preparing", 0)
        expect(central_button.locator(".nw-tab-count")).to_have_text(str(pending))
        central_button.click()
        expect(admin.get_by_role("heading", name="Central de publicaciones", exact=True)).to_be_visible()
        expect(admin.get_by_role("table", name="Avisos de las obras")).to_be_visible()
        navigation.get_by_role("button", name="Inicio", exact=True).click()
        for route in ("Coincidencias", "Adjudicaciones", "Mensajes", "Calendario"):
            expect(admin.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role("button", name=route, exact=True)).to_be_visible()
        navigation.get_by_role("button", name="Requerimientos", exact=True).click()
        expect(admin.get_by_role("table", name="Requerimientos por gestionar")).to_be_visible()
        expect(admin.get_by_text("Medición voluntaria de uso", exact=True)).to_have_count(0)
        navigation.get_by_role("button", name="Facebook", exact=True).click()
        admin.get_by_role("navigation", name="Centro Facebook").get_by_role("button", name="Central de publicaciones").click()
        expect(admin.get_by_role("heading", name="Publicaciones que necesitan atención")).to_be_visible()
        navigation.get_by_role("button", name="Configuración", exact=True).click()
        expect(admin.get_by_role("heading", name="Configuración Red de Obras")).to_be_visible()
        settings_nav = admin.get_by_role("navigation", name="Secciones de configuración")
        settings_nav.get_by_role("button", name="Zonas", exact=True).click()
        admin.get_by_role("button", name="Nueva zona", exact=True).click()
        admin.get_by_label("Nombre de la zona", exact=True).fill("Biobío QA")
        admin.get_by_role("button", name="Guardar zona", exact=True).click()
        expect(admin.get_by_role("heading", name="Biobío QA", exact=True)).to_be_visible()
        settings_nav.get_by_role("button", name="Obras", exact=True).click()
        admin.get_by_role("button", name="Nueva obra", exact=True).click()
        admin.get_by_label("Nombre de la obra", exact=True).fill("ZZ Obra QA")
        admin.get_by_role("button", name="Crear obra", exact=True).click()
        expect(admin.get_by_role("heading", name="ZZ Obra QA", exact=True)).to_be_visible()
        admin.get_by_role("combobox", name="Zona de ZZ Obra QA", exact=True).select_option(label="Biobío QA")
        expect(admin.get_by_role("heading", name="Biobío QA", exact=True)).to_be_visible()
        new_work = admin.get_by_role("article").filter(has=admin.get_by_role("heading", name="ZZ Obra QA", exact=True))
        new_work.get_by_role("button", name="Desactivar obra", exact=True).click()
        expect(new_work.get_by_text("Inactiva para nuevas publicaciones", exact=True)).to_be_visible()
        new_work.get_by_role("button", name="Activar obra", exact=True).click()
        expect(new_work.get_by_text("Activa", exact=True)).to_be_visible()
        settings_nav.get_by_role("button", name="Historial", exact=True).click()
        expect(admin.get_by_role("heading", name="Historial de configuración")).to_be_visible()
        settings_nav.get_by_role("button", name="Análisis de proyecto", exact=True).click()
        expect(admin.get_by_role("heading", name="Análisis de proyecto")).to_be_visible()
        expect(admin.get_by_role("heading", name="Qué requiere atención", exact=True)).to_be_visible()
        expect(admin.get_by_role("combobox", name="Periodo del análisis")).to_have_value("30")
        admin.get_by_role("group", name="Estado de las etapas").get_by_role("button", name="Realizadas").click()
        expect(admin.get_by_role("button", name="Realizadas", exact=True)).to_have_attribute("aria-pressed", "true")
        settings_nav.get_by_role("button", name="Usuarios y permisos", exact=True).click()
        admin.get_by_role("button", name="Administrar usuarios y permisos", exact=True).click()
        accounts = admin.get_by_role("dialog", name="Administrar usuarios")
        expect(accounts).to_be_visible()
        accounts.get_by_role("button", name="Cerrar panel").click()
        navigation.get_by_role("button", name="Inicio", exact=True).click()
        expect(admin.locator(".nw-publish-need")).to_be_visible()
        expect(admin.locator(".nw-publish-available")).to_be_visible()
        expect(admin.locator(".nw-publish-need")).to_have_css("background-color", "rgb(25, 89, 165)")
        assert admin.locator(".nw-feed-card .nw-request-delete").count() == 0
        catalog = api(admin_ctx, "/catalog")
        assert len(catalog["sites"]) >= 2
        destination = next(
            (s for s in catalog["sites"] if s["name"] == "Brisas de Junquillar"),
            catalog["sites"][0],
        )
        origin = next(
            (s for s in catalog["sites"] if s["name"] == "Lomas Verdes"),
            catalog["sites"][1],
        )
        run = uuid4().hex[:7]
        for company in [
            "Carpintería Robles QA " + run,
            "Terminaciones del Sur QA " + run,
        ]:
            mutation(
                admin_ctx,
                "/api/v1/ops/contractors",
                {
                    "site_id": origin["id"],
                    "name": company,
                    "nature": "with_workers",
                    "frequency": "fixed",
                },
            )
        catalog = api(admin_ctx, "/catalog")
        companies = [c for c in catalog["contractors"] if run in c["name"]]
        assert len(companies) == 2
        residents = []
        for i, site in enumerate([destination, origin]):
            account_email = f"residente-{run}-{i}@network.example.cl"
            admin.get_by_role("button", name="Menú de usuario").click()
            admin.get_by_role("button", name="Crear cuenta", exact=True).click()
            drawer = admin.get_by_role("dialog")
            drawer.get_by_label("Nombre completo", exact=True).fill(
                "Residente " + ("Destino" if i == 0 else "Origen")
            )
            drawer.get_by_label("Correo electrónico", exact=True).fill(account_email)
            drawer.get_by_label(site["name"], exact=True).check()
            drawer.get_by_role("button", name="Crear cuenta e invitación").click()
            link = drawer.get_by_label("Enlace de acceso")
            expect(link).to_be_visible()
            activation_url = link.input_value()
            drawer.get_by_role("button", name="Cerrar panel").click()
            ctx, page = context()
            page.goto(activation_url)
            page.get_by_label(
                "Nueva contraseña (mínimo 12 caracteres)", exact=True
            ).fill(password)
            page.get_by_label("Confirma la contraseña", exact=True).fill(password)
            page.get_by_role("button", name="Establecer contraseña", exact=True).click()
            expect(
                page.get_by_text("Contraseña establecida. Ya puedes iniciar sesión.")
            ).to_be_visible()
            page.get_by_role("button", name="Volver a GALANT").click()
            login(page, account_email)
            expect(
                page.get_by_role("heading", name="Red de Obras.", exact=True)
            ).to_be_visible()
            assert (
                page.get_by_role(
                    "button", name="Importación masiva", exact=True
                ).count()
                == 0
            )
            assert ctx.request.get(args.url + "/api/v1/documents").status == 403
            residents.append((ctx, page))
        a_ctx, a = residents[0]
        b_ctx, b = residents[1]
        supervisor_email = f"supervisor-{run}@network.example.cl"
        invitation = mutation(admin_ctx, root + "/users", {
            "name": "Supervisor QA", "email": supervisor_email, "role": "resident",
            "site_ids": [destination["id"]], "can_review_network": True,
        })
        supervisor_ctx, supervisor = context()
        token = invitation["activation_path"].split("=", 1)[1]
        activation = supervisor_ctx.request.post(args.url + "/api/v1/auth/network-password",
                                                 data={"token": token, "password": password})
        assert activation.ok, activation.text()
        login(supervisor, supervisor_email)
        supervisor.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True).click()
        expect(supervisor.get_by_role("heading", name="Gestión de requerimientos")).to_be_visible()
        expect(supervisor.get_by_role("combobox", name="Filtrar por obra", exact=True).locator("option")).to_have_count(2)
        supervisor_navigation = supervisor.get_by_role("navigation", name="Red de Obras", exact=True)
        expect(supervisor_navigation.get_by_role("button", name="Facebook", exact=True)).to_have_count(0)
        expect(supervisor.get_by_role("navigation", name="Seguimiento de las necesidades")).to_have_count(0)
        supervisor_navigation.get_by_role("button", name="Central de publicaciones", exact=False).click()
        expect(supervisor.get_by_role("heading", name="Central de publicaciones")).to_be_visible()
        expect(supervisor.get_by_role("table", name="Avisos de las obras")).to_be_visible()
        expect(supervisor.get_by_role("combobox", name="Obra del aviso").locator("option")).to_have_count(2)
        expect(supervisor.get_by_role("navigation", name="Centro Facebook", exact=True)).to_have_count(0)
        supervisor_ctx.close()
        start = (
            datetime.now(ZoneInfo("America/Santiago")).date() + timedelta(days=12)
        ).isoformat()
        end = (datetime.fromisoformat(start).date() + timedelta(days=10)).isoformat()
        title = "Contratistas de Carpintería"
        expect(a.locator(".nw-resident-header")).to_have_count(0)
        expect(a.locator(".nw-master-brand")).to_have_count(1)
        a.locator(".nw-publish-need").click()
        drawer = a.get_by_role("dialog")
        expect(drawer.get_by_role("heading", name="Nuevo requerimiento")).to_be_visible()
        # La ventana amplia debe ocupar gran parte de la pantalla.
        assert drawer.evaluate("(el) => el.getBoundingClientRect().width") >= 1000
        # Una sola obra asignada: se muestra la obra sin permitir cambiar el origen.
        expect(drawer.get_by_text(destination["name"], exact=True)).to_be_visible()
        assert drawer.get_by_role("combobox", name="Obra", exact=True).count() == 0
        specialty_input = drawer.get_by_label("Oficio o especialidad", exact=True)
        specialty_input.click()
        expect(drawer.get_by_role("option", name="Albañilería Obra gruesa")).to_be_visible()
        assert drawer.locator(".nq-visual-option").count() >= 26
        specialty_input.fill("gasfiter")
        expect(drawer.locator(".nq-visual-option").filter(has_text="Gasfitería")).to_be_visible()
        specialty_input.fill("Carpintería")
        expect(drawer.get_by_label("Resumen para Facebook", exact=False)).to_have_count(0)
        expect(drawer.get_by_role("button", name="Editar fotografía")).to_have_count(0)
        expect(drawer.get_by_label("Personas aprox.", exact=True)).to_have_count(0)
        drawer.get_by_label("Inicio estimado", exact=True).fill(start)
        drawer.get_by_label("Comentarios del trabajo", exact=True).fill(
            "Instalación de puertas, guardapolvos y terminaciones interiores."
        )
        expect(drawer.get_by_role("checkbox", name="Publicar también en Facebook")).to_have_count(0)
        # Un clic fuera del panel no debe cerrar ni perder el formulario.
        a.mouse.click(3, 3)
        expect(drawer.get_by_label("Oficio o especialidad", exact=True)).to_have_value("Carpintería")
        # Cerrar con cambios requiere confirmación; rechazarla mantiene lo escrito.
        a.once("dialog", lambda prompt: prompt.dismiss())
        drawer.get_by_role("button", name="Cerrar panel").click()
        expect(drawer).to_be_visible()
        expect(drawer.get_by_label("Oficio o especialidad", exact=True)).to_have_value("Carpintería")
        a.screenshot(path=str(args.output / "resident-request-maestro.png"), full_page=True)
        drawer.get_by_role("button", name="Enviar a gestión", exact=True).click()
        receipt = a.get_by_role("dialog", name="Solicitud enviada")
        expect(receipt.get_by_role("status")).to_contain_text("¡Requerimiento recibido!")
        expect(receipt.get_by_text("Folio", exact=False)).to_be_visible()
        a.screenshot(path=str(args.output / "resident-request-receipt.png"), full_page=True)
        receipt.get_by_role("button", name="Ir a seguimiento").click()
        expect(drawer).to_have_count(0)
        expect(a.locator(".nw-success")).to_contain_text("Necesidad enviada a gestión.")
        card = a.locator(".nw-feed-card").filter(has_text=title)
        expect(card).to_be_visible()
        expect(a.get_by_role("heading", name="Mis requerimientos", exact=True)).to_be_visible()
        expect(a.get_by_role("status").filter(has_text="Requerimiento recibido. Sigue su avance aquí.")).to_be_visible()
        expect(card.locator(".nwh-track li")).to_have_count(6)
        expect(card.locator(".nwh-track li[aria-current=step]")).to_contain_text("Gestión")
        card.get_by_role("button", name="Ver avance", exact=True).click()
        drawer = a.get_by_role("dialog")
        expect(drawer.get_by_role("heading", name=title, exact=True)).to_be_visible()
        assert drawer.locator(".nw-history pre").count() == 0
        drawer.get_by_role("button", name="Cerrar panel").click()
        req = next(r for r in api(a_ctx, "/requirements")["rows"] if r["title"] == title)
        assert req["publish_to_facebook"] is False
        ads = api(admin_ctx, "/facebook/center")["pending_ads"]
        assert any(ad["requirement_id"] == req["id"] and ad["state"] == "review" for ad in ads)
        # El alta es deliberadamente rápida: confirmar fechas y cantidades
        # mediante la API antes de una adjudicación real, sin falsos datos.
        item = api(a_ctx, "/requirements/" + req["id"])["items"][0]
        items = [
            {"id": item["id"], "name": "Instalación de puertas", "quantity": 100, "unit": "un",
             "start_date": start, "end_date": end, "notes": ""},
            {"name": "Guardapolvos", "quantity": 300, "unit": "m",
             "start_date": start, "end_date": end},
            {"name": "Terminaciones interiores", "quantity": 1, "unit": "gl",
             "start_date": start, "end_date": end},
        ]
        req = update_requirement(a_ctx, req["id"], {
            "site_id": destination["id"], "specialty": "Carpintería", "title": title,
            "description": "Instalación de puertas, guardapolvos y terminaciones interiores.",
            "workers": 3, "priority": "normal",
            "start_date": start, "end_date": end, "deadline": start,
            "items": items, "state": "published", "publish_to_facebook": False,
            "version": req["version"], "reason": "Detalles técnicos confirmados antes de adjudicar",
        })
        assert len(req["items"]) == 3
        # Otro residente ve el requerimiento de Junquillar con su origen intacto.
        external = api(b_ctx, "/requirements/" + req["id"])
        assert external["site_id"] == destination["id"]
        assert external["site"] == destination["name"]
        assert api(b_ctx, "/overview")["requirements"] >= 1
        b.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        b.get_by_label("Alcance de requerimientos", exact=True).select_option("all")
        foreign_card = b.locator(".nwh-row").filter(has_text=title)
        expect(foreign_card).to_be_visible()
        expect(foreign_card).to_contain_text(destination["name"])
        b.locator(".nw-heading").get_by_role(
            "button", name="Tengo contratista disponible", exact=True
        ).click()
        drawer = b.get_by_role("dialog")
        drawer.get_by_role(
            "combobox", name="Contratista registrado", exact=True
        ).select_option(companies[0]["id"])
        drawer.get_by_label("Especialidad", exact=True).fill("Carpintería")
        drawer.get_by_label("Fecha prevista", exact=True).fill(start)
        drawer.get_by_label("Trabajadores estimados", exact=True).fill("3")
        drawer.get_by_role("button", name="Guardar capacidad", exact=True).click()
        expect(drawer).not_to_be_visible()
        cap = next(
            c
            for c in api(a_ctx, "/capacities")["rows"]
            if c["contractor_id"] == companies[0]["id"]
        )
        a.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        a.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Coincidencias", exact=True
        ).click()
        expect(a.get_by_role("navigation", name="Seguimiento de las necesidades")).to_be_visible()
        match = (
            a.locator(".nw-match-card")
            .filter(has_text=title)
            .filter(has_text=companies[0]["name"])
        )
        expect(match).to_be_visible()
        expect(match.get_by_text("Disponibilidad estimada", exact=True)).to_be_visible()
        match.get_by_role("button", name="Contactar residente", exact=True).click()
        a.get_by_label("Escribir mensaje", exact=True).fill(
            "Hola, coordinemos las fechas para instalar las puertas."
        )
        a.get_by_role("button", name="Enviar mensaje", exact=True).click()
        expect(
            a.get_by_text(
                "Hola, coordinemos las fechas para instalar las puertas.", exact=True
            )
        ).to_be_visible()
        conversation = api(a_ctx, "/conversations")["rows"][0]
        b.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        b.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Coincidencias", exact=True
        ).click()
        b.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Mensajes", exact=True
        ).click()
        b.locator(".nw-messaging aside").get_by_role("button").filter(
            has_text=title
        ).click()
        expect(
            b.get_by_text(
                "Hola, coordinemos las fechas para instalar las puertas.", exact=True
            )
        ).to_be_visible()
        b.get_by_label("Escribir mensaje", exact=True).fill(
            "Revisaremos la capacidad con el contratista y confirmaremos."
        )
        b.get_by_role("button", name="Enviar mensaje", exact=True).click()
        expect(
            a.get_by_text(
                "Revisaremos la capacidad con el contratista y confirmaremos.",
                exact=True,
            )
        ).to_be_visible()
        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        admin.get_by_role("button", name="Gestionar " + title, exact=True).click()
        for qty, company in [("60", companies[0]), ("40", companies[1])]:
            drawer = admin.get_by_role("dialog")
            reveal_requirement_details(drawer)
            drawer.get_by_role("button", name="Partidas y documentos", exact=True).click()
            drawer.locator(".nw-detail-item").first.get_by_role(
                "button", name="Adjudicar partida", exact=True
            ).click()
            drawer.get_by_role(
                "combobox", name="Contratista", exact=True
            ).select_option(company["id"])
            drawer.get_by_label("Cantidad adjudicada (un)", exact=True).fill(qty)
            drawer.get_by_label(
                "Confirmo la adjudicación oficial de esta cantidad y contratista.",
                exact=True,
            ).check()
            drawer.get_by_role(
                "button", name="Confirmar adjudicación", exact=True
            ).click()
            expect(
                drawer.get_by_role("heading", name=title, exact=True)
            ).to_be_visible()
            reveal_requirement_details(drawer)
            drawer.get_by_role("button", name="Partidas y documentos", exact=True).click()
            expect(
                drawer.get_by_text("ADJUDICADO A: " + company["name"], exact=True)
            ).to_be_visible()
        final = api(a_ctx, "/requirements/" + req["id"])
        assert final["items"][0]["awarded"] == 100 and final["items"][0]["pending"] == 0
        assert final["items"][0]["executed"] == 0
        assert len(final["items"][0]["awards"]) == 2
        assert all(
            award["clearance"]["state"] == "pending"
            for award in final["items"][0]["awards"]
        )
        admin.screenshot(path=str(args.output / "adjudicacion.png"), full_page=True)
        admin.get_by_role("dialog").get_by_role("button", name="Cerrar panel").click()
        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Inicio", exact=True
        ).click()
        expect(admin.locator(".nw-home-summary")).to_be_visible()
        admin.screenshot(path=str(args.output / "administrador.png"), full_page=True)
        a.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Inicio", exact=True
        ).click()
        a.screenshot(path=str(args.output / "residente.png"), full_page=True)
        a.set_viewport_size({"width": 390, "height": 844})
        expect(a.locator(".nw-home-summary")).to_be_visible()
        assert a.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        ), "Desbordamiento horizontal en móvil"
        a.screenshot(path=str(args.output / "movil.png"), full_page=True)
        a.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        a.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Coincidencias", exact=True
        ).click()
        a.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Calendario", exact=True
        ).click()
        expect(a.locator(".nw-calendar-grid")).to_be_visible()
        a.get_by_label("Vista de calendario", exact=True).select_option("week")
        assert a.locator(".nw-calendar-day").count() == 7
        assert not errors, errors
        assert not failures, failures
        # GALANT 20.9.4: synthetic visual/interaction test only, no Meta tokens.
        fb_ctx, fb_page = context()
        login(fb_page, email)
        fake_id = "qa-facebook-contact-visual"
        fake_lead = {
            "id": fake_id, "name": "Contacto QA", "company": "",
            "specialty": "Carpintería", "trades": ["Carpintería", "Pintura"],
            "workers": 2, "availability": "Próxima semana", "experience": "3 años",
            "documents_state": "unverified", "status": "contacting",
            "requirement_id": None, "linked_needs": [],
            "entity_type": "individual", "interest_type": "service_offer",
            "team_available": True, "has_employees": False,
            "work_area": "Coronel", "work_communes": ["Coronel"],
            "follow_up_on": None, "follow_up_note": "", "last_inbound_at": None,
            "contact_phone": "", "phone_source": "", "phone_requested_at": None,
            "ai_consent": False, "ai_consent_state": "not_requested",
            "ai_paused": False, "support_reason": "", "last_message": None,
            "analysis": {"label":"Sin necesidad","state":"unlinked",
                "requirement": None,"checks":[],"missing":[],"human_review_required":True},
            "phone_opt_out": False, "can_reply": False, "unread": True,
            "profile": {
                "summary": "Ofrece carpintería, declara experiencia y trabaja con equipo.",
                "percent": 75, "completed": 6, "total": 8, "missing": ["Disponibilidad exacta"],
                "evidence": "Datos sintéticos de QA; requieren confirmación humana."
            },
        }
        fake_tracking = {
            "total": 1, "urgent": 1, "needs_human": 0, "unlinked": 1,
            "overdue": 0, "by_category": {"Carpintería": 1},
            "by_stage": {"Responder": 1}, "by_requirement": {}, "limited": False,
            "disclaimer": "Datos de prueba", "rows": [{
                "id": fake_id, "name": "Contacto QA", "company": "",
                "category": "Carpintería", "stage": "Responder",
                "urgency": "high", "next_action": "Confirmar disponibilidad",
                "trades": ["Carpintería", "Pintura"], "links": [], "matches": [],
                "needs_support": False, "unread": True, "requirement_id": None,
                "follow_up_on": None, "profile_state": "Ficha parcial"
            }]
        }
        fake_center = {
            "automatic_enabled": False, "manual_enabled": False,
            "messaging_enabled": True, "ai_enabled": False,
            "auto_reply_enabled": False, "page_id": "qa-only",
            "pending_ads": [], "publications": [], "leads": [fake_lead],
            "guides_approved": 0,
            "counts": {"pending_ads": 0, "published_ads": 0,
                "failed_ads": 0, "total_ads": 0, "contacts": 1,
                "unread": 1, "review": 0, "support": 0}
        }
        def mock_json(payload):
            def respond(route):
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps(payload, ensure_ascii=False))
            return respond
        fb_root = "**/api/v1/network/facebook/"
        fb_ctx.route(fb_root + "center", mock_json(fake_center))
        fb_ctx.route(fb_root + "galancito/seguimiento", mock_json(fake_tracking))
        fb_ctx.route(fb_root + "leads/" + fake_id, mock_json({"lead":fake_lead,"messages":[]}))
        fb_ctx.route(fb_root + "leads/" + fake_id + "?include_messages=false",
                     mock_json({"lead":fake_lead,"messages":[]}))
        fb_ctx.route(fb_root + "leads/" + fake_id + "/insights", mock_json({
            "contact_id":fake_id, "next_action":"Confirmar disponibilidad","matches":[],
            "suggestions": [], "missing": [], "source": "reglas_locales",
            "review_required": True, "changes_applied": False,
            "summary": {"name":"Contacto QA","specialty":"Carpintería","workers":2,
                        "availability":"Próxima semana","stage":"Responder"}}))
        fb_ctx.route(fb_root + "leads/" + fake_id + "/trace", mock_json([]))
        fb_ctx.route(fb_root + "leads/" + fake_id + "/conversation-brief", mock_json({
            "summary": "Ofrece servicios en carpintería. Trabaja con equipo. Experiencia: 3 años.",
            "facts": [
                {"key":"specialty", "label":"Oficio principal", "value":"Carpintería",
                 "source":"chat", "at":None, "source_message_id":"qa-inbound"},
                {"key":"experience", "label":"Experiencia declarada", "value":"3 años",
                 "source":"chat", "at":None, "source_message_id":"qa-inbound"}
            ],
            "missing":["Disponibilidad exacta"],
            "evidence":[{"id":"qa-msg-1","text":"Hago carpintería, llevo 3 años y tengo cuadrilla",
                         "at":None,"source_message_id":"qa-inbound"}],
            "message_count":1,"messages_reviewed":1,"limited":False,
            "fingerprint":"qa-stable-brief","ai_eligible":False,"ai":None,
            "review_required":True,"source":"datos_y_conversacion",
            "last_inbound_at":None,"trades":["Carpintería","Pintura"],
        }))

        fb_page.get_by_role("button", name="Red de Obras", exact=True).click()
        fb_page.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Facebook", exact=True).click()
        # GALANT UX Facebook: probar el parche con el navegador real y datos sintéticos.
        # La barra principal no debe duplicar la portada de Red de Obras.
        expect(fb_page.locator(".nw-facebook-workspace")).to_be_visible()
        expect(fb_page.locator(".nw-facebook-workspace .nw-heading")).to_have_count(0)
        expect(fb_page.locator(".fbov-metrics button")).to_have_count(4)
        expect(fb_page.get_by_text(
            "Solicita apoyo, comparte contratistas y coordina necesidades entre obras.",
            exact=True,
        )).to_have_count(0)
        fb_page.locator(".fbc-tools > summary").click()
        expect(fb_page.get_by_role("button", name="Guías de oficios")).to_be_visible()
        fb_page.locator(".fbc-header h2").click()
        expect(fb_page.get_by_role("button", name="Guías de oficios")).not_to_be_visible()
        # El redactor debe verse sin desplazar verticalmente toda la página.
        fb_page.get_by_role("navigation", name="Centro Facebook").get_by_role(
            "button", name="Conversaciones", exact=True).click()
        for width, height in [(1366, 768), (1024, 768), (1440, 900)]:
            fb_page.set_viewport_size({"width": width, "height": height})
            expect(fb_page.locator(".fbc-inbox")).to_be_visible()
            expect(fb_page.locator(".fbc-composer textarea")).to_be_visible()
            fb_page.wait_for_timeout(160)
            composer = fb_page.locator(".fbc-composer").bounding_box()
            assert composer, "Redactor de Messenger ausente"
            assert composer["y"] + composer["height"] <= height + 8, (
                f"El usuario debe bajar para enviar en {width}x{height}: {composer}"
            )
            # La burbuja global no debe cubrir el envío ni la sugerencia.
            assist = fb_page.locator(".galancito-trigger")
            if assist.is_visible():
                trigger = assist.bounding_box()
                send_button = fb_page.locator(".fbc-composer button[type='submit']").bounding_box()
                suggest_button = fb_page.get_by_role("button", name="Sugerir respuesta").bounding_box()
                assert trigger and send_button and suggest_button
                def overlaps(left, right):
                    return (
                        left["x"] < right["x"] + right["width"]
                        and left["x"] + left["width"] > right["x"]
                        and left["y"] < right["y"] + right["height"]
                        and left["y"] + left["height"] > right["y"]
                    )
                assert not overlaps(trigger, send_button), (
                    f"El acceso flotante a Galancito tapa Enviar en {width}x{height}"
                )
                assert not overlaps(trigger, suggest_button), (
                    f"El acceso flotante a Galancito tapa Sugerir respuesta en {width}x{height}"
                )
            assert fb_page.evaluate(
                "document.documentElement.scrollWidth <= window.innerWidth + 2"
            ), f"Desbordamiento horizontal en Facebook: {width}x{height}"
            fb_page.screenshot(
                path=str(args.output / f"facebook-inbox-{width}x{height}.png"),
                full_page=False,
            )
        fb_page.set_viewport_size({"width": 1440, "height": 1000})
        fb_page.get_by_role("navigation", name="Centro Facebook").get_by_role(
            "button", name="Resumen", exact=True).click()
        fb_page.screenshot(
            path=str(args.output / "facebook-resumen-compacto.png"),
            full_page=False,
        )
        fb_page.get_by_role("navigation", name="Centro Facebook").get_by_role(
            "button", name="Seguimiento", exact=True).click()
        expect(fb_page.get_by_role("button", name="Ver ficha").first).to_be_visible()
        fb_page.get_by_role("button", name="Ver contactos de Carpintería").click()
        expect(fb_page.get_by_role("searchbox", name="Buscar personas u oficios")).to_have_value("Carpintería")
        fb_page.get_by_role("button", name="Limpiar filtros").click()
        fb_page.get_by_role("button", name="Filtrar seguimiento: Responder").click()
        expect(fb_page.get_by_role("searchbox", name="Buscar personas u oficios")).to_have_value("Responder")
        fb_page.get_by_role("button", name="Limpiar filtros").click()
        fb_page.get_by_role("button", name="Ver ficha").first.click()
        sheet = fb_page.get_by_role("dialog", name="Ficha de Contacto QA")
        expect(sheet).to_be_visible()
        expect(sheet.get_by_role("heading", name="Datos generales")).to_be_visible()
        expect(sheet.get_by_role("heading", name="Galancito · Resumen del chat")).to_be_visible()
        expect(sheet.get_by_text("Hago carpintería, llevo 3 años y tengo cuadrilla")).to_be_visible()
        expect(sheet.get_by_role("heading", name="Datos identificados en la conversación")).to_be_visible()
        expect(sheet.get_by_role("button", name="Ver chat")).to_be_visible()
        assert not fb_page.locator(".fbc-inbox").is_visible(), "La ficha no debe navegar al chat"
        fb_page.screenshot(path=str(args.output / "ficha-facebook-qa.png"), full_page=True)
        # Los datos editados no se descartan al abrir el chat sin confirmación.
        sheet.get_by_role("button", name="Editar seguimiento").click()
        sheet.get_by_role("textbox", name="Nota interna").fill("Nota sintética sin guardar")
        fb_page.once("dialog", lambda prompt: prompt.dismiss())
        sheet.get_by_role("button", name="Ver chat").click()
        expect(sheet).to_be_visible()
        fb_page.once("dialog", lambda prompt: prompt.accept())
        sheet.get_by_role("button", name="Ver chat").click()
        expect(sheet).not_to_be_visible()
        expect(fb_page.locator(".fbc-inbox")).to_be_visible()
        fb_page.set_viewport_size({"width":390,"height":844})
        fb_page.get_by_role("navigation", name="Centro Facebook").get_by_role(
            "button", name="Seguimiento", exact=True).click()
        fb_page.get_by_role("button", name="Ver ficha").first.click()
        expect(fb_page.get_by_role("dialog", name="Ficha de Contacto QA")).to_be_visible()
        assert fb_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
            "Ficha Facebook: desbordamiento horizontal en móvil")
        fb_page.screenshot(path=str(args.output / "ficha-facebook-movil-qa.png"), full_page=True)
        fb_page.get_by_role("button", name="Cerrar ficha").click()
        fb_ctx.close()
        # Independent request for the master workflow. Meta stays disabled in QA.
        workflow_title = "Revisión y cierre " + run
        workflow = mutation(a_ctx, root + "/requirements", {
            "site_id": destination["id"], "specialty": "Carpintería", "title": workflow_title,
            "workers": 3, "start_date": start, "end_date": end, "deadline": start, "state": "published",
            "items": [{"name": "Instalación", "quantity": 1, "unit": "gl", "start_date": start, "end_date": end}],
        })
        workflow_path = "/requirements/" + workflow["id"]
        workflow_candidate = next(row for row in api(admin_ctx, workflow_path + "/candidates")["candidates"]
                                  if row["name"] == "Prospecto sintético de Red de Obras")
        # Complete only synthetic fixture fields, with explicit QA evidence.
        synthetic_values = {"Nombre": ("name", "Prospecto sintético de Red de Obras"),
                            "Oficio": ("specialty", "Carpintería"),
                            "Comuna": ("work_area", "Concepción"),
                            "Experiencia": ("experience", "5 años declarados en la prueba"),
                            "Disponibilidad": ("availability", start),
                            "Contacto": ("contact_email", "qa@example.cl")}
        for label in workflow_candidate["handoff"]["missing"]:
            field, value = synthetic_values[label]
            csrf = next(c["value"] for c in admin_ctx.cookies() if c["name"] == "galant_post_csrf")
            response = admin_ctx.request.patch(args.url + root + workflow_path + "/candidates/" + workflow_candidate["id"] + "/profile",
                data={"field": field, "value": value, "evidence": "Dato sintético verificado para QA", "revision": workflow_candidate["profile_revision"]},
                headers={"X-CSRF-Token": csrf})
            assert response.ok, response.text()
            workflow_candidate = next(row for row in api(admin_ctx, workflow_path + "/candidates")["candidates"]
                                      if row["id"] == workflow_candidate["id"])
        assert not workflow_candidate["handoff"]["missing"]
        assert api(a_ctx, workflow_path + "/candidates")["candidates"] == []
        assert a_ctx.request.get(args.url + root + workflow_path + "/candidates/" + workflow_candidate["id"] + "/chat").status == 403

        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role(
            "button", name="Requerimientos", exact=True
        ).click()
        admin.get_by_role("button", name="Gestionar " + workflow_title, exact=True).click()
        review = admin.get_by_role("dialog")
        # Search remains reachable even if the selected prospect is outside page one.
        review.get_by_role("button", name="Buscar en red", exact=True).click()
        review.get_by_role("textbox", name="Buscar candidatos").fill("Prospecto sintético de Red de Obras")
        review.locator(".nwc-person").filter(has_text="Prospecto sintético de Red de Obras").click()
        review.get_by_role("button", name="Buscar en red", exact=True).click()
        stages = review.get_by_role("group", name="Etapas de los prospectos")
        expect(stages.get_by_role("button")).to_have_count(5)
        expect(stages.locator('[data-stage="ready"]')).to_be_visible()
        expect(review.get_by_role("complementary", name="Conversación del prospecto")).to_be_visible()
        expect(review.get_by_role("log", name="Historial de Messenger y mensajes internos")).to_be_visible()
        workspace_controls = review.get_by_role("group", name="Espacio de trabajo")
        workspace_controls.get_by_role("button", name="Ocultar lista", exact=True).click()
        expect(review.get_by_role("region", name="Posibles candidatos")).not_to_be_visible()
        workspace_controls.get_by_role("button", name="Mostrar lista", exact=True).click()
        expect(review.get_by_role("region", name="Posibles candidatos")).to_be_visible()
        workspace_controls.get_by_role("button", name="Chat amplio", exact=True).click()
        expect(review.get_by_role("region", name="Ficha del candidato")).not_to_be_visible()
        workspace_controls.get_by_role("button", name="Todo", exact=True).click()
        expect(review.get_by_role("region", name="Ficha del candidato")).to_be_visible()
        original_size = admin.viewport_size
        admin.set_viewport_size({"width": 1334, "height": 646})
        expect(review.locator("#nwc-requirement-details")).not_to_be_visible()
        assert review.locator(".nwc-content").evaluate("(el) => el.getBoundingClientRect().top - el.closest('dialog').getBoundingClientRect().top <= 240"), "Cabecera ocupa demasiado espacio"
        assert review.locator(".nwc-people").evaluate("(el) => getComputedStyle(el).overflowY === 'visible'"), "Lista de prospectos con scroll anidado"
        assert review.locator("aside.nwc-profile").evaluate("(el) => getComputedStyle(el).overflowY === 'visible'"), "Chat con scroll anidado"
        if review.locator(".nwc-compact-workspace").get_attribute("data-expanded") == "false":
            assert review.locator(".nwc-chat-compose-row textarea").evaluate("(el) => el.getBoundingClientRect().bottom <= window.innerHeight + 2"), "Compositor fuera de la pantalla"
        admin.screenshot(path=str(args.output / "seguimiento-inteligente-maestro.png"), full_page=True)
        admin.set_viewport_size({"width": 390, "height": 844})
        assert review.evaluate("(el) => el.scrollWidth <= el.clientWidth + 2"), "Desbordamiento horizontal en móvil"
        admin.screenshot(path=str(args.output / "seguimiento-inteligente-movil.png"), full_page=True)
        if original_size:
            admin.set_viewport_size(original_size)
        for label, evidence in [
            ("Dominio del oficio", "Se revisó un ejemplo de instalación"),
            ("Experiencia comprobada", "Se revisaron dos trabajos declarados"),
            ("Calidad de trabajos y referencias", "Se verificó una referencia sintética"),
            ("Capacidad de coordinación", "Confirmó dotación y fechas en la prueba"),
        ]:
            review.get_by_label(label, exact=True).fill(evidence)
            review.get_by_label("Nota: " + label, exact=True).select_option("4")
        review.get_by_role("button", name="Guardar evaluación").click()
        expect(review.get_by_role("button", name="Aprobar y entregar a obra")).to_be_enabled()
        admin.screenshot(path=str(args.output / "supervisor-evaluacion.png"), full_page=True)
        review.get_by_role("button", name="Aprobar y entregar a obra").click()
        expect(review.get_by_text("Contacto entregado a obra", exact=True)).to_be_visible()
        review.get_by_role("button", name="Tablero", exact=True).click()
        board = review.get_by_label("Tablero de selección")
        expect(review.get_by_role("region", name="Ficha del candidato")).not_to_be_visible()
        expect(review.get_by_role("complementary", name="Conversación del prospecto")).not_to_be_visible()
        expect(board.get_by_role("region", name="Entregados a obra").get_by_text(
            "Prospecto sintético de Red de Obras", exact=True
        )).to_be_visible()
        previous_viewport = admin.viewport_size
        admin.set_viewport_size({"width": 390, "height": 844})
        assert board.evaluate("(el) => el.scrollWidth <= el.clientWidth + 2"), "Tablero desborda en móvil"
        if previous_viewport:
            admin.set_viewport_size(previous_viewport)
        review.get_by_role("button", name="Ocultar tablero").click()
        expect(review.get_by_role("region", name="Ficha del candidato")).to_be_visible()
        review.get_by_role("button", name="Abrir chat con Prospecto sintético de Red de Obras").click()
        review.get_by_role("button", name="Tomar control humano").click()
        review.get_by_role("button", name="Devolver a Galancito").click()
        expect(review.get_by_role("button", name="Tomar control humano")).to_be_visible()
        review.get_by_role("button", name="Cerrar panel").click()
        expect(review).not_to_be_visible()

        a.get_by_role("navigation", name="Seguimiento de las necesidades").get_by_role(
            "button", name="Solicitudes", exact=True
        ).click()
        a.get_by_label("Alcance de requerimientos", exact=True).select_option("mine")
        a.get_by_role("group", name="Filtrar por estado").get_by_role("button", name="Requieren tu acción").click()
        workflow_row = a.locator(".nwh-row").filter(has_text=workflow_title)
        expect(workflow_row.get_by_role("button", name="Revisar prospectos")).to_be_visible()
        workflow_row.get_by_role("button", name="Revisar prospectos").click()
        request_detail = a.get_by_role("dialog")
        expect(request_detail.get_by_role("heading", name="Contactos aprobados")).to_be_visible()
        request_detail.locator(".nwc-person").filter(has_text="Prospecto sintético de Red de Obras").click()
        request_detail.get_by_role("button", name="Abrir chat con Prospecto sintético de Red de Obras").click()
        textbox = request_detail.get_by_role("textbox", name="Mensaje interno", exact=False)
        textbox.fill("Borrador sintético que debe sobrevivir al volver")
        request_detail.get_by_role("button", name="Volver a la ficha").click()
        request_detail.get_by_role("button", name="Abrir chat con Prospecto sintético de Red de Obras").click()
        expect(textbox).to_have_value("Borrador sintético que debe sobrevivir al volver")
        textbox.clear()
        request_detail.get_by_role("button", name="Volver a la ficha").click()
        request_detail.get_by_role("button", name="Marcar mi interés").click()
        expect(request_detail.get_by_role("button", name="Retirar mi interés")).to_be_visible()
        request_detail.get_by_role("button", name="Seleccionar", exact=True).click()
        expect(request_detail.get_by_role("button", name="Confirmar acuerdo", exact=True)).to_be_enabled()
        request_detail.get_by_role("button", name="Cerrar panel").click()
        workflow_row.get_by_role("button", name="Confirmar acuerdo", exact=True).click()
        confirm_agreement = request_detail.get_by_role("button", name="Confirmar acuerdo", exact=True)
        expect(confirm_agreement).to_be_focused()
        confirm_agreement.click()
        expect(confirm_agreement).to_have_count(0)
        request_detail.get_by_role("button", name="Cerrar panel").click()
        workflow_row.get_by_role("button", name="Revisar y cerrar", exact=True).click()
        closure_dialog = a.get_by_role("dialog", name="Finalizar con acuerdo")
        expect(closure_dialog.get_by_text("Prospecto sintético de Red de Obras", exact=True)).to_be_visible()
        closure_dialog.get_by_role("button", name="Confirmar cierre").click()
        expect(request_detail.get_by_role("heading", name="Finalizado con acuerdo")).to_be_visible()
        a.screenshot(path=str(args.output / "residente-cierre.png"), full_page=True)
        assert api(a_ctx, workflow_path)["search_closed"]
        request_detail.get_by_role("button", name="Cerrar panel").click()
        a.get_by_role("group", name="Filtrar por estado").get_by_role("button", name="Finalizados").click()
        expect(a.locator(".nwh-row").filter(has_text=workflow_title).get_by_role("button", name="Ver resultado")).to_be_visible()
        a.screenshot(path=str(args.output / "residente-requerimientos-maestro.png"), full_page=True)
        admin.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role("button", name="Requerimientos", exact=True).click()
        management = admin.get_by_role("region", name="Bandeja de gestión de requerimientos")
        management.get_by_role("group", name="Estado de gestión").get_by_role("button", name="Finalizados", exact=True).click()
        management.get_by_role("textbox", name="Buscar requerimientos").fill(workflow_title)
        # Playwright evaluates has relative to each row, not the outer region.
        closed_row = management.get_by_role("row").filter(has=admin.get_by_role("button", name="Gestionar " + workflow_title, exact=True))
        expect(closed_row.locator(".nwh-management-state")).to_have_text("Resuelto")
        expect(closed_row.locator(".nwh-management-state")).to_have_attribute("data-tone", "good")
        expect(closed_row.locator(".nwh-next")).to_contain_text("Prospecto sintético de Red de Obras")
        admin.screenshot(path=str(args.output / "supervisor-requerimientos-maestro.png"), full_page=True)
        original_viewport = admin.viewport_size
        admin.set_viewport_size({"width": 390, "height": 844})
        expect(management.get_by_role("table", name="Requerimientos por gestionar")).to_be_visible()
        assert admin.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Desbordamiento horizontal en gestión de requerimientos"
        admin.screenshot(path=str(args.output / "supervisor-requerimientos-maestro-movil.png"), full_page=True)
        if original_viewport:
            admin.set_viewport_size(original_viewport)
        management.get_by_role("textbox", name="Buscar requerimientos").fill("")
        management.get_by_role("group", name="Estado de gestión").get_by_role("button", name="Todos", exact=True).click()
        admin.get_by_role("button", name="Gestionar " + workflow_title, exact=True).click()
        result = admin.get_by_role("dialog")
        docs = result.get_by_role("region", name="Documentación de ingreso")
        docs.get_by_label("Correo del contratista").fill("qa@example.cl")
        docs.get_by_label("Enlace HTTPS autorizado").fill("https://example.cl/documentos")
        docs.get_by_role("button", name="Preparar correo", exact=True).click()
        expect(docs.get_by_text("Correo preparado · no enviado", exact=True)).to_be_visible()
        assert api(admin_ctx, workflow_path)["search_outcome"]["entry_documents"][workflow_candidate["id"]]["status"] == "draft"
        docs.get_by_label("Indicaciones", exact=True).fill("Cambio sintético no guardado")
        admin.once("dialog", lambda prompt: prompt.dismiss())
        result.get_by_role("button", name="Cerrar panel").click()
        expect(result).to_be_visible()
        with admin.expect_response(lambda r: r.request.method == "PUT" and "/entry-documents/" in r.url) as saved_doc:
            docs.get_by_role("button", name="Preparar correo", exact=True).click()
        assert saved_doc.value.ok, saved_doc.value.text()
        persisted_doc = saved_doc.value.json()["entry_documents"][workflow_candidate["id"]]
        assert persisted_doc["revision"] == 2, persisted_doc
        assert persisted_doc["notes"] == "Cambio sintético no guardado", persisted_doc
        assert persisted_doc["status"] == "draft", persisted_doc
        expect(docs.get_by_text("Correo preparado · no enviado", exact=True)).to_be_visible()
        expect(docs.get_by_role("button", name="Preparar correo", exact=True)).to_be_enabled()
        expect(docs.get_by_label("Indicaciones", exact=True)).to_have_value("Cambio sintético no guardado")
        assert api(admin_ctx, workflow_path)["search_outcome"]["entry_documents"][workflow_candidate["id"]]["notes"] == "Cambio sintético no guardado"
        result.get_by_role("button", name="Cerrar panel").click()
        expect(result).not_to_be_visible()
        admin.get_by_role("button", name="Gestionar " + workflow_title, exact=True).click()
        reopened = admin.get_by_role("dialog", name="Detalle del requerimiento")
        reopened_docs = reopened.get_by_role("region", name="Documentación de ingreso")
        expect(reopened_docs.get_by_role("textbox", name="Indicaciones", exact=True)).to_have_value("Cambio sintético no guardado")
        expect(reopened_docs.get_by_text("Correo preparado · no enviado", exact=True)).to_be_visible()
        admin.screenshot(path=str(args.output / "supervisor-documentacion.png"), full_page=True)
        reopened.get_by_role("button", name="Cerrar panel").click()
        expect(reopened).not_to_be_visible()
        unfilled_title = "Cierre sin acuerdo " + run
        unfilled = mutation(a_ctx, root + "/requirements", {
            "site_id": destination["id"], "specialty": "Carpintería", "title": unfilled_title,
            "workers": 3, "start_date": start, "end_date": end, "deadline": start, "state": "published",
            "items": [{"name": "Instalación", "quantity": 1, "unit": "gl", "start_date": start, "end_date": end}],
        })
        csrf = next(c["value"] for c in a_ctx.cookies() if c["name"] == "galant_post_csrf")
        saved = a_ctx.request.put(args.url + root + "/requirements/" + unfilled["id"] + "/search-closure",
            data={"outcome": "no_agreement", "version": unfilled["version"], "reason": "Sin candidatos compatibles"},
            headers={"X-CSRF-Token": csrf})
        assert saved.ok, saved.text()
        a.reload()
        a.get_by_role("navigation", name="Red de Obras", exact=True).get_by_role("button", name="Requerimientos", exact=True).click()
        a.get_by_role("group", name="Filtrar por estado").get_by_role("button", name="Finalizados").click()
        unfilled_row = a.locator(".nwh-row").filter(has_text=unfilled_title)
        expect(unfilled_row.get_by_text("Cerrado sin acuerdo", exact=True)).to_be_visible()
        expect(unfilled_row.locator(".nwh-track li.complete").filter(has_text="Cierre")).to_have_count(1)
        expect(unfilled_row.locator(".nwh-track li.complete").filter(has_text="Acuerdo")).to_have_count(0)
        assert not errors, errors
        assert not failures, failures
        health = admin_ctx.request.get(args.url + "/api/v1/health")
        assert health.ok
        report = {
            "result": "PASS",
            "version": health.json()["version"],
            "commit": health.json().get("commit"),
            "master_workflow": "PASS",
            "requirement_id": req["id"],
            "workflow_id": workflow["id"],
            "capacity_id": cap["id"],
            "conversation_id": conversation["id"],
            "awarded": 100,
            "pending": 0,
            "executed": 0,
            "javascript_errors": errors,
            "server_errors": failures,
            "desktop": "PASS",
            "mobile": "PASS",
            "restart_persistence": "NOT_RUN",
        }
        (args.output / "browser-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False)
        )
        print(
            "PASS: permisos, evaluación, entrega a obra, interés, acuerdo, cierre, Messenger sintético, partidas y móvil; sin errores JavaScript ni HTTP 5xx"
        )
        browser.close()


if __name__ == "__main__":
    main()
