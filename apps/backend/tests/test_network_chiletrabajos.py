from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import network_chiletrabajos_api as api


def offer(**changes):
    return api.Offer.model_validate({
        "version": 4, "confirmed": True, "titulo": "Carpintero de obra", "empresa": "Empresa Ejemplo",
        "email": "vacantes@example.cl", "ubicacion": "Santiago", "categoria": "Operarios",
        "vacantes": 1, "tipo_trabajo": "Full-time", "confidencial": "No",
        "descripcion": "Trabajos de carpintería de obra.", **changes,
    })


def test_browser_access_is_limited_to_the_configured_organization(monkeypatch):
    config = SimpleNamespace(chiletrabajos_org_id="owner", chiletrabajos_worker_url="http://worker:8767",
                             chiletrabajos_worker_token="local-test-token" * 3)
    monkeypatch.setattr(api, "settings", lambda: config)
    assert api.configuration(SimpleNamespace(org_id="owner")) is config
    assert api.configuration(SimpleNamespace(org_id="outside")) is None


def test_publication_forwards_only_validated_offer_and_rejects_stale_request(monkeypatch):
    req = SimpleNamespace(version=4, state="published", search_outcome=None)
    monkeypatch.setattr(api, "scoped", lambda *args: req)
    calls = []

    def worker(_user, path, data, timeout):
        calls.append((path, data))
        return {"state": "verification_pending"}

    monkeypatch.setattr(api, "worker", worker)
    with pytest.raises(HTTPException) as stale:
        api.publish("solicitud-1", offer(version=3), None, None)
    assert stale.value.status_code == 409
    with pytest.raises(HTTPException) as fake:
        api.publish("solicitud-1", offer(titulo="Vacante ficticia"), None, None)
    assert fake.value.status_code == 422
    assert not calls
    assert api.publish("solicitud-1", offer(), None, None) == {"state": "verification_pending"}
    assert calls[0][0] == "/publish"
    assert calls[0][1]["id"] == "solicitud-1"
    assert calls[0][1]["offer"]["ocultar_email"] == "Si"
    assert "version" not in calls[0][1]["offer"]


def test_local_channel_scope_auth_and_busy(tmp_path, monkeypatch):
    import json
    import socketserver
    from http.server import BaseHTTPRequestHandler
    from threading import Thread

    monkeypatch.setattr(api, "SOURCE_COMMIT", "unbuilt")
    monkeypatch.setattr(api, "HELD_CHILETRABAJOS_COMMIT", "")
    path = str(tmp_path / "worker.sock")
    monkeypatch.setattr(api, "SOCKET_PATH", path)
    owner = SimpleNamespace(org_id="owner")
    config = SimpleNamespace(chiletrabajos_org_id="owner", chiletrabajos_worker_url=api.SOCKET_URL,
                             chiletrabajos_worker_token="local-test-token" * 3)
    monkeypatch.setattr(api, "settings", lambda: config)
    assert api.configuration(SimpleNamespace(org_id="outside")) is None
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requests.append((self.path, self.headers["Authorization"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"state":"not_connected"}')

        def do_POST(self):
            requests.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(409)
            self.end_headers()

    with socketserver.UnixStreamServer(path, Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert api.worker(owner, "/status") == {"state": "not_connected"}
            with pytest.raises(HTTPException) as busy:
                api.worker(owner, "/login/open", {})
            assert busy.value.status_code == 409
            assert requests == [("/status", "Bearer " + config.chiletrabajos_worker_token), ("/login/open", {})]
        finally:
            server.shutdown()
            thread.join()
    with pytest.raises(HTTPException) as unavailable:
        api.worker(owner, "/status")
    assert unavailable.value.status_code == 502
    config.chiletrabajos_worker_url = "unix:///another/socket"
    assert api.configuration(owner) is None


def test_revision_mismatch_blocks_publication_even_with_old_worker(monkeypatch):
    monkeypatch.setattr(api, "SOURCE_COMMIT", "a" * 40)
    monkeypatch.setattr(api, "HELD_CHILETRABAJOS_COMMIT", "")
    calls = []
    revision = {}

    def exchange(user, path, data=None, timeout=8):
        calls.append((path, data))
        return revision if path == "/revision" else {"state": "verification_pending"}

    monkeypatch.setattr(api, "_exchange", exchange)
    for metadata in ({}, {"build": "b" * 40}, {"state": "outdated"}):
        revision = metadata
        assert api.worker(None, "/publish", {"id": "qa"}) == {"state": "outdated"}
    assert calls == [("/revision", None)] * 3
    revision = {"build": "a" * 40}
    assert api.worker(None, "/verify", {"id": "qa"})["state"] == "verification_pending"
    assert calls[-1] == ("/verify", {"id": "qa", "build": "a" * 40})


def test_retry_requires_timestamp_and_stays_outside_portal_payload(monkeypatch):
    req = SimpleNamespace(version=4, state="published", search_outcome=None)
    monkeypatch.setattr(api, "scoped", lambda *args: req)
    monkeypatch.setattr(api, "worker", lambda user, path, data, timeout: data)
    with pytest.raises(ValueError):
        offer(retryOf="unknown")
    timestamp = "2026-12-18T15:42:00.000Z"
    command = api.publish("qa", offer(retryOf=timestamp), None, None)
    assert command["retryOf"] == timestamp
    assert "retryOf" not in command["offer"]


def test_independent_javiera_release_keeps_exact_worker_revision(monkeypatch):
    api_commit = "a" * 40
    held_commit = "b" * 40
    monkeypatch.setattr(api, "SOURCE_COMMIT", api_commit)
    monkeypatch.setattr(api, "HELD_CHILETRABAJOS_COMMIT", held_commit)
    calls = []
    active_commit = held_commit

    def exchange(user, path, data=None, timeout=8):
        calls.append((path, data))
        return {"build": active_commit} if path == "/revision" else {"state": "verification_pending"}

    monkeypatch.setattr(api, "_exchange", exchange)
    assert api.worker(None, "/publish", {"id": "qa"}) == {"state": "verification_pending"}
    assert calls == [("/revision", None), ("/publish", {"id": "qa", "build": held_commit})]

    calls.clear()
    active_commit = api_commit
    assert api.worker(None, "/verify", {"id": "qa"}) == {"state": "outdated"}
    assert calls == [("/revision", None)]
