"""JAVIERA Studio browser acceptance — only isolated, synthetic QA.

Run in the dedicated QA browser job after an isolated stack is started:
  python scripts/qa_javiera_studio_browser.py --url http://127.0.0.1:18612 --output /tmp/javiera-studio

Uses GALANT_JAVIERA_QA_EMAIL / GALANT_JAVIERA_QA_PASSWORD and optionally
GALANT_QA_BROWSER_EXECUTABLE. Seeds uniquely named synthetic documentary
identities, drafts and formats; it does not approve, issue or deploy anything.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode, urlparse
from uuid import uuid4
from zoneinfo import ZoneInfo
import fitz

from playwright.sync_api import expect, sync_playwright


STUDIO = "/javiera/studio"
LEGACY = "/javiera/v166"
API_PREFIX = "/api/v1"


def rut(number: int) -> str:
    total = sum(int(n) * (2 + i % 6) for i, n in enumerate(reversed(str(number))))
    digit = 11 - total % 11
    return f"{number}-{'0' if digit == 11 else 'K' if digit == 10 else digit}"


def call(context, base, path, method="GET", data=None, status=200, raw=False):
    token = next((c["value"] for c in context.cookies() if c["name"] == "galant_post_csrf"), "")
    response = context.request.fetch(base + API_PREFIX + path, method=method,
                                     data=data, headers={"X-CSRF-Token": token})
    assert response.status == status, (method, path, response.status, response.text()[:1000])
    return response if raw else response.json()


def seed(context, base, suffix):
    """Create two synthetic active operational workers with linked documentary copies in isolated QA."""
    site = next(s for s in call(context, base, "/ops/sites") if s["name"] == "Brisas de Junquillar")
    seed_number = int(suffix, 16) % 999999
    company_name = "QA STUDIO EMPRESA " + suffix
    association = call(context, base, "/ops/contractors", "POST", {
        "site_id": site["id"], "name": company_name, "rut": rut(76000000 + seed_number),
        "nature": "with_workers", "frequency": "fixed", "contract_status": "active",
        "historical_code": "CT"}, status=201)
    company = call(context, base, LEGACY + "/companies", "POST", {
        "site_id": site["id"], "origin": "operational", "source_id": association["contractor_id"],
        "active_only": True, "details": {},
    })
    dossiers = []
    role = "QA STUDIO CARGO " + suffix.upper()
    for i, label in enumerate(("ALFA", "BETA")):
        name = "QA STUDIO " + label + " " + suffix
        person_rut = rut(20000000 + seed_number + i)
        worker = call(context, base, "/ops/workers", "POST", {
            "site_id": site["id"], "contractor_id": association["contractor_id"],
            "name": name, "rut": person_rut}, status=201)
        person = call(context, base, LEGACY + "/people", "POST", {
            "company_id": company["id"], "origin": "operational",
            "active_only": True, "source_id": worker["worker_id"], "details": {},
        })
        record = call(context, base, LEGACY + "/dossiers", "POST", {
            "site_id": site["id"], "company_id": company["id"], "person_id": person["id"],
            "relationship": "contractor", "selected_codes": ["pts", "ppe_delivery"],
            "shared": {"role": role}, "document_data": {},
        })
        dossiers.append({"id": record["id"], "name": person["name"], "rut": person_rut, "company": company["name"], "company_id": company["id"], "site": site["id"], "role": role,
                         "path": STUDIO + "/dossiers/" + record["id"] + "/drafts"})
    a, b = dossiers
    activity_a = "Actividad ALFA " + suffix
    draft_a = call(context, base, a["path"], "POST", {
        "code": "pts", "activity": activity_a, "include_reference": False,
    })
    assert draft_a["content"]["values"]["worker.name"] == a["name"]
    return a, b, role, draft_a, rut(15000000 + seed_number)


def studio(page):
    """Scope wizard interactions away from the shell/sidebar/navigation."""
    return page.locator(".js-studio")


def select_company(page, dossier, legacy=True):
    # Company is selected once, before documents; re-use current context on return.
    context = studio(page).locator(".jx-company-context")
    if context.count() and dossier["company"] in context.inner_text():
        if legacy and studio(page).get_by_role("button", name="Edición avanzada").count():
            studio(page).get_by_role("button", name="Edición avanzada").click()
        return
    if context.count():
        studio(page).get_by_role("button", name="Cambiar contratista", exact=True).click()
    studio(page).get_by_role("button", name=re.compile("^Contratista activo")).click()
    studio(page).get_by_label("Obra", exact=True).select_option(dossier["site"])
    studio(page).get_by_placeholder("Buscar razón social o RUT").fill(dossier["company"])
    company = studio(page).locator(".jx-company-row").filter(has_text=dossier["company"])
    expect(company).to_have_count(1)
    company.click()
    expect(context).to_contain_text(dossier["company"])
    if legacy:
        studio(page).get_by_role("button", name="Edición avanzada").click()


def select_documents(page, activity, dossier=None, new=False):
    if dossier:
        select_company(page, dossier)
    expect(studio(page).locator(".jx-company-context")).to_be_visible()
    if new:
        studio(page).get_by_role("button", name="Nuevo trabajador", exact=True).click()
    cards = studio(page).locator(".jx-document-list label")
    expect(cards).to_have_count(7)
    expect(cards.filter(has=page.get_by_text("Procedimiento de trabajo seguro", exact=True))).to_have_count(0)
    proceed = studio(page).get_by_role("button", name="Continuar", exact=True)
    expect(proceed).to_be_disabled()
    cards.filter(has=page.get_by_text("Entrega de equipos de protección personal", exact=True)).get_by_role("checkbox").check()
    expect(proceed).to_be_enabled()
    proceed.click()
    expect(studio(page).get_by_role("heading", name="Seleccionar trabajador", exact=True)).to_be_visible()


def prepare_company_pts(page, role, activities):
    studio(page).get_by_role("button", name=re.compile("^PTS")).click()
    batch = studio(page).locator(".jx-batch-workspace")
    batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^PTS$")).get_by_role("checkbox").check()
    batch.get_by_role("combobox", name="Cargo PTS").select_option(role)
    for activity in activities:
        batch.get_by_role("textbox", name="Actividad PTS").fill(activity)
        batch.locator(".jx-pts-config").get_by_role("button", name="Agregar", exact=True).click()
    batch.get_by_role("button", name="Preparar documentos").click()
    expect(batch.locator(".jx-batch-status > div")).to_have_count(len(activities), timeout=60000)
    return batch


def new_company(page, site, company, company_rut):
    if studio(page).locator(".jx-company-context").count():
        studio(page).get_by_role("button", name="Cambiar contratista", exact=True).click()
    studio(page).get_by_role("button", name=re.compile("^Nuevo contratista")).click()
    studio(page).get_by_label("Obra",exact=True).select_option(site)
    studio(page).get_by_label("Razón social",exact=True).fill(company)
    studio(page).get_by_label("RUT de la empresa",exact=True).fill(company_rut)
    studio(page).get_by_role("button",name="Continuar",exact=True).click()
    expect(studio(page).locator(".jx-company-context")).to_contain_text(company)
    studio(page).get_by_role("button", name="Edición avanzada").click()


def close_pdf(page):
    studio(page).get_by_role("button",name="Cerrar visor",exact=True).click()
    expect(studio(page).locator(".jx-pdf-dialog")).to_have_count(0)


def person_button(page, dossier):
    return page.locator(".js-roster-option").filter(has_text=dossier["name"]).get_by_role("radio")


def prepare_person(page, dossier):
    person_button(page, dossier).check()
    # EPP uses the worker's existing cargo (editable text), not the IRL/PTS catalogue.
    expect(studio(page).get_by_role("textbox", name="Cargo", exact=True)).to_have_value(dossier["role"])
    return studio(page).get_by_role("button", name="Preparar documentos", exact=True)


def open_person(page, dossier):
    prepare_person(page, dossier).click()
    expect(page.locator(".js-editor")).to_be_visible(timeout=15000)


def open_studio(page, base):
    page.goto(base + "/proyecto-javiera", wait_until="domcontentloaded")
    expect(page.locator(".js-studio")).to_be_visible()
    expect(studio(page).get_by_role("heading", name="Generar documentos", exact=True)).to_be_visible()


def draft_row(page, marker):
    return page.locator(".js-side-list button").filter(has_text=marker)


def field(page, key):
    return page.locator('[id="studio-' + key + '"]')


def saved(page, draft_id):
    with page.expect_response(lambda r: r.request.method == "PUT" and
                              urlparse(r.url).path.endswith("/studio/drafts/" + draft_id)) as response:
        studio(page).get_by_role("button", name="Guardar", exact=True).click()
    assert response.value.status == 200, response.value.text()[:1000]
    result = response.value.json()
    expect(studio(page).get_by_role("button", name="Guardar", exact=True)).to_be_disabled()
    return result


def assert_worker(page, name, expected_rut):
    studio(page).get_by_label("Ver todos los datos").check()
    expect(field(page, "worker.name")).to_have_value(name)
    # Legacy formats may insert dots; identity is the number and verifier.
    canonical = lambda x: re.sub(r"[^0-9K]", "", x.upper())
    assert canonical(field(page, "worker.rut").input_value()) == canonical(expected_rut)


def test_dossier_race(page, context, base, a, b, draft_a, activity):
    """Hold A GET. Selecting B must be impossible, or A's late response must not render for B."""
    marker = draft_a["content"]["values"]["extra.activity"]
    target = re.compile(re.escape(API_PREFIX + a["path"]) + r"(?:\?.*)?$")
    held = []

    def intercept(route):
        if route.request.method == "GET":
            held.append(route)
        else:
            route.continue_()

    page.route(target, intercept)
    try:
        open_button = prepare_person(page, a)
        with page.expect_request(lambda r: r.method == "GET" and urlparse(r.url).path == API_PREFIX + a["path"]):
            open_button.click()
        expect(studio(page).get_by_text("Preparando documentos", exact=True)).to_be_visible()
        # The route callback is dispatched by Playwright's event loop.
        # A short bounded poll only waits for the deliberate intercepted request.
        for _ in range(20):
            if held:
                break
            page.wait_for_timeout(25)
        assert len(held) == 1, "Could not hold the exact dossier A GET; the race was not exercised"
        # The roster is unmounted while loading, so another identity cannot be chosen.
        expect(person_button(page, b)).to_have_count(0)
        expect(studio(page).get_by_role("button", name="Preparar documentos", exact=True)).to_have_count(0)
        with page.expect_response(lambda r: r.request.method == "GET" and
                                  urlparse(r.url).path == API_PREFIX + a["path"]) as response:
            held.pop().continue_()
        assert response.value.status == 200
        expect(page.locator(".js-editor")).to_be_visible(timeout=15000)
        expect(page.locator(".js-context strong")).to_have_text(a["name"])
        studio(page).get_by_text(re.compile("^Borradores anteriores")).click()
        studio(page).get_by_role("button", name=re.compile(re.escape(marker))).click()
        assert_worker(page, a["name"], a["rut"])
        assert call(context, base, b["path"]) == [], "Opening A must not write to B"
        studio(page).get_by_role("button", name="Volver a documentos", exact=True).click()
        select_documents(page, activity, b)
        open_person(page, b)
        expect(studio(page).get_by_text(marker, exact=False)).to_have_count(0)
        expect(page.locator(".js-context strong")).to_have_text(b["name"])
    finally:
        for route in held:
            route.abort()
        page.unroute(target, intercept)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:18612")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    parsed = urlparse(args.url)
    if parsed.hostname not in ("127.0.0.1", "localhost") or parsed.scheme not in ("http", "https"):
        raise SystemExit("Solo QA aislado local, nunca sobre datos reales.")
    base = args.url.rstrip("/")
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"name": "JAVIERA Studio regression", "source_commit": os.getenv("GITHUB_SHA", "local"),
              "at": datetime.now(timezone.utc).isoformat(), "status": "FAIL", "scenarios": {},
              "console_errors": [], "server_errors": []}
    checks = report["scenarios"]
    with sync_playwright() as pw:
        # Use Chromium's full headless browser so the PDF opens in a tab.
        browser = pw.chromium.launch(headless=True, channel="chromium",
            executable_path=os.getenv("GALANT_QA_BROWSER_EXECUTABLE") or None)
        context = browser.new_context(viewport={"width": 1440, "height": 940}, reduced_motion="reduce")
        page = context.new_page()
        page.on("pageerror", lambda error: report["console_errors"].append(str(error)))
        page.on("response", lambda response: report["server_errors"].append({
            "status": response.status, "path": urlparse(response.url).path,
        }) if response.status >= 500 else None)
        try:
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_label("Correo electrónico", exact=True).fill(os.environ["GALANT_JAVIERA_QA_EMAIL"])
            page.get_by_label("Contraseña", exact=True).fill(os.environ["GALANT_JAVIERA_QA_PASSWORD"])
            page.get_by_role("button", name="Ingresar a GALANT").click()
            expect(page.get_by_role("button", name="Menú de usuario")).to_be_visible(timeout=15000)
            checks["login"] = "PASS"
            suffix = uuid4().hex[:8]
            a, b, role, draft_a, rep_rut = seed(context, base, suffix)
            activity_corte, activity_moldaje = "Corte QA " + suffix, "Moldaje QA " + suffix

            # Save an isolated role/activity reusable design twice. Existing
            # drafts/formats are never modified by this unique QA scope.
            format_path = STUDIO + "/formats/pts"
            query = "?" + urlencode({"role": role, "activity": activity_corte})
            layout = call(context, base, format_path + query)["content"]
            layout["title"] = "PTS Corte QA " + suffix
            layout["extra_fields"] = [{"key": "custom.herramienta", "label": "Herramienta QA",
                                       "type": "text", "required": True}]
            # Keep the QA design structurally complete so the invalid-RUT test
            # cannot pass merely because unrelated blank blocks are red.
            for index, block in enumerate(layout["blocks"]):
                assert block["kind"] == "text", "Unexpected layout seed block kind"
                block["text"] = f"Apartado sintético de prueba {index + 1}; no acredita medidas reales."
            payload = {"role": role, "activity": activity_corte, "expected_revision": 0, "content": layout}
            version1 = call(context, base, format_path, "PUT", payload)
            assert version1["revision"] == 1
            old_payload = deepcopy(payload)
            layout["title"] = "PTS Corte QA revisión 2 " + suffix
            payload["expected_revision"] = 1
            version2 = call(context, base, format_path, "PUT", payload)
            assert version2["revision"] == 2
            call(context, base, format_path, "PUT", old_payload, status=409)
            assert call(context, base, format_path + query)["content"]["title"] == layout["title"]
            checks["format_revision_and_conflict"] = "PASS"

            open_studio(page, base)
            expect(studio(page).get_by_text("Historial de emisiones", exact=True)).to_be_visible()
            expect(page.get_by_text("Abrir nuevo centro de edición", exact=True)).to_have_count(0)
            call(context, base, STUDIO + "/export", status=404)
            checks["native_home_and_retired_export"] = "PASS"
            select_documents(page, activity_corte, a)
            checks["guided_document_selection"] = "PASS"
            test_dossier_race(page, context, base, a, b, draft_a, activity_corte)
            a_records = call(context, base, a["path"])
            checks["wrong_person_late_response_guard"] = "PASS"

            # A/B remain worker-specific; PTS creation is a separate company workflow.
            records_b = call(context, base, b["path"])
            assert {d["code"] for d in records_b} == {"ppe_delivery"}
            studio(page).get_by_role("button", name="Volver a documentos", exact=True).click()
            company_batch = prepare_company_pts(page, role, [activity_corte, activity_moldaje])
            # Resolve the company dossier without a person, never from the selected worker.
            company_id=b["company_id"]
            company_dossier=call(context,base,LEGACY+"/dossiers/lookup?"+urlencode({
                "site_id":b["site"],"company_id":company_id}))["dossier"]
            assert not company_dossier["person_name"]
            company_path=STUDIO+"/dossiers/"+company_dossier["id"]+"/drafts"
            records=call(context,base,company_path)
            assert len(records)==2 and all(d["code"]=="pts" for d in records)
            corte=next(d for d in records if d["content"]["values"]["extra.activity"]==activity_corte)
            moldaje=next(d for d in records if d["content"]["values"]["extra.activity"]==activity_moldaje)
            assert corte["content"]["title"] == layout["title"]
            assert corte["provenance"]["format"]["revision"] == 2
            assert moldaje["content"]["title"] != corte["content"]["title"]
            assert all(not d["content"]["values"].get("worker.name") for d in records)
            company_batch.locator(".jx-batch-status > div").filter(has_text=activity_corte).get_by_role("button",name="Corregir").click()
            expect(page.locator(".js-context strong")).to_have_text("Expediente de empresa")
            page.locator(".jx-editor-options").filter(has_text="Autoguardar").locator("summary").click()
            studio(page).get_by_label("Autoguardar").uncheck()
            studio(page).get_by_label("Ver todos los datos").check()
            expect(field(page, "role")).to_have_value(role)
            expect(field(page, "extra.activity")).to_have_value(activity_corte)
            assert field(page, "worker.name").count() == 0
            assert field(page, "contract.salary").count() == 0
            assert field(page, "event.induction_topics").count() == 0
            expect(field(page, "custom.herramienta")).to_be_visible()
            checks["company_pts_role_activity_format_and_worker_isolation"] = "PASS"

            # Required pending field is visible in red/control list and focuses the actual editor.
            control = page.locator(".js-control")
            required = control.get_by_role("button", name="Herramienta QA", exact=False)
            expect(required).to_be_visible()
            required.click()
            expect(field(page, "custom.herramienta")).to_be_focused()
            field(page, "custom.herramienta").fill("Herramienta sintética " + suffix)
            date_today=datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
            field(page, "event.date").fill(date_today)
            field(page, "extra.representative_name").fill("Representante QA")
            field(page, "extra.representative_rut").fill(rep_rut)
            for key, value in {
                "event.pts_code": "PTS-QA",
                "event.pts_version": "1",
                "event.technical_owner": "Responsable técnico de prueba",
                "event.work_front": "Frente de prueba",
                "event.risk_matrix": "MIPER sintética rev. 2",
                "event.control_references": "Permisos, planos y controles sintéticos",
                "event.emergency_plan": "Plan QA · Ruta A · Zona segura B",
                "event.pts_scope": "Solo corte de madera en el banco del taller. Excluye montaje y trabajo en altura.",
                "event.stop_conditions": "Detener si cambia el frente. La jefatura verifica la reanudación.",
                "event.work_closeout": "La supervisión registra el cierre del frente.",
            }.items():
                field(page, key).fill(value)
            corte = saved(page, corte["id"])
            assert corte["revision"] == 2
            assert not corte["status"]["missing_fields"], corte["status"]
            assert not corte["status"]["errors"], corte["status"]
            assert not corte["status"]["missing_blocks"], corte["status"]
            expect(control.locator(".js-count.green")).to_be_visible()
            checks["required_fields_focus_and_save"] = "PASS"

            # Scoped preventive fields are locked in the UI, and a forged API
            # mutation cannot silently relabel a saved scoped template.
            expect(field(page, "role")).to_have_attribute("readonly", "")
            expect(field(page, "extra.activity")).to_have_attribute("readonly", "")
            for key, wrong in (("role", role + " CAMBIADO"), ("extra.activity", activity_corte + " CAMBIADA")):
                changed = deepcopy(corte["content"])
                changed["values"][key] = wrong
                call(context, base, STUDIO + "/drafts/" + corte["id"], "PUT",
                     {"expected_revision": corte["revision"], "content": changed}, status=409)
            current = next(d for d in call(context, base, company_path) if d["id"] == corte["id"])
            assert current["revision"] == corte["revision"] and current["content"] == corte["content"]
            assert current["provenance"] == corte["provenance"]
            checks["role_activity_scope_locks_browser_and_api"] = "PASS"

            # A malformed nonempty value is not a complete/green state, even
            # before saving; save can retain a draft but never declare validation.
            expect(field(page, "worker.rut")).to_have_count(0)
            changed = deepcopy(corte["content"])
            changed["values"]["worker.rut"] = "RUT-INVALIDO"
            call(context, base, STUDIO + "/drafts/" + corte["id"], "PUT",
                 {"expected_revision": corte["revision"], "content": changed}, status=422)
            field(page, "extra.principal_rut").fill("RUT-INVALIDO")
            expect(control.locator(".js-count.green")).to_have_count(0)
            corte = saved(page, corte["id"])
            assert any(e.startswith("extra.principal_rut:") for e in corte["status"]["errors"]), corte["status"]
            expect(field(page, "extra.principal_rut")).to_have_attribute("aria-invalid", "true")
            expect(page.locator(".js-fields").get_by_text(re.compile("RUT inválido"))).to_be_visible()
            expect(control.locator(".js-count.green")).to_have_count(0)
            field(page, "extra.principal_rut").fill("")
            corte = saved(page, corte["id"])
            assert not corte["status"]["errors"]
            checks["invalid_nonempty_value_never_false_green"] = "PASS"

            # The two company activities remain separate without worker associations.
            assert call(context, base, a["path"]) == a_records
            assert call(context, base, b["path"]) == records_b
            assert len(call(context,base,company_path)) == 2
            checks["multiple_pts_distinct_activity_and_worker_isolation"] = "PASS"

            # Browser reload must recover the saved revision; verify with stable
            # UI field values and API revision rather than client cache alone.
            open_studio(page, base)
            select_company(page,b)
            company_batch=prepare_company_pts(page,role,[activity_corte,activity_moldaje])
            company_batch.locator(".jx-batch-status > div").filter(has_text=activity_corte).get_by_role("button",name=re.compile("^(Ver|Corregir)$")).click()
            expect(page.locator(".js-context strong")).to_have_text("Expediente de empresa")
            studio(page).get_by_label("Ver todos los datos").check()
            expect(field(page, "custom.herramienta")).to_have_value("Herramienta sintética " + suffix)
            expect(field(page, "event.date")).to_have_value(date_today)
            after = next(d for d in call(context, base, company_path) if d["id"] == corte["id"])
            assert after["revision"] == corte["revision"] and after["content"] == corte["content"]
            checks["saved_draft_recovered_after_reload"] = "PASS"
            page.screenshot(path=str(args.output / "studio-pts-recuperado.png"), full_page=True)
            # The editor preview must pin the current saved revision and return
            # real PDF bytes (not HTML), with no-store headers. A stale revision
            # must be rejected rather than previewing silently changed content.
            with page.expect_response(lambda r: r.request.method == "GET" and
                                      urlparse(r.url).path.endswith("/studio/drafts/" + corte["id"] + "/pdf")) as preview:
                studio(page).get_by_role("button", name="Vista previa", exact=True).click()
            assert preview.value.status == 200
            assert "application/pdf" in preview.value.headers.get("content-type", "")
            assert "no-store" in preview.value.headers.get("cache-control", "")
            assert urlparse(preview.value.url).query == urlencode({"expected_revision": corte["revision"]})
            viewer = studio(page).locator(".jx-pdf-dialog[open]")
            expect(viewer).to_be_visible()
            expect(viewer.locator(".jx-page-host canvas")).to_be_visible(timeout=20000)
            download = viewer.get_by_role("link",name="Descargar",exact=True)
            assert page.evaluate("""async url => (await (await fetch(url)).blob()).slice(0,4).text()""",
                                 download.get_attribute("href")) == "%PDF"
            viewer.get_by_role("button",name="Acercar",exact=True).click()
            expect(viewer.locator(".jx-page-host canvas")).to_be_visible()
            close_pdf(page)
            expect(studio(page).get_by_role("button", name="Vista previa", exact=True)).to_be_enabled(timeout=15000)
            call(context, base, STUDIO + "/drafts/" + corte["id"] + "/pdf?expected_revision=" +
                 str(corte["revision"] - 1), status=409)
            checks["preview_pins_revision_and_returns_real_pdf"] = "PASS"


            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.locator(".js-work")).to_be_visible()
            page.screenshot(path=str(args.output / "studio-mobile.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 940})
            studio(page).get_by_role("button", name="Volver al lote", exact=True).click()
            # The old induction is no longer a worker document. The new
            # company-only wizard must return the fixed PDF with only eight inputs.
            site = next(s for s in call(context, base, "/ops/sites") if s["name"] == "Brisas de Junquillar")
            studio(page).get_by_role("button",name="Cambiar contratista",exact=True).click()
            studio(page).get_by_role("button", name="Configurar formatos y matrices", exact=True).click()
            studio(page).get_by_role("button",name="Diseño de formatos",exact=True).click()
            studio(page).get_by_text("Configuración de obra",exact=True).click()
            studio(page).get_by_label("Obra disponible", exact=True).select_option(site["id"])
            address = "Calle QA " + suffix + ", Comuna de prueba"
            studio(page).get_by_label("Dirección exacta (incluye comuna)", exact=True).fill(address)
            studio(page).get_by_label("Razón social del mandante", exact=True).fill("Constructora Pehuenche Limitada")
            studio(page).get_by_label("RUT del mandante", exact=True).fill(rep_rut)
            with page.expect_response(lambda r: r.request.method=="PUT" and
                                      urlparse(r.url).path.endswith("/contractor-induction/worksites/"+site["id"])) as configured:
                studio(page).get_by_role("button", name="Guardar datos de obra", exact=True).click()
            assert configured.value.status == 200, configured.value.text()[:1000]
            expect(studio(page).get_by_text("Datos de obra guardados.",exact=True)).to_be_visible()
            checks["worksite_document_defaults_configuration"] = "PASS"
            # Create a future worksite directly from global configuration and
            # verify it is the same canonical worksite in both generators.
            future_name = "QA OBRA FUTURA " + suffix
            future_address = "Calle futura " + suffix + ", Comuna de prueba"
            studio(page).get_by_role("button",name="Agregar obra",exact=True).click()
            studio(page).get_by_label("Nombre de la obra",exact=True).fill(future_name)
            studio(page).get_by_label("Dirección exacta (incluye comuna)",exact=True).fill(future_address)
            studio(page).get_by_label("Razón social del mandante",exact=True).fill("Constructora Pehuenche Limitada")
            studio(page).get_by_label("RUT del mandante",exact=True).fill(rep_rut)
            with page.expect_response(lambda r:r.request.method=="POST" and
                                      urlparse(r.url).path.endswith("/contractor-induction/worksites")) as new_site:
                studio(page).get_by_role("button",name="Crear obra",exact=True).click()
            assert new_site.value.status == 201,new_site.value.text()[:1000]
            future_id=new_site.value.json()["id"]
            expect(studio(page).get_by_text("Obra creada y disponible para todos los documentos.",exact=True)).to_be_visible()
            assert any(s["id"]==future_id for s in call(context,base,"/ops/sites"))
            assert call(context,base,LEGACY+"/sources?site_id="+future_id)["site_context"]["site_address"]==future_address
            checks["new_canonical_worksite_reused"] = "PASS"
            pending_site=call(context,base,STUDIO+"/contractor-induction/worksites","POST",
                              {"name":"QA OBRA PENDIENTE "+suffix,"address":"","principal_company":"","principal_rut":""},status=201)
            studio(page).get_by_role("button", name="Volver a documentos", exact=True).click()
            new_company(page, future_id, "QA Empresa "+suffix, rut(76000000 + int(suffix, 16) % 999999))
            studio(page).get_by_role("button", name=re.compile("^Inducción de empresa contratista")).click()
            expect(studio(page).locator(".js-induction-site-summary")).to_contain_text(future_address)
            studio(page).get_by_role("button",name="Volver",exact=True).click()
            new_company(page, pending_site["id"], "QA Empresa "+suffix, rut(76000000 + int(suffix, 16) % 999999))
            studio(page).get_by_role("button", name=re.compile("^Inducción de empresa contratista")).click()
            inline_address=studio(page).get_by_label("Dirección exacta (incluye comuna)",exact=True)
            expect(inline_address).to_be_visible()
            expect(studio(page).get_by_label("Fecha real de inicio en la obra",exact=True)).to_have_value(
                datetime.now(ZoneInfo("America/Santiago")).strftime("%d/%m/%Y"))
            pending_button=studio(page).get_by_role("button",name="Completar datos",exact=True)
            expect(pending_button).to_be_enabled()
            pending_button.click()
            expect(inline_address).to_be_focused()
            expect(studio(page).locator(".js-induction .js-form-label.invalid")).to_have_count(0)
            page.set_viewport_size({"width": 390, "height": 844})
            expect(inline_address).to_be_visible()
            assert studio(page).locator(".js-induction").evaluate(
                "(el) => el.scrollWidth <= el.clientWidth + 1")
            page.screenshot(path=str(args.output / "studio-induccion-movil-pendiente.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 940})
            checks["induction_mobile_pending_layout"] = "PASS"
            integrated_address="Calle prueba integrada "+suffix+", Comuna de prueba"
            inline_address.fill(integrated_address)
            studio(page).get_by_label("Mandante",exact=True).fill("Constructora Pehuenche Limitada")
            studio(page).get_by_label("RUT del mandante (opcional)",exact=True).fill(rep_rut)
            company_inputs = {
                "Razón social": "QA Empresa " + suffix,
                "RUT empresa": rut(76000000 + int(suffix, 16) % 999999),
                "Nombre del representante legal": "Representante QA",
                "RUT del representante legal": rep_rut,
                "Dirección de la empresa": "Dirección QA 123",
                "Correo electrónico": "qa@example.cl",
                "Teléfono": "+56 9 1234 5678",
                "Especialidad": "Carpintería",
            }
            for label,value in company_inputs.items():
                if label not in ("Razón social","RUT empresa"):
                    studio(page).get_by_label(label,exact=True).fill(value)
            studio(page).get_by_label("Representante especial designado",exact=True).select_option("same")
            with page.expect_response(lambda r:r.request.method=="PUT" and
                                      urlparse(r.url).path.endswith("/contractor-induction/worksites/"+pending_site["id"])) as inline_saved, \
                 page.expect_response(lambda r:r.request.method=="POST" and
                                      urlparse(r.url).path.endswith("/contractor-induction/pdf")) as integrated:
                studio(page).get_by_role("button",name="Guardar obra y generar inducción",exact=True).click()
            assert inline_saved.value.status==200,inline_saved.value.text()[:1000]
            assert integrated.value.status==200,integrated.value.text()[:1000]
            expect(studio(page).locator(".js-induction-site-summary")).to_contain_text(integrated_address)
            expect(studio(page).get_by_role("link",name="Descargar",exact=True)).to_be_visible()
            integrated_pdf=integrated.value.body()
            (args.output/"studio-induccion-obra-pendiente.pdf").write_bytes(integrated_pdf)
            with fitz.open(stream=integrated_pdf,filetype="pdf") as induction:
                assert len(induction)==13
                assert integrated_address in induction[0].get_text()
                assert datetime.now(ZoneInfo("America/Santiago")).strftime("%d-%m-%Y") in induction[0].get_text()
            checks["induction_inline_worksite_today_and_pending"] = "PASS"
            checks["induction_save_and_generate_from_unconfigured_worksite"] = "PASS"
            close_pdf(page)
            studio(page).get_by_role("button",name="Volver",exact=True).click()
            select_company(page,a)
            studio(page).get_by_role("button",name=re.compile("^Inducción de empresa contratista")).click()
            expect(studio(page).locator(".js-induction-site-summary")).to_contain_text(address)
            expect(studio(page).get_by_role("button",name="Ver todos los datos",exact=True)).to_be_visible()
            expect(studio(page).get_by_label("Razón social",exact=True)).to_have_count(0)
            expect(studio(page).get_by_label("RUT empresa",exact=True)).to_have_count(0)
            studio(page).get_by_role("button",name="Ver todos los datos",exact=True).click()
            expect(studio(page).get_by_label("Razón social",exact=True)).to_have_value(a["company"])
            studio(page).get_by_role("button",name="Volver",exact=True).click()
            new_company(page,site["id"],company_inputs["Razón social"],company_inputs["RUT empresa"])
            studio(page).get_by_role("button",name=re.compile("^Inducción de empresa contratista")).click()
            expect(studio(page).get_by_label("Fecha real de inicio en la obra",exact=True)).to_have_value(
                datetime.now(ZoneInfo("America/Santiago")).strftime("%d/%m/%Y"))
            for label,value in company_inputs.items():
                if label not in ("Razón social","RUT empresa"):
                    studio(page).get_by_label(label,exact=True).fill(value)
            date_input=studio(page).get_by_label("Fecha real de inicio en la obra",exact=True)
            studio(page).get_by_label("Representante especial designado",exact=True).select_option("same")
            date_input.fill("31/02/2026")
            studio(page).get_by_role("button",name="Completar datos",exact=True).click()
            expect(date_input).to_be_focused()
            expect(date_input).to_have_attribute("aria-invalid","true")
            date_input.fill("01/10/2026")
            expect(date_input).not_to_have_attribute("aria-invalid","true")
            checks["induction_invalid_calendar_date_focus_and_correction"] = "PASS"
            with page.expect_response(lambda r: r.request.method == "POST" and
                                      urlparse(r.url).path.endswith("/contractor-induction/pdf")) as generated:
                studio(page).get_by_role("button", name="Generar inducción", exact=True).click()
            assert generated.value.status == 200, generated.value.text()[:1000]
            assert generated.value.headers.get("content-type","").startswith("application/pdf")
            # Retain the actual generated artifact and verify the browser's
            # download is the same binary validated by the HTTP regression.
            pdf_bytes = generated.value.body()
            (args.output / "studio-induccion-2026.pdf").write_bytes(pdf_bytes)
            current_date=datetime.now(ZoneInfo("America/Santiago")).strftime("%d-%m-%Y")
            with fitz.open(stream=pdf_bytes,filetype="pdf") as induction:
                assert len(induction)==13
                assert address in induction[0].get_text()
                assert "01-10-2026" in induction[0].get_text()
                assert "REPRESENTANTE LEGAL" in induction[1].get_text()
                for i in (2,4,5,6,7,8,9,10,11):
                    assert current_date in induction[i].get_text(),i+1
                for i in range(6,11):
                    assert all(value in induction[i].get_text() for value in ("Representante QA",rep_rut,"Carpintería"))
                    assert [w.field_name for w in induction[i].widgets()]==[f"pts_{i-5:02d}_procedimiento_manual"]
                assert "Representante QA" in induction[12].get_text()
                assert all(w.field_name.endswith("_manual") for w in induction[11].widgets())
            checks["native_induction_content_all_13_pages"] = "PASS"

            download = studio(page).get_by_role("link", name="Descargar")
            expect(download).to_be_visible()
            expect(studio(page).locator(".jx-pdf-dialog[open] .jx-page-host canvas")).to_be_visible(timeout=20000)
            assert page.evaluate("""async url => (await (await fetch(url)).blob()).slice(0,4).text()""",
                                 download.get_attribute("href")) == "%PDF"
            downloaded_sha = page.evaluate("""async url => {
              const bytes = await (await fetch(url)).arrayBuffer();
              const digest = await crypto.subtle.digest("SHA-256", bytes);
              return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2,"0")).join("");
            }""", download.get_attribute("href"))
            assert downloaded_sha == hashlib.sha256(pdf_bytes).hexdigest()
            page.screenshot(path=str(args.output / "studio-induccion-2026.png"), full_page=True)
            checks["contractor_induction_master_eight_fields_pdf"] = "PASS"
            long_company="CONSTRUCTORA SERVICIOS INTEGRALES DE INGENIERÍA Y MONTAJES INDUSTRIALES DEL SUR LIMITADA"
            long_rep="MARÍA DEL CARMEN DE LOS ÁNGELES GONZÁLEZ FERNÁNDEZ"
            long_specialty="INSTALACIONES ELÉCTRICAS Y SISTEMAS DE BAJA TENSIÓN"
            close_pdf(page)
            studio(page).get_by_role("button",name="Volver",exact=True).click()
            new_company(page,site["id"],long_company,company_inputs["RUT empresa"])
            studio(page).get_by_role("button",name=re.compile("^Inducción de empresa contratista")).click()
            for label,value in company_inputs.items():
                if label not in ("Razón social","RUT empresa","Nombre del representante legal","Especialidad"):
                    studio(page).get_by_label(label,exact=True).fill(value)
            studio(page).get_by_label("Nombre del representante legal",exact=True).fill(long_rep)
            studio(page).get_by_label("Especialidad",exact=True).fill(long_specialty)
            studio(page).get_by_label("Representante especial designado",exact=True).select_option("same")
            studio(page).get_by_label("Fecha real de inicio en la obra",exact=True).fill("")
            with page.expect_response(lambda r:r.request.method=="POST" and
                                      urlparse(r.url).path.endswith("/contractor-induction/pdf")) as generated_long:
                studio(page).get_by_role("button",name="Generar inducción",exact=True).click()
            assert generated_long.value.status==200,generated_long.value.text()[:1000]
            long_bytes=generated_long.value.body()
            (args.output/"studio-induccion-2026-extensa.pdf").write_bytes(long_bytes)
            compact=lambda s:"".join(s.split())
            with fitz.open(stream=long_bytes,filetype="pdf") as induction:
                assert len(induction)==13
                for i in range(13):
                    assert compact(long_rep) in compact(induction[i].get_text()),i+1
                for i in (0,1,2,3,5):
                    assert compact(long_company) in compact(induction[i].get_text()),i+1
                for i in range(6,11):
                    assert compact(long_specialty) in compact(induction[i].get_text()),i+1
                assert not next(w.field_value for w in induction[0].widgets() if w.field_name=="contrato_fecha_inicio")
                for i,p in enumerate(induction):
                    p.get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(args.output/f"studio-induccion-extensa-{i+1:02d}.png")
            download=studio(page).get_by_role("link",name="Descargar")
            expect(download).to_be_visible()
            with page.expect_download() as actual:
                download.click()
            assert actual.value.suggested_filename.startswith("Inducción de empresa contratista - ")
            assert "CONSTRUCTORA SERVICIOS" in actual.value.suggested_filename
            actual.value.save_as(args.output/"studio-induccion-2026-descarga.pdf")
            assert (args.output/"studio-induccion-2026-descarga.pdf").read_bytes()==long_bytes
            checks["native_induction_long_values_download"] = "PASS"
            expect(studio(page).get_by_role("button",name="Generar reglamento completo")).to_have_count(0)
            close_pdf(page)
            studio(page).get_by_role("button",name="Volver",exact=True).click()
            studio(page).get_by_role("button",name=re.compile("^Reglamento interno de empresa")).click()
            expect(studio(page).get_by_role("heading",name="Reglamento interno de empresa",exact=True)).to_be_visible()
            button=studio(page).get_by_role("button",name="Generar reglamento completo")
            expect(button).to_be_disabled()
            for label,value in {
                "Razón social":long_company,
                "RUT empresa":company_inputs["RUT empresa"],
                "Especialidad":long_specialty,
                "Dirección de la empresa":company_inputs["Dirección de la empresa"],
                "Correo electrónico":company_inputs["Correo electrónico"],
                "Organismo administrador Ley 16.744":"Organismo QA",
                "Persona designada para prevención y recepción de denuncias":"Persona designada QA",
            }.items():
                if label not in ("Razón social","RUT empresa"):
                    studio(page).get_by_label(label,exact=True).fill(value)
            studio(page).get_by_label(re.compile("Confirmo que la empresa tiene menos de diez")).check()
            expect(button).to_be_disabled()
            studio(page).get_by_label("Otras medidas de prevención del acoso y violencia").fill("Canal confidencial QA")
            with page.expect_response(lambda r:r.request.method=="POST" and
                                      urlparse(r.url).path.endswith("/contractor-induction/regulation/pdf")) as regulation:
                button.click()
            assert regulation.value.status==200,regulation.value.text()[:1000]
            regulation_bytes=regulation.value.body()
            with fitz.open(stream=regulation_bytes,filetype="pdf") as rules:
                assert len(rules)==109
                assert all(compact(long_company) in compact(p.get_text()) for p in rules)
                assert "Organismo QA" in rules[0].get_text()
                assert rules[71].get_text().count("Persona designada QA")==2
                assert all(abs(p.rect.width-595.28)<1 and abs(p.rect.height-841.89)<1 for p in rules)
                assert "Canal confidencial QA" in rules[74].get_text()
                assert "Especificar aquí" not in rules[74].get_text()
                rules[0].get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(args.output/"studio-reglamento-portada.png")
            with page.expect_download() as rules_download:
                studio(page).get_by_role("link",name="Descargar").click()
            assert rules_download.value.suggested_filename.startswith("Reglamento interno - ")
            rules_download.value.save_as(args.output/"studio-reglamento-interno.pdf")
            assert (args.output/"studio-reglamento-interno.pdf").read_bytes()==regulation_bytes
            checks["contractor_regulation_complete_109_pages_download"]="PASS"
            close_pdf(page)
            studio(page).locator("section").get_by_role("button", name="Volver", exact=True).click()
            site = next(s for s in call(context, base, "/ops/sites") if s["name"] == "Brisas de Junquillar")
            site_param = "?site_id=" + site["id"]
            before_contractors = call(context, base, "/ops/contractors" + site_param)
            before_workers = call(context, base, "/ops/workers" + site_param)
            new_company(page,site["id"],"QA STUDIO WIZARD EMPRESA "+suffix,rut(77000000 + int(suffix, 16) % 999999))
            select_documents(page, activity_corte, new=True)
            wizard_name = "QA STUDIO WIZARD PERSONA " + suffix
            studio(page).get_by_label("Nombre completo", exact=True).fill(wizard_name)
            studio(page).get_by_label("RUT trabajador", exact=True).fill(rut(21000000 + int(suffix, 16) % 999999))
            studio(page).get_by_role("textbox", name="Cargo", exact=True).fill(role)
            expect(studio(page).get_by_role("textbox", name="Cargo", exact=True)).to_have_value(role)
            with page.expect_response(lambda r: r.request.method == "POST" and
                                      urlparse(r.url).path == API_PREFIX + LEGACY + "/dossiers") as created:
                studio(page).get_by_role("button", name="Preparar documentos", exact=True).click()
            assert created.value.status == 200, created.value.text()[:1000]
            expect(page.locator(".js-context").get_by_text(wizard_name, exact=True)).to_be_visible(timeout=15000)
            expect(studio(page).get_by_role("button",name="Preparar reglamento",exact=True)).to_have_count(0)
            rec = created.value.json()
            assert rec["person_name"] == wizard_name
            # All prepared formats use the selected worksite's saved profile.
            prepared = call(context,base,STUDIO+"/dossiers/"+rec["id"]+"/drafts")
            assert prepared
            for d in prepared:
                values=d["content"]["values"]
                assert values["site.name"]==site["name"]
                assert values["extra.principal_company"]=="Constructora Pehuenche Limitada"
                if "extra.site_address" in values:
                    assert values["extra.site_address"]==address
            assert rec["shared"]["role"] == role
            assert call(context, base, "/ops/contractors" + site_param) == before_contractors
            assert call(context, base, "/ops/workers" + site_param) == before_workers
            checks["actual_new_documentary_wizard_no_operational_writes"] = "PASS"
            # Discard only private drafts / documentary intake, never the roster.
            page.once("dialog",lambda dialog:dialog.accept())
            page.locator(".jx-editor-options").filter(has_text="Eliminar borrador").locator("summary").click()
            with page.expect_response(lambda r:r.request.method=="DELETE" and "/studio/drafts/" in r.url) as removed:
                studio(page).get_by_role("button",name="Eliminar borrador",exact=True).click()
            assert removed.value.status==200,removed.value.text()
            expect(studio(page).get_by_role("button",name="Eliminar ingreso",exact=True)).to_be_enabled()
            page.once("dialog",lambda dialog:dialog.accept())
            with page.expect_response(lambda r:r.request.method=="DELETE" and "/studio/dossiers/" in r.url) as removed_intake:
                studio(page).get_by_role("button",name="Eliminar ingreso",exact=True).click()
            assert removed_intake.value.status==200,removed_intake.value.text()
            expect(studio(page).get_by_role("heading",name="Generar documentos",exact=True)).to_be_visible()
            call(context,base,LEGACY+"/dossiers/"+rec["id"],status=404)
            people=call(context,base,LEGACY+"/sources?site_id="+site["id"]+"&company_id="+rec["company_id"])["people"]
            assert not any(person["id"]==rec["person_id"] for person in people)
            assert call(context,base,"/ops/workers"+site_param)==before_workers
            checks["delete_unissued_draft_and_local_intake_without_operational_writes"]="PASS"

            # Prepare the one-time configuration for a synthetic company/site/role.
            role_irl="CARPINTERO"
            initial_person=call(context,base,LEGACY+"/people","POST",{
                "company_id":rec["company_id"],"origin":"new","name":"QA CONFIG "+suffix,
                "rut":rut(22000000+int(suffix,16)%999999)})
            initial_dossier=call(context,base,LEGACY+"/dossiers","POST",{
                "site_id":site["id"],"company_id":rec["company_id"],"person_id":initial_person["id"],
                "relationship":"contractor","selected_codes":["irl"],"shared":{"role":role_irl},"document_data":{}})
            initial_irl=call(context,base,STUDIO+"/dossiers/"+initial_dossier["id"]+"/drafts","POST",{"code":"irl","guided":True})
            auto=initial_irl["content"]["values"]
            today=datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
            assert auto["event.date"]==today and not auto["event.effective_start_date"] and auto["event.work_front"]==site["name"]
            assert not auto["event.risk_matrix"] and not auto["event.instructor"]
            assert not initial_irl["status"]["can_issue"] and any(e.startswith("event.hds_reference:") for e in initial_irl["status"]["errors"])
            initial_irl["content"]["values"].update({
                "event.instructor":"Responsable QA, supervisión",
                "event.risk_matrix":"MIPER sintética QA rev. 1",
                "event.preventive_program":"Programa sintético QA rev. 1",
                "event.emergency_plan":"Plan sintético QA, alarma A, ruta A, punto de encuentro A, contacto QA",
                "event.hds_reference":f"Acta: QA-SIN-PRODUCTOS | Responsable: QA sintética | Fecha: {today} | Frente: {auto['event.work_front']}"})
            for block in initial_irl["content"]["blocks"]:
                if block["section"]=="Productos, sustancias y fichas de seguridad":
                    block["text"]="Sin productos ni sustancias aplicables: confirmado para tareas sintéticas QA."
            initial_saved=call(context,base,STUDIO+"/drafts/"+initial_irl["id"],"PUT",{
                "expected_revision":initial_irl["revision"],"content":initial_irl["content"]})
            assert initial_saved["status"]["can_issue"], initial_saved["status"]
            call(context,base,STUDIO+"/drafts/"+initial_irl["id"]+"/prevention-context","POST",{"expected_revision":initial_saved["revision"]})

            # Real browser: new worker, same company/site/role, no repeated preventive fields.
            studio(page).get_by_role("button",name=re.compile("^Nuevo contratista")).click()
            studio(page).get_by_label("Obra",exact=True).select_option(site["id"])
            studio(page).get_by_placeholder("Buscar razón social o RUT").fill("QA STUDIO WIZARD EMPRESA "+suffix)
            studio(page).locator(".jx-company-row").filter(has_text="QA STUDIO WIZARD EMPRESA "+suffix).click()
            studio(page).get_by_role("button",name="Edición avanzada").click()
            studio(page).locator(".jx-document-list label").filter(has=page.get_by_text("Información de riesgos laborales",exact=True)).locator("input[type=checkbox]").check()
            studio(page).get_by_role("button",name="Continuar",exact=True).click()
            worker_name="QA IRL AUTO "+suffix
            studio(page).get_by_label("Nombre completo",exact=True).fill(worker_name)
            studio(page).get_by_label("RUT trabajador",exact=True).fill(rut(23000000+int(suffix,16)%999999))
            studio(page).get_by_placeholder("Ej. Carpintero",exact=True).fill("CARPINTERO")
            studio(page).locator(".js-role-grid label").filter(has=page.get_by_text(role_irl,exact=True)).get_by_role("radio").check()
            with page.expect_response(lambda r:r.request.method=="POST" and urlparse(r.url).path==API_PREFIX+LEGACY+"/dossiers") as irl_dossier:
                studio(page).get_by_role("button",name="Preparar documentos",exact=True).click()
            assert irl_dossier.value.status==200,irl_dossier.value.text()
            irl_id=irl_dossier.value.json()["id"]
            expect(studio(page).get_by_role("heading",name="Información de riesgos laborales",exact=True)).to_be_visible()
            expect(studio(page).get_by_role("heading",name="Reglamento interno de higiene y seguridad",exact=True)).to_have_count(0)
            expect(studio(page).get_by_role("button",name="Preparar reglamento",exact=True)).to_have_count(0)
            irl_drafts=call(context,base,STUDIO+"/dossiers/"+irl_id+"/drafts")
            assert len(irl_drafts)==1
            actual_irl=irl_drafts[0]
            assert not actual_irl["status"]["missing_fields"],actual_irl["status"]
            assert actual_irl["status"]["can_issue"],actual_irl["status"]
            assert actual_irl["content"]["values"]["event.instructor"]=="Responsable QA, supervisión"
            assert not studio(page).locator(".js-work .js-form-label.pending").count()
            page.screenshot(path=str(args.output/"studio-irl-automatico.png"),full_page=True)
            studio(page).get_by_role("button",name="Generar y emitir PDF",exact=True).click()
            expect(studio(page).locator(".jx-pdf-dialog[open]")).to_be_visible(timeout=30000)
            with page.expect_download() as irl_download:
                studio(page).get_by_role("link",name="Descargar",exact=True).click()
            close_pdf(page)
            assert irl_download.value.suggested_filename=="IRL - CARPINTERO - "+worker_name+".pdf"
            irl_download.value.save_as(args.output/"studio-irl-automatico.pdf")
            with fitz.open(args.output/"studio-irl-automatico.pdf") as output:
                assert len(output)>1 and worker_name in "".join(p.get_text() for p in output)
            expect(studio(page).get_by_role("button",name="Eliminar ingreso",exact=True)).to_have_count(0)
            call(context,base,STUDIO+"/drafts/"+actual_irl["id"]+"?expected_revision="+str(actual_irl["revision"]),"DELETE",status=409)
            call(context,base,STUDIO+"/dossiers/"+irl_id+"?expected_revision=1","DELETE",status=409)
            checks["irl_automatic_context_and_named_pdf_protected_history"]="PASS"
            assert not report["console_errors"], report["console_errors"]
            assert not report["server_errors"], report["server_errors"]
            report["status"] = "PASS"
        except Exception as error:
            report["failure"] = str(error)
            try:
                page.screenshot(path=str(args.output / "studio-failure.png"), full_page=True, timeout=3000)
            except Exception:
                pass
            raise
        finally:
            (args.output / "studio-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            context.close()
            browser.close()
    print("PASS: JAVIERA Studio — selección guiada, identidad, PTS, revisión, pendientes e inducción nativa")


if __name__ == "__main__":
    main()





