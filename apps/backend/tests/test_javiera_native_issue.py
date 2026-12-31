from unicodedata import normalize

import fitz

from app.config import settings
from app.javiera_irl_dpr import PRODUCT
from app.javiera_studio import SECTIONS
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
    payload["shared"]["extra"] = {"principal_company": "Mandante de ejemplo", "principal_rut": rut(10000114)}
    payload.update(dossier_id=dossier["id"], expected_revision=dossier["revision"])
    dossier = client.post(
        "/api/v1/javiera/v166/dossiers", headers=headers, json=payload
    ).json()
    company = client.post(
        "/api/v1/javiera/v166/dossiers",
        headers=headers,
        json={
            "site_id": payload["site_id"],
            "company_id": firm["id"],
            "relationship": "contractor",
            "selected_codes": ["sworn_declaration"],
        },
    ).json()
    for route in ("v166/preview", "v166/issue", "v166/issue/batch"):
        assert (
            client.post(
                "/api/v1/javiera/" + route, headers=headers, json={}
            ).status_code
            == 404
        )
    catalog = client.get(ROOT + "/catalog").json()
    assert len(catalog) == 10
    batch = []
    pages = 0
    for item in catalog:
        code = item["code"]
        record = company if code == "sworn_declaration" else dossier
        path = ROOT + "/dossiers/" + record["id"]
        res = client.post(
            path + "/drafts",
            headers=headers,
            json={
                "code": code,
                "include_reference": True,
                "guided": code == "irl",
                "activity": "Montaje de estructuras" if code == "pts" else "",
            },
        )
        assert res.status_code == 200, res.text
        doc = res.json()
        selection = {"id": doc["id"], "revision": 1}
        assert (
            client.post(
                path + "/issue", headers=headers, json={"documents": [selection]}
            ).status_code
            == 422
        )
        content = doc["content"]
        content["header"] = "EJEMPLO · DATOS FICTICIOS · SIN VALIDEZ"
        examples = {
            "extra.representative_rut": rut(10000113),
            "extra.representative_name": "Ana Ejemplo",
            "extra.declaration_period": "2026-10",
            "extra.principal_company": "Mandante de ejemplo",
            "extra.principal_rut": rut(10000114),
            "extra.regulation_type": "RIHS",
            "extra.regulation_effective_date": "2026-10-01",
            "contract.kind": "plazo_fijo",
            "contract.service": "Montar perfiles metálicos y ejecutar las uniones de acuerdo con los planos del proyecto.",
            "contract.schedule": "Lunes a jueves de 08:00 a 17:30 y viernes de 08:00 a 14:30. Colación de 12:30 a 13:00, fuera de jornada.",
            "contract.payment_method": "transferencia a la cuenta indicada por la persona trabajadora",
            "extra.contract_city": "Concepción",
            "extra.employer_address": "Avenida Ficticia 145",
            "extra.employer_commune": "Concepción",
            "extra.employer_city": "Concepción",
            "extra.worker_address": "Pasaje Ficticio 28",
            "extra.worker_commune": "San Pedro de la Paz",
            "contract.renewal_count": "1",
            "event.pts_code": "PTS-MON-04",
            "event.technical_owner": "Ana Ejemplo, jefa de terreno",
            "event.control_references": "Plano M-04 rev. 2. Verificar segregación, estabilidad temporal y permiso de izaje con la supervisión antes de autorizar el frente.",
            "event.pts_scope": "Presentación y fijación de perfiles en el frente de montaje. Excluye soldadura en obra y trabajo fuera del área segregada.",
            "event.stop_conditions": "Detener si falla la segregación o la estabilidad temporal. La jefa de terreno verifica los controles antes de autorizar la reanudación.",
            "event.work_closeout": "La supervisión verifica el apriete y la estabilidad contra el plano y registra la liberación del frente en el acta de montaje.",
            "event.epp_delivered_by": "Luis Muñoz, encargado de bodega",
            "event.epp_reason": "Entrega inicial",
            "event.induction_company": "Mandante de ejemplo",
            "event.induction_duration": "45 minutos",
            "event.declaration_evidence": "Bitácora de accesos de octubre de 2026, revisada con corte al 31/10/2026.",
            "contract.original_ref": "Contrato CT-026, suscrito el 08/11/2026",
            "contract.origin": "Taller de prearmado, Av. Valle Claro 145, Concepción",
            "extra.representative_nationality": "Chilena",
            "extra.regulation_version": "RIHS rev. 3",
            "extra.regulation_reference": "RIHS-2026-03, ejemplar impreso",
            "event.pts_version": "2",
            "event.effective_start_date": "2026-11-10",
            "event.instructor": "Ana Ejemplo, supervisora",
            "event.work_front": "Frente de montaje simulado",
            "event.risk_matrix": "MIPER de ejemplo, rev. 3",
            "event.preventive_program": "Programa preventivo de ejemplo, rev. 1",
            "event.emergency_plan": "Plan simulado · alarma radial · ruta A · punto de encuentro norte",
            "event.hds_reference": "Casos simulados con HDS de muestra, rev. 3",
            "event.epp_specs": "Casco modelo CL-110 y lentes modelo CL-240. Referencias de certificación simuladas QA-110 y QA-240.",
            "contract.end": "2026-12-31",
            "contract.new_end": "2027-03-31",
            "extra.worker_birthdate": "1990-04-03",
            "event.epp_items": "1 Casco de Seguridad; 2 Lentes de Seguridad",
            "event.induction_topics": "Acceso por portería norte. Segregación de la zona de izaje. Alarma radial y evacuación por ruta A hasta el punto de encuentro norte.",
            "extra.employer_email": "ejemplo@example.org",
            "extra.employer_phone": "+56 9 0000 0000",
            "extra.worker_nationality": "Chilena",
            "extra.payment_frequency": "Mensual",
            "extra.site_address": "Av. Valle Claro 145, Concepción",
            "extra.specialty": "Montaje",
            "contract.declaration_reason": "Sin trabajadores en la obra durante el período señalado",
        }
        for field in item["fields"]:
            key = field["key"]
            if field["required"] and not content["values"].get(key):
                content["values"][key] = examples.get(
                    key, "2026-11-09" if field["type"] == "date" else "Ejemplo"
                )
        if code == "labor_contract":
            content["values"]["contract.end"] = examples["contract.end"]
            content["values"]["contract.schedule"] = "Ejemplo"
            bad = client.put(
                ROOT + "/drafts/" + doc["id"], headers=headers,
                json={"expected_revision": 1, "content": content},
            ).json()
            assert not bad["status"]["can_issue"]
            assert any(error.startswith("contract.schedule:") for error in bad["status"]["errors"])
            selection["revision"] = bad["revision"]
            content["values"]["contract.schedule"] = examples["contract.schedule"]
        if code == "irl":
            # Optional legacy metadata is not exposed in the guided form. Supply a
            # known plan explicitly to keep testing its preservation in the PDF.
            content["values"]["event.emergency_plan"] = examples["event.emergency_plan"]
            substances = next(block for block in content["blocks"] if block["section"] == SECTIONS["irl"][3])
            assert not content["values"].get("event.hds_reference")
            hds_example = (
                "Marcador industrial base agua QA-M14",
                "Rotulador de trazado base acuosa",
                "Mezcla acuosa pigmentada. Composición según la HDS del producto.",
                "Líquido pigmentado en envase con aplicador.",
                "Leve, según identificación del proveedor.",
                "Marcado temporal de piezas, con el envase cerrado al terminar.",
                "Consultar el apartado 8 de la HDS y la evaluación de exposición de la obra.",
                "Conservar en el envase original, cerrado y con identificación legible.",
                "Aplicar la selección de protección indicada en la evaluación del puesto y en la HDS.",
                "Seguir el apartado 4 de la HDS e informar a la supervisión.",
                "Verificar la etiqueta del proveedor antes de incorporar el producto al frente.",
                "HDS ficticia QA-M14, rev. 3. Los insumos de soldadura se identifican antes de habilitar trabajos en caliente.",
            )
            content["values"]["event.hds_reference"] = "Producto: Marcador industrial base agua QA-M14 | Fabricante: Proveedor sintético QA | Revisión: 3 | HDS: QA-M14"
            substances["text"] = "\n".join(
                f"{label}:\n{value}" for label, value in zip(PRODUCT, hds_example, strict=True)
            )
            content["values"]["event.date"] = "2026-11-09"
            content["values"]["event.effective_start_date"] = "2026-11-08"
            early = client.put(
                ROOT + "/drafts/" + doc["id"], headers=headers,
                json={"expected_revision": 1, "content": content},
            ).json()
            assert not early["status"]["can_issue"]
            assert any("antes de iniciar" in item for item in early["status"]["errors"])
            selection["revision"] = early["revision"]
            content["values"]["event.effective_start_date"] = examples["event.effective_start_date"]
        if code == "pts_receipt":
            options = client.get(path + "/issued-pts", headers=headers).json()
            assert options == [{"folio": pts_folio, "label": "PTS-MON-04 · rev. 2 · Montaje de estructuras"}]
            guided = client.post(path + "/drafts", headers=headers,
                                 json={"code": code, "guided": True})
            assert guided.status_code == 200, guided.text
            values = guided.json()["content"]["values"]
            assert values["event.pts_folio"] == pts_folio
            assert values["event.pts_version"] == "2"
            content["values"]["event.pts_folio"] = "folio-de-otro-documento"
            missing_pts = client.put(
                ROOT + "/drafts/" + doc["id"], headers=headers,
                json={"expected_revision": 1, "content": content},
            )
            assert missing_pts.status_code == 422
            content["values"]["event.pts_folio"] = pts_folio
            content["values"]["event.pts_version"] = "dato manual ajeno al PTS"
        changed = client.put(
            ROOT + "/drafts/" + doc["id"],
            headers=headers,
            json={"content": content, "expected_revision": selection["revision"]},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["status"]["can_issue"], (code, changed.json()["status"])
        assert (
            client.post(
                path + "/issue", headers=headers, json={"documents": [selection]}
            ).status_code
            == 409
        )
        selection["revision"] = changed.json()["revision"]
        res = client.post(
            path + "/issue", headers=headers, json={"documents": [selection]}
        )
        assert res.status_code == 200, (code, res.text)
        url = res.json()["url"]
        if code == "pts":
            pts_folio = res.json()["documents"][0]["id"]
        if code == "sworn_declaration":
            declaration = (doc["id"], changed.json()["content"], selection["revision"], path)
        raw = client.get(url)
        assert raw.status_code == 200
        from urllib.parse import unquote
        filename = res.json()["filename"]
        assert filename.endswith(".pdf")
        assert ("Empresa de ejemplo" if code == "sworn_declaration" else dossier["person_name"]) in filename
        assert filename in unquote(raw.headers["content-disposition"])
        assert client.delete(ROOT + "/drafts/" + doc["id"] +
            f"?expected_revision={selection['revision']}", headers=headers).status_code == 409
        assert client.delete(path + f"?expected_revision={record['revision']}", headers=headers).status_code == 409
        with fitz.open(stream=raw.content, filetype="pdf") as pdf:
            all_text = normalize("NFKC", "".join(page.get_text() for page in pdf))
            assert "GALANT" not in all_text and "Empresa de ejemplo" in all_text
            if code == "induction":
                assert "ejemplo@example.org" in all_text
            if code == "labor_contract":
                assert "Primera. Servicios y lugar de trabajo" in all_text
                assert "Lunes a jueves de 08:00 a 17:30" in all_text
                assert "$900.000 CLP" in all_text
                assert "Concepción" in all_text
                assert "Mandante de ejemplo" not in all_text
                assert "En representación de la empleadora" in all_text
                assert "Quinta. Asistencia, descansos y horas extraordinarias" in all_text
                assert "Sexta. Seguridad y salud en el trabajo" in all_text
                assert "Condiciones del contrato" not in all_text
            if code == "pts_receipt":
                assert pts_folio in all_text and "dato manual ajeno" not in all_text
            if code == "ppe_delivery":
                assert "Equipo de protección personal" in all_text
                assert pdf[0].search_for("Casco de Seguridad") and pdf[0].search_for("Lentes de Seguridad")
                for item, quantity in (("Casco de Seguridad", "1"), ("Lentes de Seguridad", "2")):
                    label = pdf[0].search_for(item)[0]
                    assert any(word[4] == quantity and word[0] > label.x1 and abs(word[1] - label.y0) < 2
                               for word in pdf[0].get_text("words"))
            if code == "pts":
                assert "Detención y reanudación" in all_text and "Verificación al cierre" in all_text
            if code == "irl":
                risk_pages = (sum(len(b["rows"]) - 1 for b in content["blocks"] if b["kind"] == "table") + 3) // 4
                assert len(pdf) == 7 + risk_pages
                assert "ANTECEDENTES DE LA FAENA" not in all_text.upper()
                assert "Grupo Sanguíneo" not in all_text
                assert "Inspección del Trabajo y a la SEREMI" in all_text.replace("\n", " ")
                assert "NORMAS GENERALES DE SEGURIDAD" in pdf[3 + risk_pages].get_text()
                assert "Plan simulado" in all_text
                assert "FIRMA TRABAJADOR" in pdf[-1].get_text()
            for page in pdf:
                text = page.get_text()
                assert "BORRADOR" not in text and "Folio" in text
                assert ("DPR-IRL-03" in text) == (code == "irl")
                assert abs(page.rect.height - 841.89) < 1 and abs(page.rect.width - 595.28) < 1
            if record is dossier:
                pages += len(pdf)
                batch.append(selection)
        assert (
            client.post(
                path + "/issue", headers=headers, json={"documents": [selection]}
            ).json()["url"]
            == url
        )
        if code == "irl":
            preview = client.get(
                ROOT + "/drafts/" + doc["id"] + f"/pdf?expected_revision={selection['revision']}"
            )
            with fitz.open(stream=preview.content, filetype="pdf") as proof:
                assert len(proof) == 7 + risk_pages
                assert all("Antecedentes de la faena" not in page.get_text() for page in proof)
                assert all("DPR-IRL-03" in page.get_text() for page in proof)
            irl_id, irl_content, irl_url, irl_bytes, irl_revision = (
                doc["id"],
                content,
                url,
                raw.content,
                selection["revision"],
            )
    path = ROOT + "/dossiers/" + dossier["id"] + "/issue"
    response = client.post(path, headers=headers, json={"documents": batch})
    assert response.status_code == 200, response.text
    url = response.json()["url"]
    from urllib.parse import unquote
    packet = client.get(url)
    assert packet.status_code == 200
    assert response.json()["filename"] == "Paquete de documentos - " + dossier["person_name"] + ".pdf"
    assert response.json()["filename"] in unquote(packet.headers["content-disposition"])
    with fitz.open(stream=packet.content, filetype="pdf") as pdf:
        assert len(pdf) == pages
    assert len(list(tmp_path.rglob("*.pdf"))) == 11
    declaration_id, declaration_content, declaration_revision, declaration_path = declaration
    declaration_content["values"]["extra.declaration_period"] = "2026-11"
    declaration_content["values"]["event.date"] = "2026-11-09"
    res = client.put(ROOT + "/drafts/" + declaration_id, headers=headers,
                     json={"content": declaration_content, "expected_revision": declaration_revision}).json()
    assert not res["status"]["can_issue"]
    declaration_content["values"]["event.date"] = "2026-12-01"
    res = client.put(ROOT + "/drafts/" + declaration_id, headers=headers,
                     json={"content": declaration_content, "expected_revision": res["revision"]}).json()
    assert res["status"]["can_issue"]
    conflict = client.post(declaration_path + "/issue", headers=headers,
                           json={"documents": [{"id": declaration_id, "revision": res["revision"]}]})
    assert conflict.status_code == 409 and "período" in conflict.text

    matrix = next(b for b in irl_content["blocks"] if b["kind"] == "table")
    matrix["rows"].pop()
    edited = client.put(
        ROOT + "/drafts/" + irl_id,
        headers=headers,
        json={"content": irl_content, "expected_revision": irl_revision},
    ).json()
    assert not edited["status"]["can_issue"]
    assert client.get(ROOT + "/drafts/" + irl_id + "/pdf").status_code == 422
    assert (
        client.post(
            path, headers=headers, json={"documents": [{"id": irl_id, "revision": irl_revision+1}]}
        ).status_code
        == 422
    )
    assert client.get(irl_url).content == irl_bytes
    other = login(client, "outside@example.cl")
    assert client.get(url).status_code == 404
    assert (
        client.post(path, headers=other, json={"documents": batch}).status_code == 404
    )


def test_guided_ppe_prints_empty_boxes_and_manual_signatures(env, tmp_path, monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    client, _ = env
    monkeypatch.setattr(settings(), "document_dir", tmp_path)
    headers = login(client, "a@example.cl")
    _, _, dossier, payload = setup_dossier(client, headers)
    payload["shared"].update(role="Soldador", event={"date": "2020-01-01", "epp_items": "8 cascos"})
    payload.update(dossier_id=dossier["id"], expected_revision=dossier["revision"])
    client.post("/api/v1/javiera/v166/dossiers", headers=headers, json=payload).raise_for_status()
    path = ROOT + "/dossiers/" + dossier["id"]
    draft = client.post(path + "/drafts", headers=headers, json={"code":"ppe_delivery","guided":True}).json()
    assert draft["status"]["can_issue"], draft["status"]
    values = draft["content"]["values"]
    assert values["event.date"] == datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
    assert "8 cascos" not in values["event.epp_items"]
    assert "[ ] Máscara de soldar" in values["event.epp_items"]
    values["event.epp_items"] += "\n[ ] Protector de cuello"
    saved = client.put(ROOT + "/drafts/" + draft["id"], headers=headers,
                       json={"expected_revision": 1, "content": draft["content"]}).json()
    result = client.post(path + "/issue", headers=headers, json={"documents": [
        {"id":draft["id"], "revision":saved["revision"]}]})
    assert result.status_code == 200, result.text
    with fitz.open(stream=client.get(result.json()["url"]).content, filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
        assert text.count("Firma del trabajador que recibe") == 1, text
        assert "Quien entrega" not in text and "Responsable de la entrega" not in text, text
        assert "Protector de cuello" in text, text
        assert text.count("[ ]") == len(values["event.epp_items"].splitlines()), text


def test_full_regulation_uses_company_identity_and_requires_scope_confirmation(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, dossier, _ = setup_dossier(client, headers, "Empresa de ejemplo")
    url = ROOT + "/dossiers/" + dossier["id"] + "/regulation"
    defaults = client.get(url, headers=headers)
    assert defaults.status_code == 200
    company = defaults.json()
    assert company["name"] == firm["name"]
    assert company["rut"]
    params = {
        "specialty": "Carpintería", "address": "Pasaje de muestra, Concepción",
        "email": "empresa@example.invalid", "administrator": "Organismo de ejemplo", "other_measures":"Canal confidencial QA",
        "complaint_contact":"Persona designada QA",
    }
    assert client.post(url + "/pdf", headers=headers, json=params).status_code == 422
    assert client.post(url + "/pdf", headers=headers, json={**params, "fewer_than_ten": True,
                       "name": "Otra empresa"}).status_code == 422
    pdf = client.post(url + "/pdf", headers=headers, json={**params, "fewer_than_ten": True})
    assert pdf.status_code == 200
    assert pdf.headers["cache-control"] == "no-store"
    with fitz.open(stream=pdf.content, filetype="pdf") as document:
        assert len(document) == 109
        assert company["name"] in document[0].get_text()
        assert document[71].get_text().count(params["complaint_contact"]) == 2
    assert client.get(ROOT + "/dossiers/nonexistent/regulation", headers=headers).status_code == 404

