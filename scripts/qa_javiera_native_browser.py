"""Native JAVIERA acceptance against the isolated two-admin stack."""
import argparse
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from zipfile import ZipFile
from unicodedata import normalize
import fitz

from playwright.sync_api import expect, sync_playwright

from qa_javiera_studio_browser import STUDIO, LEGACY, call, seed, studio, select_company, rut


def login(browser, base, email):
    page = browser.new_page()
    page.goto(base, wait_until="domcontentloaded")
    page.get_by_label("Correo electrónico", exact=True).fill(email)
    page.get_by_label("Contraseña", exact=True).fill(os.environ["GALANT_JAVIERA_QA_PASSWORD"])
    page.get_by_role("button", name="Ingresar a GALANT").click()
    expect(page.get_by_role("button", name="Menú de usuario")).to_be_visible(timeout=15000)
    return page


def assert_responsive(page, output, label):
    # Assert actual layout (including the shell), not just a clipped viewport.
    geometry = page.evaluate("""() => {
        const root = document.documentElement;
        const elements = [...document.querySelectorAll(
            '.platform .main, .js-studio, .js-page, .jx-batch-workspace, .jx-batch-review, .jx-batch-panel, .jx-batch-footer, .jx-download-panel, .jx-download-actions'
        )].filter(el => el.getClientRects().length && el.getBoundingClientRect().width);
        const boxes = elements.map(el => {
            const r = el.getBoundingClientRect();
            return {className: el.className, left: r.left, right: r.right,
                    width: r.width, client: el.clientWidth, scroll: el.scrollWidth};
        });
        return {viewport: innerWidth, document: root.scrollWidth,
            boxes, overflow: boxes.filter(b => b.left < -1 || b.right > innerWidth + 1 ||
                b.scroll > b.client + 1)};
    }""")
    if geometry["document"] > geometry["viewport"] or geometry["overflow"]:
        page.screenshot(path=output / f"{label}-overflow.png", full_page=True)
        raise AssertionError(f"Desbordamiento en {label}: {geometry}")


