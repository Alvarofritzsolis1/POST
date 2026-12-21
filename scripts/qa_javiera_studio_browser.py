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
from io import BytesIO
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode, urlparse
from uuid import uuid4
from zipfile import ZipFile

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
    """Create two documentary dossiers of distinct synthetic workers, no operating records."""
    site = next(s for s in call(context, base, "/ops/sites") if s["name"] == "Brisas de Junquillar")
    seed_number = int(suffix, 16) % 999999
    company = call(context, base, LEGACY + "/companies", "POST", {
        "site_id": site["id"], "origin": "new", "name": "QA STUDIO EMPRESA " + suffix,
        "rut": rut(76000000 + seed_number), "details": {},
    })
    dossiers = []
    role = "QA STUDIO CARGO " + suffix.upper()
    for i, label in enumerate(("ALFA", "BETA")):
        name = "QA STUDIO " + label + " " + suffix
        person_rut = rut(20000000 + seed_number + i)
        person = call(context, base, LEGACY + "/people", "POST", {
            "company_id": company["id"], "origin": "new", "name": name,
            "rut": person_rut, "details": {},
        })
        record = call(context, base, LEGACY + "/dossiers", "POST", {
            "site_id": site["id"], "company_id": company["id"], "person_id": person["id"],
            "relationship": "contractor", "selected_codes": ["pts", "induction"],
            "shared": {"role": role}, "document_data": {},
        })
        dossiers.append({"id": record["id"], "name": name, "rut": person_rut,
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


def select_documents(page):
    expect(page.locator(".js-doc-grid label")).to_have_count(10)
    for title in ("PTS", "Inducción de Prevención para contratistas"):
        card = page.locator(".js-doc-grid label").filter(has=page.get_by_text(title, exact=True))
        expect(card).to_have_count(1)
        card.locator("input[type=checkbox]").check()
    studio(page).get_by_role("button", name="Continuar", exact=True).click()
    expect(studio(page).get_by_role("heading", name="¿Para quién?", exact=True)).to_be_visible()


def person_radio(page, dossier):
    return page.locator(".js-dossier-list label").filter(has_text=dossier["name"]).locator("input[type=radio]")


def open_person(page, dossier):
    person_radio(page, dossier).check()
    studio(page).get_by_role("button", name="Abrir centro de edición", exact=True).click()
    expect(page.locator(".js-editor")).to_be_visible(timeout=15000)


def open_studio(page, base):
    page.goto(base + "/proyecto-javiera", wait_until="domcontentloaded")
    page.get_by_role("button", name=re.compile("Abrir nuevo centro de edición")).click()
    expect(studio(page).get_by_role("heading", name="¿Qué documentos necesitas?", exact=True)).to_be_visible()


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
    expect(field(page, "worker.name")).to_have_value(name)
    # Legacy formats may insert dots; identity is the number and verifier.
    canonical = lambda x: re.sub(r"[^0-9K]", "", x.upper())
    assert canonical(field(page, "worker.rut").input_value()) == canonical(expected_rut)


def test_dossier_race(page, context, base, a, b, draft_a):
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
        person_radio(page, a).check()
        open_button = studio(page).get_by_role("button", name=re.compile("Abrir centro de edición|Abriendo expediente"))
        with page.expect_request(lambda r: r.method == "GET" and urlparse(r.url).path == API_PREFIX + a["path"]):
            open_button.click()
        expect(open_button).to_be_disabled()
        # The route callback is dispatched by Playwright's event loop.
        # A short bounded poll only waits for the deliberate intercepted request.
        for _ in range(20):
            if held:
                break
            page.wait_for_timeout(25)
        assert len(held) == 1, "Could not hold the exact dossier A GET; the race was not exercised"
        other = person_radio(page, b)
        switched = other.is_enabled()
        if switched:
            other.check()
            expect(other).to_be_checked()
        else:
            # A racing back/new-expediente action must be locked just like the radios.
            expect(studio(page).get_by_role("button", name="Atrás", exact=True)).to_be_disabled()
            expect(studio(page).get_by_role("button", name="Nuevo expediente", exact=True)).to_be_disabled()
        with page.expect_response(lambda r: r.request.method == "GET" and
                                  urlparse(r.url).path == API_PREFIX + a["path"]) as response:
            held.pop().continue_()
        assert response.value.status == 200
        if switched:
            # A valid non-blocking implementation may keep the selection page and
            # require explicit opening of B, or already open the correct B view.
            expect(page.locator(".js-editor").or_(open_button)).to_be_visible(timeout=15000)
            if open_button.is_visible():
                expect(other).to_be_checked()
                expect(open_button).to_be_enabled()
                open_button.click()
            expect(page.locator(".js-editor")).to_be_visible(timeout=15000)
            expect(draft_row(page, marker)).to_have_count(0)
        else:
            expect(page.locator(".js-editor")).to_be_visible(timeout=15000)
            expect(page.locator(".js-context").get_by_text(a["name"], exact=True)).to_be_visible()
            draft_row(page, marker).click()
            assert_worker(page, a["name"], a["rut"])
            studio(page).get_by_role("button", name="Cambiar selección", exact=True).click()
            select_documents(page)
            open_person(page, b)
        expect(draft_row(page, marker)).to_have_count(0)
        expect(page.locator(".js-context").get_by_text(b["name"], exact=True)).to_be_visible()
        expect(page.locator(".js-side-list button")).to_have_count(0)
        assert call(context, base, b["path"]) == [], "The second dossier was unexpectedly mutated"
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
            studio(page).get_by_role("button", name="Configuración", exact=True).click()
            settings = studio(page).get_by_role("dialog", name="Descargar datos de Javiera", exact=True)
            expect(settings).to_be_visible()
            settings.get_by_role("combobox").select_option("revision")
            settings.get_by_placeholder("Todos los cargos").fill(role)
            with page.expect_download() as download:
                settings.get_by_role("button", name="Descargar ZIP", exact=True).click()
            assert download.value.suggested_filename == "javiera-revision.zip"
            with ZipFile(BytesIO(download.value.path().read_bytes())) as archive:
                assert "borradores.json" in archive.namelist()
                assert "personas.json" not in archive.namelist()
                assert len(json.loads(archive.read("borradores.json"))) == 1
                for name in archive.namelist():
                    if name.endswith(".json"):
                        assert a["name"].encode() not in archive.read(name), name
            # Download event can arrive just before the dialog leaves its busy
            # state. Wait for the actual dialog close control to be enabled.
            close = settings.get_by_role("button", name="Cerrar configuración", exact=True)
            expect(close).to_be_enabled()
            close.click()
            expect(settings).not_to_be_visible()
            checks["actual_review_zip_redaction"] = "PASS"
            select_documents(page)
            checks["guided_document_selection"] = "PASS"
            test_dossier_race(page, context, base, a, b, draft_a)
            checks["wrong_person_late_response_guard"] = "PASS"

            # This uniquely scoped synthetic role has no private preventive matrix.
            # Opt out rather than inheriting unrelated references or warnings.
            studio(page).get_by_label("Recuperar referencia del cargo", exact=True).uncheck()
            activity_input = studio(page).get_by_label("Actividad del PTS", exact=True)
            pts_create = page.locator(".js-create").get_by_role("button", name="PTS", exact=True)
            expect(pts_create).to_be_disabled()
            activity_input.fill(activity_corte)
            studio(page).get_by_role("button", name="Preparar seleccionados", exact=True).click()
            expect(page.locator(".js-side-list button")).to_have_count(2, timeout=20000)
            records = call(context, base, b["path"])
            assert {d["code"] for d in records} == {"pts", "induction"}
            corte = next(d for d in records if d["code"] == "pts")
            induction = next(d for d in records if d["code"] == "induction")
            assert corte["content"]["title"] == layout["title"]
            assert corte["provenance"]["format"]["revision"] == 2
            draft_row(page, activity_corte).click()
            assert_worker(page, b["name"], b["rut"])
            expect(field(page, "role")).to_have_value(role)
            expect(field(page, "extra.activity")).to_have_value(activity_corte)
            assert field(page, "contract.salary").count() == 0
            assert field(page, "event.induction_topics").count() == 0
            expect(field(page, "custom.herramienta")).to_be_visible()
            checks["batch_selected_types_role_activity_format"] = "PASS"

            # Required pending field is visible in red/control list and focuses the actual editor.
            control = page.locator(".js-control")
            required = control.get_by_role("button", name="Herramienta QA", exact=False)
            expect(required).to_be_visible()
            required.click()
            expect(field(page, "custom.herramienta")).to_be_focused()
            field(page, "custom.herramienta").fill("Herramienta sintética " + suffix)
            field(page, "event.date").fill("2026-12-20")
            field(page, "extra.representative_name").fill("Representante QA")
            field(page, "extra.representative_rut").fill(rep_rut)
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
            current = next(d for d in call(context, base, b["path"]) if d["id"] == corte["id"])
            assert current["revision"] == corte["revision"] and current["content"] == corte["content"]
            assert current["provenance"] == corte["provenance"]
            checks["role_activity_scope_locks_browser_and_api"] = "PASS"

            # A malformed nonempty value is not a complete/green state, even
            # before saving; save can retain a draft but never declare validation.
            field(page, "worker.rut").fill("RUT-INVALIDO")
            expect(control.locator(".js-count.green")).to_have_count(0)
            corte = saved(page, corte["id"])
            assert any(e.startswith("worker.rut:") for e in corte["status"]["errors"]), corte["status"]
            expect(field(page, "worker.rut")).to_have_attribute("aria-invalid", "true")
            expect(page.locator(".js-fields").get_by_text(re.compile("RUT inválido"))).to_be_visible()
            expect(control.locator(".js-count.green")).to_have_count(0)
            field(page, "worker.rut").fill(b["rut"])
            corte = saved(page, corte["id"])
            assert not corte["status"]["errors"]
            checks["invalid_nonempty_value_never_false_green"] = "PASS"

            activity_input.fill(activity_moldaje)
            pts_create.click()
            expect(page.locator(".js-side-list button")).to_have_count(3, timeout=15000)
            moldaje = next(d for d in call(context, base, b["path"]) if d["code"] == "pts" and d["id"] != corte["id"])
            assert moldaje["content"]["values"]["extra.activity"] == activity_moldaje
            assert moldaje["content"]["title"] != corte["content"]["title"], "Format leaked between PTS activities"
            assert moldaje["content"]["values"]["worker.name"] == b["name"]
            assert [d["id"] for d in call(context, base, a["path"])] == [draft_a["id"]]
            checks["multiple_pts_distinct_activity_and_worker_isolation"] = "PASS"

            # Browser reload must recover the saved revision; verify with stable
            # UI field values and API revision rather than client cache alone.
            open_studio(page, base)
            select_documents(page)
            open_person(page, b)
            draft_row(page, activity_corte).click()
            assert_worker(page, b["name"], b["rut"])
            expect(field(page, "custom.herramienta")).to_have_value("Herramienta sintética " + suffix)
            expect(field(page, "event.date")).to_have_value("2026-12-20")
            after = next(d for d in call(context, base, b["path"]) if d["id"] == corte["id"])
            assert after["revision"] == corte["revision"] and after["content"] == corte["content"]
            checks["saved_draft_recovered_after_reload"] = "PASS"
            page.screenshot(path=str(args.output / "studio-pts-recuperado.png"), full_page=True)
            # The editor preview must pin the current saved revision and return
            # real PDF bytes (not HTML), with no-store headers. A stale revision
            # must be rejected rather than previewing silently changed content.
            with context.expect_page() as popup:
                with page.expect_response(lambda r: r.request.method == "GET" and
                                          urlparse(r.url).path.endswith("/studio/drafts/" + corte["id"] + "/pdf")) as preview:
                    studio(page).get_by_role("button", name="PDF del editor", exact=True).click()
                assert preview.value.status == 200, preview.value.text()[:1000]
                assert "application/pdf" in preview.value.headers.get("content-type", "")
                assert "no-store" in preview.value.headers.get("cache-control", "")
                assert urlparse(preview.value.url).query == urlencode({"expected_revision": corte["revision"]})
            expect(popup.value).to_have_url(re.compile(r"^blob:"))
            # Read the Blob opened by the editor. Chromium's DevTools network
            # response can omit the binary body even when fetch received it.
            assert page.evaluate(
                """async url => {
                    const pdf = await (await fetch(url)).blob();
                    return pdf.slice(0, 4).text();
                }""",
                popup.value.url,
            ) == "%PDF"
            popup.value.close()
            expect(studio(page).get_by_role("button", name="PDF del editor", exact=True)).to_be_enabled(timeout=15000)
            call(context, base, STUDIO + "/drafts/" + corte["id"] + "/pdf?expected_revision=" +
                 str(corte["revision"] - 1), status=409)
            checks["preview_pins_revision_and_returns_real_pdf"] = "PASS"


            draft_row(page, "Inducción").click()
            expect(studio(page).get_by_role("button", name="Editar documento", exact=True)).to_be_disabled()
            expect(studio(page).get_by_role("button", name="PDF del editor", exact=True)).to_have_count(0)
            field(page, "event.date").fill("2026-12-21")
            induction = saved(page, induction["id"])
            assert induction["content"]["values"]["event.date"] == "2026-12-21"
            item = STUDIO + "/drafts/" + induction["id"]
            changed = deepcopy(induction["content"])
            changed["header"] = "DIAGRAMACIÓN NO AUTORIZADA " + suffix
            call(context, base, item, "PUT", {"expected_revision": induction["revision"], "content": changed}, status=409)
            call(context, base, item + "/pdf", status=409)
            call(context, base, item + "/original-pdf", "POST", {"expected_revision": induction["revision"] - 1}, status=409)
            # No private workbook publication is configured on the fresh QA
            # organization. A saved revision must surface that real API guard.
            with context.expect_page() as original_tab:
                with page.expect_response(lambda r: r.request.method == "POST" and
                                          urlparse(r.url).path.endswith("/studio/drafts/" + induction["id"] + "/original-pdf")) as original_pdf:
                    studio(page).get_by_role("button", name="PDF con formato del libro", exact=True).click()
                assert original_pdf.value.status == 409, original_pdf.value.text()[:1000]
                assert original_pdf.value.request.post_data_json == {"expected_revision": induction["revision"]}
            expect(page.locator(".js-original [role=alert]")).to_contain_text("publicado")
            if not original_tab.value.is_closed():
                original_tab.value.close()
            current = next(d for d in call(context, base, b["path"]) if d["id"] == induction["id"])
            assert current["content"] == induction["content"] and current["revision"] == induction["revision"]
            original = call(context, base, STUDIO + "/formats/induction")
            call(context, base, STUDIO + "/formats/induction", "PUT", {
                "expected_revision": original["revision"], "content": original["content"],
            }, status=409)
            checks["induction_data_only_layout_and_pdf_api_protected"] = "PASS"
            page.screenshot(path=str(args.output / "studio-induccion-protegida.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.locator(".js-work")).to_be_visible()
            page.screenshot(path=str(args.output / "studio-mobile.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 940})
            studio(page).get_by_role("button", name="Cambiar selección", exact=True).click()
            select_documents(page)
            site = next(s for s in call(context, base, "/ops/sites") if s["name"] == "Brisas de Junquillar")
            site_param = "?site_id=" + site["id"]
            before_contractors = call(context, base, "/ops/contractors" + site_param)
            before_workers = call(context, base, "/ops/workers" + site_param)
            studio(page).get_by_role("button", name="Nuevo expediente", exact=True).click()
            expect(studio(page).get_by_role("heading", name="Nuevo expediente documental")).to_be_visible()
            studio(page).get_by_label("Obra", exact=True).select_option(site["id"])
            studio(page).get_by_label("Empresa", exact=True).select_option("new")
            studio(page).get_by_label("Razón social", exact=True).fill("QA STUDIO WIZARD EMPRESA " + suffix)
            studio(page).get_by_label("RUT empresa (si falta, se marcará después)", exact=True).fill(rut(77000000 + int(suffix, 16) % 999999))
            studio(page).get_by_role("button", name="Continuar con empresa", exact=True).click()
            studio(page).get_by_label("Trabajador", exact=True).select_option("new")
            wizard_name = "QA STUDIO WIZARD PERSONA " + suffix
            studio(page).get_by_label("Nombre completo", exact=True).fill(wizard_name)
            studio(page).get_by_label("RUT trabajador", exact=True).fill(rut(21000000 + int(suffix, 16) % 999999))
            studio(page).get_by_label("Cargo", exact=True).fill(role)
            with page.expect_response(lambda r: r.request.method == "POST" and
                                      urlparse(r.url).path == API_PREFIX + LEGACY + "/dossiers") as created:
                studio(page).get_by_role("button", name="Abrir expediente", exact=True).click()
            assert created.value.status == 200, created.value.text()[:1000]
            expect(page.locator(".js-context").get_by_text(wizard_name, exact=True)).to_be_visible(timeout=15000)
            rec = created.value.json()
            assert rec["person_name"] == wizard_name
            assert rec["shared"]["role"] == role
            assert call(context, base, "/ops/contractors" + site_param) == before_contractors
            assert call(context, base, "/ops/workers" + site_param) == before_workers
            checks["actual_new_documentary_wizard_no_operational_writes"] = "PASS"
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
    print("PASS: JAVIERA Studio — selección guiada, identidad, PTS, revisión, pendientes e inducción protegida")


if __name__ == "__main__":
    main()
