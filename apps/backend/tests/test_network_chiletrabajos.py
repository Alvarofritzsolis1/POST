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
