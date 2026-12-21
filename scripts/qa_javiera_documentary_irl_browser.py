"""Browser QA: Javiera documentary intake is isolated from GALANT operational registry.

Use only isolated stack (localhost) and synthetic QA identities.
"""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect
from qa_javiera_v165_workflow_browser import _api, _rut


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18612")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in ("127.0.0.1", "localhost"):
        raise SystemExit("Solo QA aislado: nunca ejecutar sobre datos reales.")
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"version": "Javiera documental + IRL", "status": "FAIL", "scenarios": {}}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True,
            executable_path=os.environ.get("GALANT_QA_BROWSER_EXECUTABLE") or None)
        context = browser.new_context(viewport={"width": 1440, "height": 940},
                                       reduced_motion="reduce")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(args.url, wait_until="domcontentloaded")
            page.get_by_label("Correo electrónico", exact=True).fill(os.environ["GALANT_JAVIERA_QA_EMAIL"])
            page.get_by_label("Contraseña", exact=True).fill(os.environ["GALANT_JAVIERA_QA_PASSWORD"])
            page.get_by_role("button", name="Ingresar a GALANT").click()
            expect(page.get_by_role("button", name="Menú de usuario")).to_be_visible(timeout=15000)
            sites = _api(context, args.url, "/ops/sites")
            site = next(x for x in sites if x["name"] == "Brisas de Junquillar")
            operational_before = _api(context, args.url, "/ops/contractors?site_id=" + site["id"])
            page.goto(args.url + "/proyecto-javiera", wait_until="domcontentloaded")
            expect(page.get_by_role("button", name="Contratista nuevo")).to_be_visible()
            expect(page.get_by_role("button", name="Contratista existente")).to_be_visible()
            expect(page.locator(".galancito-trigger")).to_have_count(0)
            page.get_by_role("button", name="Contratista nuevo").click()
            expect(page.get_by_role("heading", name="Generación documental interactiva")).to_be_visible()
            expect(page.get_by_role("heading", name="¿Qué necesitas generar?")).to_be_visible()
            expect(page.locator(".jv-compact-header")).to_be_visible()
            expect(page.locator(".jv-module .jv-hero")).to_have_count(0)
            expect(page.locator(".jv-compact-steps li")).to_have_count(3)
            assert page.locator(".jv-compact-header").bounding_box()["height"] <= 115
            expect(page.locator(".galancito-trigger")).to_have_count(0)
            page.screenshot(path=str(args.output / "javiera-compact-selection.png"), full_page=True)
            page.get_by_label("Fecha efectiva del evento").fill("2000-01-01")
            page.get_by_role("combobox", name="Obra", exact=True).select_option(site["id"])
            expect(page.get_by_label("Fecha efectiva del evento")).not_to_have_value("2000-01-01")
            suffix = uuid4().hex[:8]
            page.get_by_label("Razón social", exact=True).fill("JAVIERA DOCUMENTAL QA " + suffix)
            page.get_by_label("RUT de empresa", exact=True).fill(_rut(78000000 + int(suffix, 16) % 999999))
            page.get_by_role("button", name="Guardar y continuar").click()
            expect(page.get_by_text("Empresa guardada solo en Proyecto Javiera", exact=False)).to_be_visible(timeout=12000)
            operational_after = _api(context, args.url, "/ops/contractors?site_id=" + site["id"])
            assert len(operational_after) == len(operational_before)
            report["scenarios"]["company_never_creates_operational_contractor"] = "PASS"

            page.get_by_label("Nombre del trabajador", exact=True).fill("RENE SINTETICO " + suffix)
            page.get_by_label("RUT del trabajador", exact=True).fill(_rut(22000000 + int(suffix, 16) % 999999))
            page.get_by_role("button", name="Guardar trabajador").click()
            expect(page.get_by_text("Trabajador guardado solo en Proyecto Javiera", exact=False)).to_be_visible(timeout=12000)
            operational_workers = _api(context, args.url, "/ops/workers?site_id=" + site["id"])
            assert not any("RENE SINTETICO " + suffix == x.get("name") for x in operational_workers)
            report["scenarios"]["worker_never_creates_operational_assignment"] = "PASS"

            page.get_by_role("button", name="Solo prevención").click()
            page.get_by_label("Buscar documento").fill("Contrato de trabajo")
            page.locator(".jv-picker-card input").check()
            page.get_by_label("Buscar documento").fill("")
            expect(page.get_by_role("button",name="Guardar ficha y verificar")).to_be_disabled()
            role_select=page.get_by_role("combobox",name="Cargo o especialidad")
            role_select.fill("alfom")
            expect(page.get_by_role("option",name="ALFOMBRERO",exact=True)).to_be_visible()
            assert page.locator("datalist#javiera-cargos").count()==0
            page.screenshot(path=str(args.output / "javiera-role-picker.png"))
            role_select.press("Enter")
            expect(role_select).to_have_value("ALFOMBRERO")
            page.get_by_role("button",name="Mostrar cargos",exact=True).click()
            expect(page.get_by_role("option",name="TECHUMBRE",exact=True)).to_be_visible()
            expect(page.get_by_role("option",name="ALFOMBRERO",exact=True)).to_be_visible()
            role_select.press("Escape")
            report["scenarios"]["searchable_role_picker_keyboard"]="PASS"
            page.get_by_label("Cargo o especialidad").fill("TECHUMBRE")
            expect(page.get_by_label("Cargo o especialidad")).to_have_value("TECHUMBRE")
            expect(page.get_by_role("button",name="Guardar ficha y verificar")).to_be_enabled()
            report["scenarios"]["mixed_selection_role_required_independent_of_order"] = "PASS"
            page.get_by_role("button", name="Solo prevención").click()
            expect(page.get_by_text("5 seleccionados", exact=False)).to_be_visible()
            expect(page.locator(".jv-picker-card.preventive.chosen")).to_have_count(5)
            assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
            durations = page.locator(".jv-picker-card.chosen").evaluate_all(
                "(els) => els.map(el => getComputedStyle(el).transitionDuration)")
            assert all(all(float(value.strip().removesuffix("s")) == 0 for value in duration.split(",")) for duration in durations), durations
            report["scenarios"]["reduced_motion_no_transition"] = "PASS"
            page.get_by_role("button", name="Limpiar selección").click()
            page.get_by_label("Buscar documento").fill("IRL")
            expect(page.locator(".jv-picker-card")).to_have_count(1)
            page.locator(".jv-picker-card input").check()
            page.get_by_label("Buscar documento").fill("")
            page.get_by_text("Fechas por documento",exact=True).click()
            date_field = page.get_by_label("Fecha de Información de riesgos laborales (IRL)",exact=True)
            date_field.fill("2026-11-17")
            expect(date_field).to_have_value("2026-11-17")
            page.get_by_role("button",name="Guardar ficha y verificar").click()
            expect(page.get_by_text("Ficha guardada.",exact=False)).to_be_visible(timeout=16000)
            toast=page.locator(".jv-feedback-toast")
            expect(toast).to_be_visible()
            bounds=toast.bounding_box()
            assert bounds and 12<=bounds["x"]<=24
            assert page.viewport_size["height"]-40<=bounds["y"]+bounds["height"]<=page.viewport_size["height"]-8
            assert page.locator(".jv-simple-workspace > .jv-error").count()==0
            page.screenshot(path=str(args.output / "javiera-feedback-bottom-left.png"))
            report["scenarios"]["feedback_bottom_left"]="PASS"
            page.evaluate("window.scrollTo(0,document.querySelector('.jv-form').getBoundingClientRect().top+scrollY+220)")
            panel=page.get_by_role("complementary",name="Documentos que puedes exportar a PDF")
            header=page.locator(".topbar").bounding_box()
            panel_bounds=panel.bounding_box()
            assert header and panel_bounds and panel_bounds["y"]>=header["y"]+header["height"]-1
            page.screenshot(path=str(args.output / "javiera-panel-scroll.png"))
            report["scenarios"]["export_panel_tracks_header"]="PASS"
            card = page.locator(".jv-doc-groups .jv-doc-card").filter(has_text="IRL")
            actions = card.locator(".jv-document-actions button")
            expect(actions).to_have_count(2)
            expect(actions.nth(0)).to_have_text("Previsualizar")
            expect(actions.nth(1)).to_have_text("Descargar")
            assert card.get_by_role("button", name="Documento seleccionado").count() == 0
            if "Error de plantilla" in (card.inner_text() or ""):
                assert actions.nth(0).is_disabled() and actions.nth(1).is_disabled()
            report["scenarios"]["document_actions_direct_and_guarded"] = "PASS"
            report["scenarios"]["techumbre_and_multi_document"] = "PASS"
            quality = page.get_by_role("region", name="Centro de calidad documental")
            expect(quality).to_be_visible()
            quality.get_by_role("button", name="Consultar últimas 20 verificaciones").click()
            expect(quality.locator("details")).to_have_count(1)
            with page.expect_response(lambda response: "/preflight?" in response.url and "&code=irl" in response.url) as rechecked:
                quality.get_by_role("button", name="Volver a comprobar Información de riesgos laborales (IRL)", exact=True).click()
            assert rechecked.value.status == 200
            expect(quality.get_by_role("button", name="Consultar últimas 20 verificaciones")).to_be_enabled()
            quality.get_by_role("button", name="Consultar últimas 20 verificaciones").click()
            expect(quality.locator("details")).to_have_count(2)
            report["scenarios"]["quality_history_and_single_document_recheck"] = "PASS"
            quality.screenshot(path=str(args.output / "javiera-quality-desktop.png"))
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
            quality.screenshot(path=str(args.output / "javiera-quality-mobile.png"))
            page.set_viewport_size({"width":1440,"height":940})
            # Existing contractor must retrieve the same independent identity.
            page.get_by_role("region",name="Proyecto Javiera").get_by_role("button",name="Proyecto JAVIERA").click()
            page.get_by_role("button", name="Contratista existente").click()
            page.get_by_role("combobox", name="Obra", exact=True).select_option(site["id"])
            company_select=page.get_by_role("combobox", name="Empresa registrada")
            company_select.locator("option",has_text="JAVIERA DOCUMENTAL QA " + suffix).wait_for(state="attached")
            company_value=company_select.locator("option",has_text="JAVIERA DOCUMENTAL QA " + suffix).get_attribute("value")
            assert company_value
            company_select.select_option(company_value)
            worker_select=page.get_by_role("combobox",name="Trabajador")
            worker_select.locator("option",has_text="RENE SINTETICO " + suffix).wait_for(state="attached")
            worker_value=worker_select.locator("option",has_text="RENE SINTETICO " + suffix).get_attribute("value")
            assert worker_value
            worker_select.select_option(worker_value)
            expect(worker_select).to_have_value(worker_value)
            expect(page.locator(".jv-hint").filter(has_text="RENE SINTETICO " + suffix)).to_be_visible()
            expect(page.get_by_label("Cargo o especialidad")).to_have_value("TECHUMBRE",timeout=15000)
            expect(page.get_by_text("Ficha anterior recuperada.",exact=False)).to_be_visible()
            expect(page.get_by_label("Fecha de Información de riesgos laborales (IRL)",exact=True)).to_have_value("2026-11-17")
            report["scenarios"]["document_event_date_persists"] = "PASS"
            report["scenarios"]["original_new_existing_entry_reuses_documentary_identity"]="PASS"

            page.screenshot(path=str(args.output / "javiera-documental-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_role("button",name="Guardar ficha y verificar").click()
            mobile_toast=page.locator(".jv-feedback-toast")
            expect(mobile_toast).to_be_visible()
            mobile_bounds=mobile_toast.bounding_box()
            assert mobile_bounds and mobile_bounds["x"]>=12 and mobile_bounds["x"]+mobile_bounds["width"]<=378
            assert 804<=mobile_bounds["y"]+mobile_bounds["height"]<=836
            page.screenshot(path=str(args.output / "javiera-feedback-mobile.png"))
            mobile_panel=page.get_by_role("complementary",name="Documentos que puedes exportar a PDF").bounding_box()
            mobile_header=page.locator(".topbar").bounding_box()
            assert mobile_panel and mobile_header and mobile_panel["y"]>=mobile_header["y"]+mobile_header["height"]-1
            report["scenarios"]["mobile_feedback_visible"]="PASS"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
            buttons = page.locator(".jv-doc-card .jv-document-actions button")
            expect(buttons).to_have_count(2)
            left, right = buttons.nth(0).bounding_box(), buttons.nth(1).bounding_box()
            assert left and right and left["y"] == right["y"]
            assert left["x"] + left["width"] <= right["x"]
            assert right["x"] + right["width"] <= 392
            report["scenarios"]["mobile_actions_aligned"] = "PASS"
            page.screenshot(path=str(args.output / "javiera-documental-mobile.png"), full_page=True)
            report["scenarios"]["mobile_no_horizontal_scroll"] = "PASS"
            page.set_viewport_size({"width": 1440, "height": 940})
            page.get_by_role("button", name="Limpiar selección").click()
            page.get_by_label("Buscar documento").fill("Contrato de trabajo")
            page.locator(".jv-picker-card input").check()
            employment = page.get_by_role("combobox", name="Vínculo laboral", exact=True)
            expect(employment).to_have_value("")
            with page.expect_response(lambda response: "/preflight?" in response.url) as unconfirmed:
                page.get_by_role("button", name="Guardar ficha y verificar").click()
            contract = unconfirmed.value.json()["documents"][0]
            assert contract["status"] == "POR_DETERMINAR", contract
            expect(employment).to_have_attribute("aria-invalid", "true")
            employment.select_option("dependiente")
            with page.expect_response(lambda response: "/preflight?" in response.url) as confirmed:
                page.get_by_role("button", name="Guardar ficha y verificar").click()
            contract = confirmed.value.json()["documents"][0]
            assert contract["status"] == "FALTAN_DATOS", contract
            expect(employment).not_to_have_attribute("aria-invalid", "true")
            page.get_by_role("region",name="Proyecto Javiera").get_by_role("button",name="Proyecto JAVIERA").click()
            page.get_by_role("button", name="Contratista existente").click()
            page.get_by_role("combobox", name="Obra", exact=True).select_option(site["id"])
            page.get_by_role("combobox", name="Empresa registrada").select_option(company_value)
            page.get_by_role("combobox", name="Trabajador").select_option(worker_value)
            expect(employment).to_have_value("dependiente")
            report["scenarios"]["labor_contract_requires_and_recovers_explicit_employment"] = "PASS"
            page.get_by_role("button", name="Editar formatos y matrices").click()
            expect(page.get_by_role("heading", name="Documentos y matrices")).to_be_visible(timeout=12000)
            report["scenarios"]["excel_master_editor_reachable"] = "PASS"
            assert not errors, errors
            report["status"] = "PASS"
            print("PASS Javiera documental — altas aisladas, TECHUMBRE, documentos y móvil")
        finally:
            (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()


if __name__ == "__main__":
    main()
