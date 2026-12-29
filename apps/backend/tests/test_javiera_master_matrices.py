"""Editor maestro: datos reales, aislamiento y revisión de cambios por lote."""
from javiera_compat import env
from test_control_api import login
from app.javiera_v194_api import master_issues, catalog
from app.javiera_models import JavieraMatrix

URL = "/api/v1/javiera/v194/master-matrices"


def cell(payload, cargo, kind):
    return next(c for r in payload["roles"] if r["cargo"] == cargo
                for c in r["cells"] if c["kind"] == kind)


def change(cargo, kind, base, sections):
    return {"cargo": cargo, "kind": kind, "token": base["token"],
            "base_id": base["current"]["id"] if base["current"] else None,
            "sections": sections}


def test_real_diagnostics_and_no_implicit_approval(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    response = client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data["kinds"]) == {"IRL", "PTS", "PERFILES", "PUESTOS", "SUSTANCIAS"}
    assert len(data["roles"]) >= 25
    carp = cell(data, "CARPINTERO", "IRL")
    assert carp["current"]["status"] == "reference"
    assert len(carp["current"]["sections"]) == 13
    assert any("registro original 40" in issue and "riesgo" in issue for issue in carp["issues"])
    assert not carp["approved"]
    hds = cell(data, "PAISAJISTA", "SUSTANCIAS")
    assert hds["current"] is None
    assert hds["issues"]


def test_atomic_batch_and_optimistic_revision(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    data = client.get(URL, headers=headers).json()
    first = cell(data, "GASFITER", "PERFILES")
    second = cell(data, "PINTOR", "PERFILES")
    p1 = change("GASFITER", "PERFILES", first, ["Texto de prueba, no aprobado."])
    p2 = change("PINTOR", "PERFILES", second, ["Texto de prueba."])
    invalid = dict(p2, token="0" * 64)
    rejected = client.post(URL, headers=headers, json={"changes": [p1, invalid]})
    assert rejected.status_code == 409, rejected.text
    with sessions() as db:
        assert db.query(JavieraMatrix).count() == 0
    saved = client.post(URL, headers=headers, json={"changes": [p1, p2]})
    assert saved.status_code == 200, saved.text
    assert len(saved.json()["saved"]) == 2
    assert saved.json()["published"] is False
    with sessions() as db:
        assert {r.status for r in db.query(JavieraMatrix).all()} == {"draft"}
    refreshed = client.get(URL, headers=headers).json()
    again = cell(refreshed, "GASFITER", "PERFILES")
    assert again["current"]["sections"] == p1["sections"]
    assert again["approved"] is None
    assert again["variants"][0]["sections"] == first["current"]["sections"]
    assert client.post(URL, headers=headers, json={"changes": [p1]}).status_code == 409
    assert client.post(URL, headers=headers, json={"changes": [change("GASFITER", "PERFILES", again, p1["sections"])]}).json()["saved"] == []


def test_risk_diagnostics_are_structural_and_preserve_multiline():
    columns = ["Tarea", "Peligro", "Riesgo", "Medidas"]
    assert not master_issues("IRL", ["Tarea: A\nPeligro: B\nRiesgo: C\nMedidas: D\nsegunda línea"], columns)
    assert master_issues("IRL", ["Tarea: A\nPeligro: B\nRiesgo:\nMedidas: D"], columns) == ["Tarea 1: falta riesgo."]
    assert master_issues("IRL", ["Tarea: A"], columns)
    assert len(catalog()["rows"]) == 338


def test_native_source_prefers_approved_matrix_not_newer_draft(env):
    from app.javiera_native_matrix_source import overlay_native_catalog
    from app.javiera_studio_catalog import catalog_reference
    from app.models import User
    client, sessions = env
    login(client, "a@example.cl")
    with sessions() as db:
        user = db.query(User).filter_by(email="a@example.cl").one()
        baseline = catalog_reference()
        def add(revision, status, text):
            row = JavieraMatrix(org_id=user.org_id, kind="PERFILES", cargo="PINTOR",
                                revision=revision, sections=[text], status=status,
                                author_id=user.id, source="Prueba")
            db.add(row)
            db.flush()
            return row.id
        add(1, "draft", "Borrador sin autorización.")
        assert overlay_native_catalog(db, user.org_id, "irl", "PINTOR", baseline) is baseline
        approved = add(2, "approved", "Descripción aprobada para prueba.")
        add(3, "draft", "Edición posterior no aprobada.")
        source = overlay_native_catalog(db, user.org_id, "irl", "PINTOR", baseline)
        actual = [r for r in source["matrices"] if r["kind"] == "PERFILES" and r["cargo"] == "PINTOR"]
        assert len(actual) == 1 and actual[0]["sections"] == ["Descripción aprobada para prueba."]
        assert source["native_matrix_revisions"][0]["id"] == approved
        assert source["source_sha256"] != baseline["source_sha256"]
        assert any(r["kind"] == "IRL" and r["cargo"] == "PINTOR" for r in source["matrices"])
