"""Native JAVIERA acceptance against the isolated two-admin stack."""
import argparse
import os
import re
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from qa_javiera_studio_browser import STUDIO, call, seed, studio, select_company, rut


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
    # Default workspace: multi-person × multi-document; no old dossier wizard.
    second.set_viewport_size({"width": 1440, "height": 844})
    second.goto(base + "/proyecto-javiera", wait_until="domcontentloaded")
    select_company(second, b, legacy=False)
    batch = studio(second).locator(".jx-batch-workspace")
    expect(batch).to_be_visible()
    expect(batch.locator(".jx-batch-docs").get_by_text("PTS", exact=True)).to_have_count(0)
    expect(batch.locator(".jx-batch-docs").get_by_text("Recepción de PTS", exact=True)).to_be_visible()
    batch.get_by_role("button", name=re.compile("^Empresa")).click()
    pts_card = batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^PTS$")).get_by_role("checkbox")
    expect(pts_card).to_be_visible()
    pts_card.check()
    expect(batch.get_by_role("combobox", name="Cargo PTS")).to_be_visible()
    pts_card.uncheck()
    batch.get_by_role("button", name=re.compile("^Subcontratos")).click()
    expect(batch.locator(".jx-batch-docs").get_by_text("Contrato de trabajo", exact=True)).to_be_visible()
    batch.get_by_role("button", name=re.compile("^Prevención")).click()
    expect(batch.locator(".jx-batch-docs").get_by_text("IRL", exact=True)).to_be_visible()
    for i in range(2):
        batch.get_by_role("button", name="Agregar", exact=True).click()
        row = batch.locator(".jx-worker-row").nth(i)
        row.get_by_role("textbox", name="Nombre completo").fill("Persona lote QA " + uuid4().hex[:6])
        row.get_by_role("textbox", name="RUT trabajador").fill(rut(22000000 + int(uuid4().hex[:4], 16)))
        row.get_by_role("combobox").select_option("CARPINTERO")
    for title in ("Entrega de EPP", "Recepción de reglamento"):
        batch.locator(".jx-batch-docs label").filter(has_text=re.compile("^" + title + "$")).get_by_role("checkbox").check()
    expect(batch.get_by_text("4 documentos", exact=True)).to_be_visible()
    batch.get_by_role("button", name="Preparar documentos").click()
    expect(batch.locator(".jx-batch-status > div")).to_have_count(4, timeout=60000)
    expect(batch.locator(".jx-guide-banner")).to_be_visible()
    assert_responsive(second, output, "batch-desktop")
    second.screenshot(path=output / "generation-batch.png", full_page=True)
    # Live desktop-to-mobile resize must fit immediately, with all actions available.
    for width in (390, 320, 390, 1440):
        second.set_viewport_size({"width": width, "height": 844})
        assert_responsive(second, output, f"batch-resize-{width}")
        expect(batch.get_by_role("button", name=re.compile("^(Emitir|Generar)"))).to_be_visible()
        expect(batch.locator(".jx-batch-status > div")).to_have_count(4)
        second.screenshot(path=output / f"generation-batch-{width}.png", full_page=True)
    # A fully ready batch must finish in the dedicated download screen.
    generate = batch.get_by_role("button", name="Generar 4 documentos", exact=True)
    expect(generate).to_be_enabled()
    second.once("dialog", lambda dialog: dialog.accept())
    generate.click()
    expect(batch.get_by_role("heading", name="¡Documentos generados!")).to_be_visible(timeout=120000)
    with second.expect_download(timeout=60000) as bulk:
        batch.get_by_role("button", name="Descargar todos (ZIP)").click()
    with ZipFile(bulk.value.path()) as archive:
        assert len(archive.namelist()) == 4
        assert all(name.endswith(".pdf") and archive.read(name).startswith(b"%PDF") for name in archive.namelist())
    with second.expect_download(timeout=60000) as individual:
        batch.locator(".jx-download-list button").first.click()
    assert Path(individual.value.path()).read_bytes().startswith(b"%PDF")
    for width in (390, 320, 1440):
        second.set_viewport_size({"width": width, "height": 844})
        assert_responsive(second, output, f"download-{width}")
        expect(batch.get_by_role("button", name="Generar más documentos")).to_be_visible()
    batch.get_by_role("button", name="Generar más documentos").click()
    expect(batch.get_by_role("button", name="Preparar documentos")).to_be_disabled()
    expect(batch.get_by_text("0 documentos", exact=True)).to_be_visible()
    print("PASS JAVIERA: two sessions, revision conflicts, PDF, IRL, keyboard, mobile and downloads")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("Solo QA local aislado")
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("GALANT_QA_BROWSER_EXECUTABLE") or None)
        check(browser, args.url.rstrip("/"), args.output)
        browser.close()



