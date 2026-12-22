import json
from io import BytesIO
from zipfile import ZipFile

from javiera_compat import env
from test_control_api import login
from test_javiera_v166 import setup_dossier

ROOT = "/api/v1/javiera/studio"


def test_export_admin_review_private_and_organization_scope(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    created = client.post(ROOT + "/dossiers/" + dossier["id"] + "/drafts", headers=headers,
                          json={"code": "irl"})
    assert created.status_code == 200
    url = ROOT + "/export"
    review = client.get(url + "?role=carpintero")
    assert review.status_code == 200 and "no-store" in review.headers["cache-control"]
    with ZipFile(BytesIO(review.content)) as z:
        assert "personas.json" not in z.namelist()
        assert len(json.loads(z.read("borradores.json"))) == 1
        assert all(r["cargo"] == "CARPINTERO" for r in json.loads(z.read("fuentes.json")))
        assert any(name.endswith("CARPINTERO/irl.json") for name in z.namelist())
        assert all("Persona Documental Sintética" not in z.read(name).decode() for name in z.namelist())
    assert client.get(url + "?full=true").status_code == 422
    internal = url + "?full=true&confirm=true"
    with ZipFile(BytesIO(client.get(internal).content)) as z:
        assert json.loads(z.read("personas.json"))[0]["name"] == "Persona Documental Sintética"
    login(client, "c@example.cl")
    assert client.get(internal).status_code == 403
    login(client, "outside@example.cl")
    with ZipFile(BytesIO(client.get(internal).content)) as z:
        for key in ("personas", "empresas", "expedientes", "borradores"):
            assert json.loads(z.read(key + ".json")) == []
