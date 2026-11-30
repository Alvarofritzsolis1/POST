"""Isolated browser QA using synthetic values. Does not validate production data."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT = Path("ine-visual-qa")
OUT.mkdir(exist_ok=True)

def fake_rows(period):
    result=[]
    for i in range(24):
        missing = period.endswith("-11") and i % 2 == 0
        fields=dict(cct=None if missing else 8+i,cesp=None if missing else 2,ind=None if missing else 1,th=None if missing else 35,tm=None if missing else 0)
        denominator=9+i
        result.append(dict(id=f"{period}-{i}",period=period,site_id=f"site-{i}",site_name=f"Obra prueba {i:02}",supervisor="Supervisor A" if i%2 else "Supervisor B",complete=not missing,editable=True,version=1,source_sheet=period[-2:],source_row=i+3,source_total=None,source_percent=None,source_status=None,excel_total=None if missing else 46+i,excel_percent=None if missing else 1/denominator,excel_ratio_basis=None if missing else "D+F",excel_ratio_denominator=None if missing else denominator,**fields))
    return result

saved = {}

def route_api(route):
    from urllib.parse import urlsplit,parse_qs
    u=urlsplit(route.request.url)
    q=parse_qs(u.query)
    if u.path.endswith("/config"):
        route.fulfill(json=dict(role="admin",current_month="2026-11",previous_month="2026-10",available_periods=[],sites=[],source=dict(id="qa",name="synthetic.xlsx",sha256="qa")))
    elif u.path.endswith("/rows"):
        rows=fake_rows(q["period"][0])
        route.fulfill(json=dict(rows=[saved.get(r["id"],r) for r in rows]))
    elif "/rows/" in u.path and route.request.method == "PUT":
        key=u.path.split("/")[-1]
        period=key.rsplit("-",1)[0]
        original=next(r for r in fake_rows(period) if r["id"]==key)
        values=route.request.post_data_json
        fields={k:values[k] for k in ("cct","cesp","ind","th","tm")}
        updated={**original,**fields,"version":values["version"]+1,"complete":all(v is not None for v in fields.values())}
        saved[key]=updated
        route.fulfill(json=updated)
    elif u.path.endswith("/summary"):
        route.fulfill(json=dict(year=2026,months=[]))
    else:
        route.fulfill(status=404,json={"detail":"Unexpected fixture request"})

with sync_playwright() as p:
    browser=p.chromium.launch()
    for width,height in [(1920,1080),(1366,768),(1280,720),(768,1024),(390,844)]:
        saved.clear()
        page=browser.new_page(viewport={"width":width,"height":height},reduced_motion="reduce")
        errors=[]
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.route("**/api/v1/ine/**",route_api)
        page.goto("http://127.0.0.1:5173/qa/ine-harness.html")
        table=page.locator(".ine-control-table")
        expect(table.locator("tbody tr")).to_have_count(24)
        assert page.locator(".ine-simple-header").bounding_box()["height"]<110
        assert table.locator("tbody tr").first.bounding_box()["height"]<90
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"),f"Registro desborda {width}"
        assert table.locator("tbody tr").first.bounding_box()["y"] < height, f"Primera obra fuera de pantalla {width}"
        page.screenshot(path=str(OUT/f"registro-{width}.png"),full_page=True)
        owners=page.get_by_role("region",name="Pendientes por responsable")
        expect(owners.get_by_role("button",name="Supervisor B",exact=False)).to_contain_text("12/12")
        expect(owners.get_by_role("button",name="Supervisor A",exact=False)).to_contain_text("0/12")
        owners.get_by_role("button",name="Supervisor B",exact=False).click()
        expect(table.locator("tbody tr")).to_have_count(12)
        expect(page.get_by_label("Responsable",exact=True)).to_have_value("Supervisor B")
        expect(table.locator(".ine-missing-fields").first.locator("span")).to_have_count(5)
        expect(table.locator(".ine-missing-fields").first).to_have_attribute("aria-label",__import__("re").compile("Independientes"))
        owners.get_by_role("button",name="Supervisor A",exact=False).click()
        expect(table.locator("tbody tr")).to_have_count(0)
        owners.get_by_role("button",name="Todos",exact=False).click()
        expect(table.locator("tbody tr")).to_have_count(12)
        assert page.locator(".ine-table-wrap").evaluate("el=>el.scrollHeight>el.clientHeight")
        page.get_by_role("button",name="Por rellenar",exact=False).first.click()
        expect(table.locator("tbody tr")).to_have_count(12)
        page.get_by_role("button",name="Rellenar",exact=True).first.click()
        expect(table.locator("tbody tr")).to_have_count(12)
        cell=table.locator("input").first
        cell.evaluate("""el=>{const data=new DataTransfer();data.setData("text/plain","0\\t2\\t1\\t35\\t0");el.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true,cancelable:true}));}""")
        expect(table.locator("input").nth(1)).to_have_value("2")
        expect(table.locator("input").nth(4)).to_have_value("0")
        expect(page.get_by_label("Buscar obra o supervisor")).to_be_disabled()
        page.get_by_role("button",name="Análisis y evolución").click()
        expect(page.get_by_role("alert")).to_contain_text("Guarda o descarta")
        page.once("dialog",lambda dialog:dialog.accept())
        table.get_by_role("button",name="Cerrar",exact=True).click()
        expect(table.locator("input")).to_have_count(0)
        expect(page.get_by_role("alert")).to_have_count(0)
        page.get_by_role("button",name="Análisis y evolución").click()
        expect(page.locator(".ine-pro-kpis button")).to_have_count(10)
        expect(page.locator("[data-metric=contractors]").locator("b")).to_have_text("276")
        expect(page.locator("[data-metric=excel_percent]").locator("b")).to_have_text(__import__("re").compile(r"4,76\s*%"))
        page.get_by_label("Obra",exact=True).select_option("site:site-1")
        page.get_by_label("Comparar obra 1",exact=True).select_option("site:site-1")
        page.get_by_label("Comparar obra 2",exact=True).select_option("site:site-2")
        expect(page.get_by_role("img",name="Comparación anual entre obras")).to_be_visible()
        page.get_by_role("button",name="Ver matriz anual por obra").click()
        expect(page.get_by_role("region",name="Matriz anual")).to_be_visible()
        page.locator("[data-metric=ind]").click()
        page.locator(".ine-ux-month-values button").filter(has_text="Oct").click()
        expect(page.get_by_label("Obra",exact=True)).to_have_value("site:site-1")
        expect(page.locator("[data-metric=ind]")).to_have_attribute("aria-pressed","true")
        expect(page.get_by_role("heading",name="Análisis · octubre de 2026")).to_be_visible()
        ticks=page.get_by_role("img",name="Evolución Independientes").locator("[data-axis-tick]").all_text_contents()
        assert ticks and len(ticks)==len(set(ticks)),ticks
        expect(page.get_by_label("Seleccionar mes")).to_have_value("10")
        expect(page.get_by_role("alert")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"),f"Análisis desborda {width}"
        page.screenshot(path=str(OUT/f"analisis-{width}.png"),full_page=True)
        page.get_by_role("button",name="Rellenar y consultar").click()
        page.get_by_role("button",name="Análisis y evolución").click()
        expect(page.get_by_label("Obra",exact=True)).to_have_value("site:site-1")
        expect(page.locator("[data-metric=ind]")).to_have_attribute("aria-pressed","true")
        page.get_by_role("button",name="Rellenar y consultar").click()
        page.locator(".ine-control-table tbody tr").first.get_by_role("button",name="Rellenar").click()
        page.locator(".ine-control-table input").first.fill("19")
        page.locator(".ine-control-table").get_by_role("button",name="Guardar",exact=True).click()
        expect(page.get_by_role("status").filter(has_text="Cambios guardados")).to_be_visible()
        assert saved["2026-10-0"]["cct"]==19
        assert not errors, errors
        page.close()
    browser.close()
print("INE browser QA: five synthetic viewports")
