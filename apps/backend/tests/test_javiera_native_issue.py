import fitz

from app.config import settings
from test_control_api import env, login
from test_javiera_v166 import setup_dossier
from test_platform import rut

ROOT = "/api/v1/javiera/studio"


def test_native_ten_documents_and_batch(env, tmp_path, monkeypatch):
    client, sessions = env
    monkeypatch.setattr(settings(), "document_dir", tmp_path)
    headers = login(client, "a@example.cl")
    firm, _, dossier, payload = setup_dossier(client, headers, "Empresa de ejemplo")
    payload["shared"]["role"] = "ESTRUCTURERO METÁLICO"
    payload.update(dossier_id=dossier["id"], expected_revision=dossier["revision"])
    dossier = client.post("/api/v1/javiera/v166/dossiers", headers=headers, json=payload).json()
    company = client.post("/api/v1/javiera/v166/dossiers", headers=headers, json={
        "site_id":payload["site_id"], "company_id":firm["id"], "relationship":"contractor",
        "selected_codes":["sworn_declaration"]}).json()
    for route in ("v166/preview", "v166/issue", "v166/issue/batch"):
        assert client.post("/api/v1/javiera/"+route, headers=headers, json={}).status_code == 404
    catalog = client.get(ROOT + "/catalog").json()
    assert len(catalog) == 10
    batch = []
    pages = 0
    for item in catalog:
        code = item["code"]
        record = company if code == "sworn_declaration" else dossier
        path = ROOT + "/dossiers/" + record["id"]
        res = client.post(path+"/drafts", headers=headers, json={"code":code,"include_reference":True,
                          "activity":"Montaje de estructuras" if code=="pts" else ""})
        assert res.status_code == 200, res.text
        doc = res.json()
        selection = {"id":doc["id"], "revision":1}
        assert client.post(path+"/issue", headers=headers, json={"documents":[selection]}).status_code == 422
        content = doc["content"]
        content["header"] = "EJEMPLO · DATOS FICTICIOS · SIN VALIDEZ"
        examples = {"extra.representative_rut":rut(10000113),"extra.representative_name":"Ana Ejemplo",
            "extra.declaration_period":"2026-11","contract.end":"2026-12-31","contract.new_end":"2027-03-31",
            "extra.worker_birthdate":"1990-04-03","event.epp_items":"Casco de Seguridad; Lentes de Seguridad",
            "event.induction_topics":"Acceso, evacuación y uso de EPP","event.pts_version":"PTS 04",
            "extra.employer_email":"ejemplo@example.org","extra.employer_phone":"+56 9 0000 0000",
            "extra.worker_nationality":"Chilena","extra.payment_frequency":"Mensual",
            "extra.site_address":"Avenida Ejemplo 123","extra.specialty":"Montaje",
            "contract.declaration_reason":"Sin trabajadores en la obra durante el período señalado"}
        for field in item["fields"]:
            key = field["key"]
            if not content["values"].get(key):
                content["values"][key] = examples.get(key, "2026-11-09" if field["type"]=="date" else "Ejemplo")
        changed = client.put(ROOT+"/drafts/"+doc["id"],headers=headers,json={"content":content,"expected_revision":1})
        assert changed.status_code == 200, changed.text
        assert changed.json()["status"]["can_issue"], (code, changed.json()["status"])
        assert client.post(path+"/issue", headers=headers, json={"documents":[selection]}).status_code == 409
        selection["revision"] = 2
        res = client.post(path+"/issue",headers=headers,json={"documents":[selection]})
        assert res.status_code == 200, (code,res.text)
        url = res.json()["url"]
        raw = client.get(url)
        assert raw.status_code == 200
        with fitz.open(stream=raw.content, filetype="pdf") as pdf:
            for page in pdf:
                text = page.get_text()
                assert "BORRADOR" not in text and "Folio" in text and "DPR-IRL-03" not in text
                assert abs(page.rect.height-842)<1
            if record is dossier:
                pages += len(pdf)
                batch.append(selection)
        assert client.post(path+"/issue",headers=headers,json={"documents":[selection]}).json()["url"] == url
    path = ROOT + "/dossiers/" + dossier["id"] + "/issue"
    response = client.post(path,headers=headers,json={"documents":batch})
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    with fitz.open(stream=client.get(url).content, filetype="pdf") as pdf:
        assert len(pdf) == pages
    assert len(list(tmp_path.rglob("*.pdf"))) == 11
    other = login(client, "outside@example.cl")
    assert client.get(url).status_code == 404
    assert client.post(path,headers=other,json={"documents":batch}).status_code == 404
