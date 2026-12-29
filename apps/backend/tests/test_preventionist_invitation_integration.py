"""Integration checks on the production router, not the legacy compatibility app."""
from test_control_api import env, login
from app.javiera_records import history_identity
from app.security import hash_password, verify_password
import pytest

VIEW, ISSUE, FORMATS = "javiera_view", "javiera_issue", "javiera_formats"


def test_password_minimum():
    with pytest.raises(ValueError):
        hash_password("12345")
    value = hash_password("abc123")
    assert verify_password("abc123", value)
    assert not verify_password("abc124", value)


def test_snapshot_identity():
    assert history_identity({"content": {"values": {"worker.name": "Ana Pérez", "worker.rut": "1-9",
        "employer.name": "Empresa", "employer.rut": "2-7", "site.name": "Obra"}}}) == {
            "person_name":"Ana Pérez","person_rut":"1-9","company_name":"Empresa","company_rut":"2-7","site_name":"Obra"}
    assert history_identity({"data":{"worker":{"name":"Histórico"},"employer":{"name":"Contratista"}}})["person_name"] == "Histórico"
    assert history_identity(None)["company_name"] == ""
    assert history_identity({"content":"invalid","data":"invalid"})["site_name"] == ""


def test_invited_preventionist_and_permission_changes(env):
    client, _ = env
    admin = login(client, "a@example.cl")
    options = client.get("/api/v1/network/users/options", headers=admin)
    assert options.status_code == 200
    assert {x["id"] for x in options.json()["permissions"]["preventionist"]} == {VIEW, ISSUE, FORMATS}
    invalid = client.post("/api/v1/network/users", headers=admin, json={
        "name":"Prevención", "email":"invalid-prev@example.cl", "role":"preventionist", "permissions":[ISSUE]})
    assert invalid.status_code == 422, invalid.text
    created = client.post("/api/v1/network/users", headers=admin, json={
        "name":"Prevención", "email":"prevencion@example.cl", "role":"preventionist", "permissions":[VIEW]})
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["user"]["permissions"] == [VIEW]
    token = row["activation_path"].split("=", 1)[1]
    assert client.post("/api/v1/auth/network-password",json={"token":token,"password":"abc12"}).status_code == 422
    assert client.post("/api/v1/auth/network-password",json={"token":token,"password":"abc123"}).status_code == 200
    assert client.post("/api/v1/auth/network-password",json={"token":token,"password":"abc123"}).status_code == 400
    def enter():
        result = client.post("/api/v1/auth/login",json={"email":"prevencion@example.cl","password":"abc123"})
        assert result.status_code == 200, result.text
        return {"X-CSRF-Token":client.cookies["galant_post_csrf"]}
    def grants(permissions):
        headers = login(client, "a@example.cl")
        result = client.patch("/api/v1/network/users/"+row["user"]["id"],headers=headers,json={
            "name":"Prevención","title":"","role":"preventionist","enabled":True,"permissions":permissions})
        assert result.status_code == 200, result.text
    enter()
    assert client.get("/api/v1/javiera/studio/catalog").status_code == 200
    assert client.get("/api/v1/javiera/v166/history").status_code == 200
    assert client.get("/api/v1/javiera/v166/history?page=0").status_code == 422
    assert client.get("/api/v1/javiera/v166/sources").status_code == 403
    assert client.get("/api/v1/javiera/v194/master-matrices").status_code == 403
    assert client.get("/api/v1/network/users").status_code == 403
    assert client.get("/api/v1/ops/sites").status_code == 403
    grants([VIEW, ISSUE])
    headers = enter()
    assert client.get("/api/v1/javiera/v166/sources").status_code == 200
    assert client.get("/api/v1/javiera/v194/master-matrices").status_code == 403
    assert client.post("/api/v1/javiera/studio/contractor-induction/worksites",headers=headers,json={
        "name":"No autorizada"}).status_code == 403
    grants([VIEW, FORMATS])
    enter()
    assert client.get("/api/v1/javiera/v194/master-matrices").status_code == 200
    assert client.get("/api/v1/javiera/v166/sources").status_code == 403
    assert client.get("/api/v1/admin/profile").status_code == 403
    grants([])
    enter()
    assert client.get("/api/v1/javiera/studio/catalog").status_code == 403
    assert client.get("/api/v1/auth/me").status_code == 200