def check(browser, base, output):
    first = login(browser, base, os.environ["GALANT_JAVIERA_QA_EMAIL"])
    second = login(browser, base, os.environ["GALANT_JAVIERA_QA_REVIEWER_EMAIL"])
    a, b, _, draft, _ = seed(first.context, base, uuid4().hex[:8])
    item = STUDIO + "/drafts/" + draft["id"]
    assert call(second.context, base, a["path"])[0]["id"] == draft["id"]
    update = {"expected_revision": draft["revision"], "content": deepcopy(draft["content"])}
    update["content"]["header"] = "Revisión QA"
    saved = call(first.context, base, item, "PUT", update)
    assert saved["revision"] == draft["revision"] + 1
    call(second.context, base, item, "PUT", update, status=409)
    call(second.context, base, item + "/pdf?expected_revision=1", status=409)
    pdf = call(second.context, base, item + "/pdf?expected_revision=" + str(saved["revision"]), raw=True)
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.body().startswith(b"%PDF") and b"%%EOF" in pdf.body()[-128:]
    assert call(second.context, base, b["path"]) == []
    call(first.context, base, "/javiera/admin/reviews/reviewers", "PUT", {}, status=404)

    for width in (1440, 390):
        second.set_viewport_size({"width": width, "height": 844})
        second.goto(base + "/proyecto-javiera?modo=simple", wait_until="domcontentloaded")
        expect(studio(second).get_by_text("Creado por Control Contratistas", exact=True)).to_be_visible(timeout=15000)
        expect(studio(second).locator(".jx-home-intro")).to_be_visible()
        expect(studio(second).locator(".jx-home-intro img, .jx-start-grid img")).to_have_count(0)
        expect(studio(second).locator(".jx-start-card")).to_have_count(2)
        for label in ("Nuevo contratista", "Contratista activo"):
            action = studio(second).get_by_role("button", name=re.compile("^" + label))
            expect(action).to_be_visible()
            action.focus()
            expect(action).to_be_focused()
        # Main actions must be visible without scrolling, even at 390px.
        assert studio(second).locator(".jx-start-grid").bounding_box()["y"] + studio(second).locator(".jx-start-grid").bounding_box()["height"] <= 844
        assert_responsive(second, output, f"home-{width}")
        second.screenshot(path=output / f"home-{width}.png", full_page=True)
        select_company(second, b)
        cards = studio(second).locator(".jx-document-list label")
        expect(cards).to_have_count(7, timeout=15000)
        expect(cards.filter(has=second.get_by_text("Procedimiento de trabajo seguro", exact=True))).to_have_count(0)
        expect(studio(second).get_by_role("button", name=re.compile("^PTS"))).to_be_visible()
        proceed = studio(second).get_by_role("button", name=re.compile(r"^Continuar"))
        expect(proceed).to_be_disabled()
        irl = cards.filter(has_text="Información de riesgos laborales").get_by_role("checkbox")
        irl.focus()
        irl.press("Space")
        expect(irl).to_be_checked()
        assert second.evaluate("document.documentElement.scrollWidth <= innerWidth")
        second.screenshot(path=output / f"irl-{width}.png", full_page=True)
        proceed.click()
        second.get_by_placeholder("Buscar nombre o RUT").fill(b["name"])
        worker = studio(second).locator(".js-roster-option").filter(has_text=b["name"])
        expect(worker).to_have_count(1)
        worker.get_by_role("radio").check()
        expect(second.locator(".js-role-grid label")).to_have_count(25)
        expect(second.locator(".js-role-grid label").filter(has_text=re.compile("^CARPINTERO$"))).to_be_visible()
        assert second.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # Review the new-role gate before issuing the batch. The isolated QA tasks
    # are dry mechanical assembly, not chemical use; the acta is synthetic.
    # Store independent, evidenced context per role and front.
    for role in ("HOJALATERO", "CARPINTERO"):
        qa_person = call(second.context, base, LEGACY+"/people", "POST", {
            "company_id": b["company_id"], "origin": "new",
            "name": "QA CONTEXTO "+role+" "+uuid4().hex[:6],
            "rut": rut(24000000+int(uuid4().hex[:5],16))})
        record = call(second.context, base, LEGACY+"/dossiers", "POST", {
            "site_id": b["site"], "company_id": b["company_id"], "person_id": qa_person["id"],
            "relationship": "contractor", "selected_codes": ["irl"], "shared": {"role": role}, "document_data": {}})
        prepared = call(second.context, base, STUDIO+"/dossiers/"+record["id"]+"/drafts", "POST", {"code":"irl", "guided":True})
        assert not prepared["status"]["can_issue"], prepared["status"]
        assert any(e.startswith("event.hds_reference:") for e in prepared["status"]["errors"])
        values = prepared["content"]["values"]
        today = datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
        values.update({
            "event.instructor":"QA sintética", "event.risk_matrix":"MIPER QA sintética",
            "event.preventive_program":"Programa QA sintético",
            "event.emergency_plan":"Alarma QA, ruta QA, punto de encuentro QA y responsable QA.",
            "event.hds_reference":f"Acta: QA-{role} | Responsable: QA sintética | Fecha: {today} | Frente: {values['event.work_front']}"})
        for block in prepared["content"]["blocks"]:
            if block["section"]=="Productos, sustancias y fichas de seguridad":
                block["text"]="Sin productos ni sustancias aplicables: tarea seca y mecánica de prueba sintética aislada."
        saved_context=call(second.context, base, STUDIO+"/drafts/"+prepared["id"], "PUT", {
            "expected_revision":prepared["revision"], "content":prepared["content"]})
        assert saved_context["status"]["can_issue"], saved_context["status"]
        call(second.context, base, STUDIO+"/drafts/"+prepared["id"]+"/prevention-context", "POST", {
            "expected_revision":saved_context["revision"]})

    # Default workspace: multi-person × multi-document; no old dossier wizard.
    second.set_viewport_size({"width": 1440, "height": 844})
    second.goto(base + "/proyecto-javiera", wait_until="domcontentloaded")
    select_company(second, b, legacy=False)
    batch = studio(second).locator(".jx-batch-workspace")
    expect(batch).to_be_visible()
    expect(batch.locator(".jx-batch-docs input[type=checkbox]")).to_have_count(11)
    expect(batch.locator(".jx-batch-docs").get_by_text("PTS", exact=True)).to_be_visible()
    expect(batch.locator(".jx-batch-docs").get_by_text("Recepción de PTS", exact=True)).to_be_visible()
    pts_card = batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^PTS$")).get_by_role("checkbox")
    pts_card.check()
    expect(batch.get_by_role("combobox", name="Cargo PTS")).to_be_visible()
    pts_card.uncheck()
    # Company formats remain part of the same selection; no route leaves the lot.
    for title in ("Inducción de contratista", "Reglamento interno"):
        card = batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^"+title+"$")).get_by_role("checkbox")
        card.check()
        expect(batch.get_by_role("button", name="Preparar documentos")).to_be_visible()
        card.uncheck()
    expect(batch.locator(".jx-batch-docs").get_by_text("Contrato de trabajo", exact=True)).to_be_visible()
    expect(batch.locator(".jx-batch-docs").get_by_text("IRL", exact=True)).to_be_visible()
    for i in range(2):
        batch.get_by_role("button", name="Crear trabajador", exact=True).click()
        row = batch.locator(".jx-worker-row").nth(i)
        row.get_by_role("textbox", name="Nombre completo").fill("Persona lote QA " + uuid4().hex[:6])
        row.get_by_role("textbox", name="RUT trabajador").fill(rut(22000000 + int(uuid4().hex[:4], 16)))
        row.get_by_role("combobox").select_option(("HOJALATERO","CARPINTERO")[i])
    for title in ("Entrega de EPP", "Recepción de reglamento", "IRL", "Recepción de PTS"):
        batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^" + title + "$")).get_by_role("checkbox").check()
    expect(batch.get_by_text("8 documentos", exact=True)).to_be_visible()
    batch.get_by_role("button", name="Preparar documentos").click()
    expect(batch.locator(".jx-batch-status > div")).to_have_count(8, timeout=60000)
    expect(batch.locator(".jx-guide-banner")).to_be_visible()
    expect(batch.get_by_text("8 listos", exact=True)).to_be_visible()
    expect(batch.locator(".jx-batch-panel").get_by_role("heading", name=re.compile("^Datos pendientes"))).to_have_count(0)
    # Reproduce the reported individual-editor route on a ready receipt and IRL.
    batch.locator(".jx-batch-status > div").filter(has_text="Recepción de PTS").first.get_by_role("button", name="Ver", exact=True).click()
    expect(studio(second).get_by_text("Recepción de procedimientos del contratista", exact=True)).to_be_visible()
    expect(studio(second).get_by_role("button", name="Generar y emitir PDF")).to_be_enabled()
    studio(second).get_by_text("Vincular PTS de GALANT (opcional)", exact=True).click()
    expect(studio(second).get_by_text("No hay PTS compatibles en GALANT.", exact=False)).to_be_visible()
    expect(studio(second).locator("select[multiple]")).to_have_count(0)
    studio(second).get_by_role("button", name="Volver al lote").click()
    expect(batch.get_by_text("8 listos", exact=True)).to_be_visible()
    batch.locator(".jx-batch-status > div").filter(has=second.get_by_text("IRL", exact=True)).first.get_by_role("button", name="Ver", exact=True).click()
    expect(studio(second).get_by_role("button", name="Generar y emitir PDF")).to_be_enabled()
    expect(studio(second).get_by_label(re.compile("Referencias de HDS por producto", re.I))).to_be_visible()
    for label in ("Plan de emergencia", "MIPER de la faena", "Programa preventivo", "Inicio efectivo"):
        expect(studio(second).get_by_label(re.compile(label, re.I))).to_have_count(0)
    expect(studio(second).get_by_role("button", name="Confirmar que no aplica")).to_have_count(0)
    studio(second).get_by_role("button", name="Volver al lote").click()
    expect(batch.get_by_text("8 listos", exact=True)).to_be_visible()
    assert_responsive(second, output, "batch-desktop")
    second.screenshot(path=output / "generation-batch.png", full_page=True)
    # Live desktop-to-mobile resize must fit immediately, with all actions available.
    for width in (390, 320, 390, 1440):
        second.set_viewport_size({"width": width, "height": 844})
        assert_responsive(second, output, f"batch-resize-{width}")
        expect(batch.get_by_role("button", name=re.compile("^(Emitir|Generar)"))).to_be_visible()
        expect(batch.locator(".jx-batch-status > div")).to_have_count(8)
        second.screenshot(path=output / f"generation-batch-{width}.png", full_page=True)
    # A fully ready batch must finish in the dedicated download screen.
    generate = batch.get_by_role("button", name="Generar 8 documentos", exact=True)
    expect(generate).to_be_enabled()
    dialogs = []
    def unexpected(dialog):
        dialogs.append(dialog.message)
        dialog.dismiss()
    second.on("dialog", unexpected)
    generate.click()
    expect(batch.get_by_role("heading", name="¡Documentos generados!")).to_be_visible(timeout=120000)
    with second.expect_download(timeout=60000) as bulk:
        batch.get_by_role("button", name="Descargar todos (ZIP)").click()
    with ZipFile(bulk.value.path()) as archive:
        assert len(archive.namelist()) == 8
        assert all(name.endswith(".pdf") and archive.read(name).startswith(b"%PDF") for name in archive.namelist())
        texts = []
        for name in archive.namelist():
            with fitz.open(stream=archive.read(name), filetype="pdf") as document:
                texts.append(normalize("NFKC", " ".join(" ".join(p.get_text().split()) for p in document)))
        assert sum("Identifica los procedimientos entregados por el contratista antes de firmar" in t for t in texts)==2
        assert sum("DPR-IRL-03" in t and "Antecedentes de la faena" not in t for t in texts)==2
        assert not dialogs, dialogs
    # Real browser click: one authorized response and one popup for all eight.
    import hashlib
    def pages_fingerprint(raw):
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            return [(tuple(p.rect), hashlib.sha256(p.get_text().encode()).hexdigest(),
                     hashlib.sha256(p.get_pixmap(matrix=fitz.Matrix(.4,.4),alpha=False).samples).hexdigest())
                    for p in pdf]
    with ZipFile(bulk.value.path()) as archive:
        expected = [p for name in archive.namelist() for p in pages_fingerprint(archive.read(name))]
    printer = batch.get_by_role("button", name="Imprimir todos los PDF", exact=True)
    expect(printer).to_be_enabled()
    with second.expect_popup(timeout=60000) as popup, second.expect_response(
            lambda r: r.request.method == "POST" and r.url.endswith("/issues/download")
            and r.request.post_data_json.get("format") == "pdf", timeout=60000) as response:
        printer.click()
    assert response.value.status == 200
    assert response.value.headers["content-type"] == "application/pdf"
    assert len(response.value.request.post_data_json["ids"]) == 8
    combined = response.value.body()
    assert pages_fingerprint(combined) == expected
    (output / "impresion-conjunta.pdf").write_bytes(combined)
    expect(printer).to_be_enabled(timeout=60000)
    popup.value.wait_for_url(re.compile(r"^blob:"), wait_until="commit", timeout=60000)
    assert not popup.value.is_closed()
    popup.value.screenshot(path=output / "visor-impresion-conjunta.png", timeout=30000)
    popup.value.close()
    assert not dialogs, dialogs
    # Large batches collapse this list by default; open it like a real user.
    individual_list = batch.locator("details.jx-download-list").filter(
        has_text="Descargar documentos individuales (8)"
    )
    expect(individual_list).to_have_count(1)
    summary = individual_list.locator("summary")
    expect(summary).to_be_visible()
    individual_button = individual_list.get_by_role("button").first
    if not individual_button.is_visible():
        summary.click()
    expect(individual_button).to_be_visible()
    expect(individual_button).to_be_enabled()
    with second.expect_download(timeout=60000) as individual:
        individual_button.click()
    assert Path(individual.value.path()).read_bytes().startswith(b"%PDF")
    assert not dialogs, dialogs
    for width in (390, 320, 1440):
        second.set_viewport_size({"width": width, "height": 844})
        assert_responsive(second, output, f"download-{width}")
        expect(batch.get_by_role("button", name="Generar más documentos")).to_be_visible()
    batch.get_by_role("button", name="Generar más documentos").click()
    expect(batch.get_by_role("button", name="Preparar documentos")).to_be_disabled()
    expect(batch.get_by_text("0 documentos", exact=True)).to_be_visible()
    # Second real lot: company master PDFs and a worker receipt without a route change.
    first.goto(base + "/proyecto-javiera", wait_until="domcontentloaded")
    select_company(first, a, legacy=False)
    mixed = studio(first).locator(".jx-batch-workspace")
    expect(mixed).to_be_visible()
    mixed.get_by_role("button", name="Crear trabajador", exact=True).click()
    row=mixed.locator(".jx-worker-row").first
    row.get_by_role("textbox", name="Nombre completo").fill("Persona lote mixto QA "+uuid4().hex[:6])
    row.get_by_role("textbox", name="RUT trabajador").fill(rut(23000000 + int(uuid4().hex[:4],16)))
    row.get_by_role("combobox").select_option("CARPINTERO")
    for title in ("Inducción de contratista","Reglamento interno","Entrega de EPP"):
        mixed.locator(".jx-batch-docs label").filter(has_text=re.compile("^"+title+"$")).get_by_role("checkbox").check()
    expect(mixed.get_by_text("3 documentos",exact=True)).to_be_visible()
    mixed.get_by_role("button",name="Preparar documentos").click()
    panel=mixed.locator(".jx-special-panel")
    expect(panel.get_by_role("heading",name="Antecedentes de empresa")).to_be_visible(timeout=60000)
    # If the synthetic worksite has not previously been configured, the admin
    # must be able to complete that prerequisite in the same view.
    expect(panel.get_by_label("Organismo administrador",exact=True)).to_be_enabled(timeout=30000)
    site_address=panel.get_by_label("Dirección de obra",exact=True)
    if site_address.count():
        site_address.fill("Avenida QA 123")
        panel.get_by_label("Empresa principal",exact=True).fill("CONSTRUCTORA PEHUENCHE LIMITADA")
        panel.get_by_role("button",name="Guardar datos de obra").click()
        expect(site_address).to_have_count(0,timeout=30000)
    fields={
        "Nombre del representante legal":"Representante QA",
        "RUT del representante legal":rut(18000101),
        "Dirección de la empresa":"Avenida QA 456",
        "Correo electrónico":"qa-mixed@example.com",
        "Teléfono":"+56 9 1234 5678",
        "Especialidad":"Carpintería",
        "Organismo administrador":"Organismo QA",
    }
    for label,value in fields.items():
        target=panel.get_by_label(label,exact=True)
        expect(target).to_be_enabled(timeout=30000)
        target.fill(value)
    contact=panel.get_by_label("Persona designada para prevención y recepción de denuncias",exact=True)
    contact.fill("")
    panel.get_by_label(re.compile("Confirmo que esta empresa tiene menos de diez")).check()
    generate=mixed.get_by_role("button",name="Generar 3 documentos",exact=True)
    expect(generate).to_be_disabled()
    panel.get_by_label("Otras medidas de prevención del acoso y violencia").fill("Canal confidencial QA")
    expect(generate).to_be_disabled()
    contact.fill("Persona designada lote QA")
    expect(generate).to_be_disabled()
    panel.get_by_label(re.compile("Confirmo que esta empresa tiene menos de diez")).check()
    expect(generate).to_be_enabled(timeout=30000)
    generate.click()
    expect(mixed.get_by_role("heading",name="¡Documentos generados!")).to_be_visible(timeout=180000)
    with first.expect_download(timeout=60000) as mixed_zip:
        mixed.get_by_role("button",name="Descargar todos (ZIP)").click()
    with ZipFile(mixed_zip.value.path()) as archive:
        assert len(archive.namelist())==3
        expected=[]
        counts=[]
        for name in archive.namelist():
            data=archive.read(name);expected.extend(pages_fingerprint(data))
            with fitz.open(stream=data,filetype="pdf") as pdf:
                counts.append(len(pdf))
                if len(pdf)==109:
                    assert "Canal confidencial QA" in pdf[74].get_text()
                    assert pdf[71].get_text().count("Persona designada lote QA")==2
                    assert all(abs(p.rect.width-595.28)<1 and abs(p.rect.height-841.89)<1 for p in pdf)
                    assert "Especificar aquí" not in pdf[74].get_text()
        assert sorted(counts)==[1,13,109],counts
    with first.expect_popup(timeout=60000) as mixed_popup, first.expect_response(
            lambda r:r.request.method=="POST" and r.url.endswith("/issues/download")
            and r.request.post_data_json.get("format")=="pdf",timeout=60000) as mixed_print:
        mixed.get_by_role("button",name="Imprimir todos los PDF",exact=True).click()
    assert mixed_print.value.status==200
    assert pages_fingerprint(mixed_print.value.body())==expected
    (output/"impresion-mixta-123-paginas.pdf").write_bytes(mixed_print.value.body())
    mixed_popup.value.wait_for_url(re.compile(r"^blob:"),wait_until="commit",timeout=60000)
    assert not mixed_popup.value.is_closed()
    mixed_popup.value.screenshot(path=output / "visor-impresion-mixta.png",timeout=30000)
    mixed_popup.value.close()
    first.screenshot(path=output/"lote-mixto-completo.png",full_page=True)
    print("PASS JAVIERA: two sessions, revision conflicts, PDF, IRL, keyboard, mobile, mixed company/worker lot, ZIP and mass print")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("Solo QA local aislado")
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        executable = os.getenv("GALANT_QA_BROWSER_EXECUTABLE")
        # The legacy headless shell cannot display top-level PDF navigation.
        # Use the actual Chromium binary, with a virtual display in CI, so
        # this gate tests the native PDF viewer rather than only the API.
        launch = {"headless": os.getenv("GALANT_JAVIERA_QA_VISIBLE") != "1"}
        if executable:
            launch["executable_path"] = executable
        else:
            launch["channel"] = "chromium"
        browser = pw.chromium.launch(**launch)
        check(browser, args.url.rstrip("/"), args.output)
        browser.close()




