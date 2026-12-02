"""Pruebas de seguridad, idempotencia y publicación sin contacto real con Meta."""
import base64
from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image
from urllib.error import HTTPError, URLError

from app.config import settings
from app.network_facebook import meta_http_error, process_next
from app.models import utcnow
from app.network_models import NetworkFacebookPost
from app.network_service import today

from test_network import network, request_body  # reutilizar fixture pública Red de Obras


def _enable(monkeypatch):
    monkeypatch.setenv("FACEBOOK_AUTOPUBLISH_ENABLED", "true")
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "1489275590928529")
    monkeypatch.setenv("FACEBOOK_PAGE_TOKEN", "token_sintetico_no_real")
    settings.cache_clear()



def _visual(body):
    """JPG sintético verificado; sin contenido privado ni acceso real a Meta."""
    image = Image.new("RGB", (1080, 1350), "#0f4048")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    body["publish_to_facebook"] = True
    body["public_location"] = "San Pedro de la Paz, Biobío"
    body["poster_data"] = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    return body


def test_social_art_requires_explicit_area_and_jpg(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = request_body(n)
    body["publish_to_facebook"] = True
    missing_location = n["send"](n["admin"], "/requirements", body)
    assert missing_location.status_code == 422
    assert "sector aproximado" in missing_location.text

    body["public_location"] = "San Pedro de la Paz, Biobío"
    missing_photo = n["send"](n["admin"], "/requirements", body)
    assert missing_photo.status_code == 422
    assert "fotografía" in missing_photo.text

    body = _visual(body)
    body["public_location"] = "Brisas de Junquillar"
    internal_name = n["send"](n["admin"], "/requirements", body)
    assert internal_name.status_code == 422
    assert "nombre de la obra" in internal_name.text

    body["public_location"] = "San Pedro de la Paz, Biobío"
    created = n["send"](n["admin"], "/requirements", body)
    assert created.status_code == 201, created.text
    public_art = n["a"].get("/api/v1/network/requirements/" + created.json()["id"] + "/poster")
    assert public_art.status_code == 200
    assert public_art.headers["content-type"].startswith("image/jpeg")
    assert n["b"].get("/api/v1/network/requirements/" + created.json()["id"] + "/poster").status_code == 403
    catalog = n["send"](n["a"], "/catalog", method="GET").json()
    site = next(s for s in catalog["sites"] if s["id"] == body["site_id"])
    assert not site["public_location"]


def test_facebook_publishes_once_updates_and_deletes(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = _visual(request_body(n, items=2))
    created = n["send"](n["admin"], "/requirements", body)
    assert created.status_code == 201, created.text
    req = created.json()
    assert req["facebook"]["state"] == "pending"
    assert req["poster_available"] is True
    calls = []

    def photo(page_id, token, message, poster_path, org_id):
        calls.append(("PHOTO", page_id, message))
        assert token == "token_sintetico_no_real"
        assert "Observación privada de la obra" not in message
        assert req["site"] not in message
        assert "San Pedro de la Paz" in message
        return {"post_id": "1489275590928529_99887766"}

    def graph(method, path, token, message=None):
        calls.append((method, path, message))
        return {"success": True}

    monkeypatch.setattr("app.network_facebook.graph_photo_post", photo)
    monkeypatch.setattr("app.network_facebook.graph_request", graph)
    assert process_next(n["Session"]) is True
    assert process_next(n["Session"]) is False
    assert len(calls) == 1
    current = n["a"].get("/api/v1/network/requirements/" + req["id"]).json()
    assert current["facebook"]["state"] == "published"
    assert current["facebook"]["post_url"]
    # Sincronizar un aviso confirmado conserva su ID y no envía otra operación.
    sync = n["send"](n["admin"], "/requirements/" + req["id"] + "/facebook/sync")
    assert sync.status_code == 200
    assert sync.json()["state"] == "published"
    assert not process_next(n["Session"])
    assert len(calls) == 1

    monkeypatch.setenv("FACEBOOK_PAGE_ID", "9999999999999999")
    settings.cache_clear()
    assert n["send"](n["admin"], "/requirements/" + req["id"] + "/facebook/sync").status_code == 409
    assert n["send"](n["admin"], "/requirements/" + req["id"] + f'?version={current["version"]}',
                     method="DELETE").status_code == 409
    assert not process_next(n["Session"])
    _enable(monkeypatch)

    edit = request_body(n, items=2)
    edit.update({"publish_to_facebook": True,
                 "public_location": "San Pedro de la Paz, Biobío",
                 "version": current["version"], "reason": "Cambio de fecha",
                 "title": "Carpinteros para terminaciones, segunda etapa",
                 "start_date_pending": True})
    replace_photo = dict(edit, poster_data=body["poster_data"])
    rejected = n["send"](n["admin"], "/requirements/" + req["id"], replace_photo, "PUT")
    assert rejected.status_code == 409
    updated = n["send"](n["admin"], "/requirements/" + req["id"], edit, "PUT")
    assert updated.status_code == 200, updated.text
    assert process_next(n["Session"]) is True
    assert not process_next(n["Session"])
    assert len(calls) == 2
    assert calls[-1][:2] == ("POST", "/1489275590928529_99887766")
    assert "Inicio estimado" not in calls[-1][2]

    cancel = request_body(n, items=2)
    cancel.update({"publish_to_facebook": True,
                   "state": "cancelled", "version": updated.json()["version"],
                   "reason": "Partida cancelada"})
    response = n["send"](n["admin"], "/requirements/" + req["id"], cancel, "PUT")
    assert response.status_code == 200, response.text
    assert process_next(n["Session"]) is True
    assert calls[-1][:2] == ("DELETE", "/1489275590928529_99887766")
    assert n["a"].get("/api/v1/network/requirements/" + req["id"]).json()["facebook"]["state"] == "deleted"


def test_facebook_ambiguous_response_requires_manual_review(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = request_body(n)
    _visual(body)
    created = n["send"](n["admin"], "/requirements", body)
    assert created.status_code == 201
    req_id = created.json()["id"]

    def lost_response(*_args, **_kwargs):
        raise URLError("Simulación de respuesta perdida")

    monkeypatch.setattr("app.network_facebook.graph_photo_post", lost_response)
    assert process_next(n["Session"])
    assert not process_next(n["Session"])
    state = n["a"].get("/api/v1/network/requirements/" + req_id).json()["facebook"]
    assert state["state"] == "uncertain"
    # Impide reintentar una petición que pudo haberse procesado.
    assert n["send"](n["admin"], "/requirements/" + req_id + "/facebook/sync").status_code == 409
    # Un residente tampoco puede forzar la publicación.
    assert n["send"](n["a"], "/requirements/" + req_id + "/facebook/sync").status_code == 403


def test_facebook_off_by_default(network):
    n = network
    assert settings().facebook_autopublish_enabled is False
    req = n["send"](n["a"], "/requirements", request_body(n))
    assert req.status_code == 201
    assert req.json()["facebook"]["state"] == "disabled"
    with n["Session"]() as db:
        assert db.query(NetworkFacebookPost).count() == 0


def test_facebook_opt_out_never_creates_external_job(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = request_body(n)
    # Omitir la intención de difusión mantiene la solicitud dentro de GALANT.
    created = n["send"](n["a"], "/requirements", body)
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["publish_to_facebook"] is False
    assert data["facebook"]["state"] == "not_selected"
    with n["Session"]() as db:
        assert db.query(NetworkFacebookPost).count() == 0
    assert process_next(n["Session"]) is False


def test_facebook_can_be_disabled_on_an_existing_post(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    created = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert created.status_code == 201, created.text
    req_id = created.json()["id"]
    calls = []
    monkeypatch.setattr("app.network_facebook.graph_photo_post", lambda *args: calls.append("PHOTO") or {"post_id": "1489275590928529_445566"})
    monkeypatch.setattr("app.network_facebook.graph_request", lambda method, path, token, message=None: calls.append((method, path)) or {"success": True})
    assert process_next(n["Session"])
    current = n["a"].get("/api/v1/network/requirements/" + req_id).json()
    edit = request_body(n)
    edit.update({"publish_to_facebook": False, "version": current["version"],
                 "reason": "Desactivar difusión externa"})
    updated = n["send"](n["admin"], "/requirements/" + req_id, edit, "PUT")
    assert updated.status_code == 200, updated.text
    assert process_next(n["Session"])
    assert calls == ["PHOTO", ("DELETE", "/1489275590928529_445566")]


def test_galancito_local_writes_only_hook_for_selected_automatic_ad(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    monkeypatch.setenv("FACEBOOK_AI_PROVIDER", "ollama")
    monkeypatch.setenv("GALANCITO_LOCAL_AI_ENABLED", "true")
    monkeypatch.setenv("FACEBOOK_AI_AD_ENABLED", "true")
    settings.cache_clear()
    made = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert made.status_code == 201, made.text
    calls = []
    monkeypatch.setattr("app.network_facebook.graph_photo_post",
                        lambda page, token, msg, path, org: calls.append(msg) or {"post_id": "1489275590928529_909090"})
    assert process_next(n["Session"]) is True
    assert len(calls) == 1
    assert "Dotación estimada:" not in calls[0]
    assert "Inicio estimado:" in calls[0]
    assert "Convocatoria sujeta a evaluación" in calls[0]
    assert "San Pedro de la Paz" in calls[0]
    settings.cache_clear()


def test_galancito_local_auto_ad_falls_back_without_hallucinations(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    monkeypatch.setenv("FACEBOOK_AI_PROVIDER", "ollama")
    monkeypatch.setenv("GALANCITO_LOCAL_AI_ENABLED", "true")
    monkeypatch.setenv("FACEBOOK_AI_AD_ENABLED", "true")
    settings.cache_clear()
    assert n["send"](n["admin"], "/requirements", _visual(request_body(n))).status_code == 201
    content = []
    monkeypatch.setattr("app.network_facebook.graph_photo_post",
                        lambda page, token, msg, path, org: content.append(msg) or {"post_id": "1489275590928529_737373"})
    assert process_next(n["Session"]) is True
    assert content[0].startswith("¡Buscamos contratistas de ")
    assert "$2000000" not in content[0]
    settings.cache_clear()


def test_meta_400_shows_safe_permission_diagnostic_without_leaking_tokens():
    body = (b'{"error":{"code":200,"error_subcode":123,'
            b'"message":"access_token=private_secret_should_never_appear",'
            b'"fbtrace_id":"Trace_abcd123"}}')
    exc = HTTPError("https://graph.facebook.com/ignored", 400, "Bad Request",
                    {}, BytesIO(body))
    message = meta_http_error(exc)
    assert "HTTP 400" in message
    assert "código Meta 200" in message
    assert "pages_manage_posts" in message
    assert "Trace_abcd123" in message
    assert "private_secret_should_never_appear" not in message


def test_meta_token_expired_has_specific_recovery_hint():
    exc = HTTPError("https://graph.facebook.com/ignored", 400, "Bad Request",
                    {}, BytesIO(b'{"error":{"code":190,"message":"secret"}}'))
    message = meta_http_error(exc)
    assert "Token inválido o vencido" in message
    assert "secret" not in message


def test_facebook_center_shows_confirmed_publications_not_false_not_queued(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    created = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert created.status_code == 201, created.text
    req_id = created.json()["id"]
    monkeypatch.setattr("app.network_facebook.graph_photo_post",
                        lambda *args: {"post_id": "1489275590928529_321987"})
    assert process_next(n["Session"])
    result = n["send"](n["admin"], "/facebook/center", method="GET")
    assert result.status_code == 200, result.text
    payload = result.json()
    published = [r for r in payload["publications"] if r["requirement_id"] == req_id]
    assert len(published) == 1
    assert published[0]["state"] == "published"
    assert published[0]["post_url"] == "https://www.facebook.com/1489275590928529_321987"
    assert payload["counts"]["published_ads"] >= 1
    assert not [r for r in payload["pending_ads"] if r["requirement_id"] == req_id]
    assert n["send"](n["a"], "/facebook/center", method="GET").status_code == 403


def test_meta_400_in_worker_sets_actionable_failed_status(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    created = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert created.status_code == 201

    def denied(*args, **kwargs):
        raise HTTPError("https://graph.facebook.com/ignored", 400, "Bad Request",
                        {}, BytesIO(b'{"error":{"code":200,"message":"private"}}'))

    monkeypatch.setattr("app.network_facebook.graph_photo_post", denied)
    assert process_next(n["Session"])
    requirement = n["send"](n["admin"], "/requirements/" + created.json()["id"], method="GET")
    assert requirement.status_code == 200
    status = requirement.json()["facebook"]
    assert status["state"] == "failed"
    assert "pages_manage_posts" in status["error"]
    assert "private" not in status["error"]


def test_resident_sends_to_management_and_admin_approves_exact_notice(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = _visual(request_body(n))
    body.update(description="Instalación de puertas interiores.", public_summary="Instalación de puertas interiores.",
                start_date_pending=True)
    assert n["send"](n["a"], "/requirements", body).status_code == 403
    body["publish_to_facebook"] = False
    created = n["send"](n["a"], "/requirements", body)
    assert created.status_code == 201, created.text
    req = created.json()
    assert req["facebook"]["state"] == "not_selected"
    assert req["poster_available"]
    assert not process_next(n["Session"])

    center = n["send"](n["admin"], "/facebook/center", method="GET").json()
    assert any(ad["requirement_id"] == req["id"] and ad["state"] == "review" for ad in center["pending_ads"])

    preview_data = {field: body[field] for field in ("site_id", "specialty", "public_location", "public_summary")}
    private_preview = dict(preview_data, public_location="BRISÁS DE JUNQUILLAR")
    assert n["send"](n["a"], "/requirements/public-preview", private_preview).status_code == 422
    preview_data["requirement_id"] = req["id"]
    assert n["send"](n["b"], "/requirements/public-preview", preview_data).status_code == 403
    unsupported = dict(preview_data, public_summary="Instalación de 45 puertas.")
    assert n["send"](n["admin"], "/requirements/public-preview", unsupported).status_code == 422
    preview = n["send"](n["a"], "/requirements/public-preview", preview_data)
    assert preview.status_code == 200, preview.text
    caption = preview.json()["caption"]
    assert "Instalación de puertas interiores." in caption
    assert all(value not in caption for value in ("Dotación", "Inicio estimado", req["site"], body["title"]))

    url = "/requirements/" + req["id"] + "/facebook/publish"
    approval = {"version": req["version"], "public_location": body["public_location"],
                "public_summary": body["public_summary"], "approved_caption": caption}
    assert n["send"](n["a"], url, approval).status_code == 403
    assert n["send"](n["admin"], url, dict(approval, approved_caption="Texto antiguo")).status_code == 409
    changed_location = dict(approval, public_location="Talcahuano",
                            approved_caption=caption.replace(body["public_location"], "Talcahuano"))
    assert n["send"](n["admin"], url, changed_location).status_code == 422
    accepted = n["send"](n["admin"], url, approval)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["facebook"]["state"] == "pending"
    assert not accepted.json()["facebook"]["post_url"]
    assert n["send"](n["admin"], url, approval).status_code == 409

    changed = dict(body, version=accepted.json()["version"], reason="Cambiar oficio", specialty="Pintura",
                   poster_data="", publish_to_facebook=True)
    assert n["send"](n["admin"], "/requirements/" + req["id"], changed, "PUT").status_code == 409
    sent = []

    def graph_photo(page, token, message, path, org):
        sent.append(message)
        return {"post_id": "1489275590928529_123456"}

    monkeypatch.setattr("app.network_facebook.graph_photo_post", graph_photo)
    assert process_next(n["Session"])
    assert not process_next(n["Session"])
    assert sent == [caption]
    detail = n["send"](n["a"], "/requirements/" + req["id"], method="GET")
    assert detail.json()["facebook"]["state"] == "published"


@pytest.mark.parametrize("outcome", ["http_502", "invalid_id", "worker_interrupted"])
def test_facebook_uncertain_outcome_preserves_history_and_blocks_retry(network, monkeypatch, outcome):
    n = network
    _enable(monkeypatch)
    created = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert created.status_code == 201, created.text
    base = "/requirements/" + created.json()["id"]
    calls = []

    def graph_photo(*args):
        calls.append(args)
        if outcome == "http_502":
            raise HTTPError("https://graph.facebook.com/ignored", 502, "Proxy error", {}, None)
        return {"post_id": "respuesta sin identificador"}

    monkeypatch.setattr("app.network_facebook.graph_photo_post", graph_photo)
    if outcome == "worker_interrupted":
        with n["Session"].begin() as db:
            job = db.query(NetworkFacebookPost).one()
            job.state = "sending"
            job.updated_at = utcnow() - timedelta(minutes=6)
        assert not process_next(n["Session"])
        assert calls == []
    else:
        assert process_next(n["Session"])
        assert len(calls) == 1

    with n["Session"]() as db:
        job = db.query(NetworkFacebookPost).one()
        assert job.state == "uncertain"
        assert job.post_id is None
    assert n["send"](n["admin"], base + "/facebook/sync").status_code == 409
    assert not process_next(n["Session"])


def test_facebook_keeps_pending_approval_immutable_when_connection_is_disabled(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    body = _visual(request_body(n))
    created = n["send"](n["admin"], "/requirements", body)
    assert created.status_code == 201, created.text
    req = created.json()
    base = "/requirements/" + req["id"]

    monkeypatch.setenv("FACEBOOK_AUTOPUBLISH_ENABLED", "false")
    settings.cache_clear()
    state = n["send"](n["admin"], base, method="GET").json()["facebook"]
    assert not state["enabled"]
    assert state["state"] == "pending"
    changed = dict(body, specialty="Pintura", version=req["version"], reason="Cambiar oficio", poster_data="")
    assert n["send"](n["admin"], base, changed, "PUT").status_code == 409
    assert n["send"](n["admin"], base + f'?version={req["version"]}', method="DELETE").status_code == 409
    _enable(monkeypatch)
    posts = []

    def publish(page, token, message, path, org_id):
        posts.append(message)
        return {"post_id": "1489275590928529_123456"}

    monkeypatch.setattr("app.network_facebook.graph_photo_post", publish)
    assert process_next(n["Session"])
    assert not process_next(n["Session"])
    assert len(posts) == 1 and "carpintería" in posts[0]


def test_summary_writer_never_receives_private_site_or_contact_fields(network, monkeypatch):
    n = network
    calls = []
    monkeypatch.setattr("app.network_api.draft_summary", lambda *args, **kwargs: calls.append(kwargs))
    body = {"site_id": n["sites"][0], "specialty": "Pintura", "description": "Pintura exterior de rejas."}
    route = "/requirements/summary-suggestion"
    assert n["send"](n["a"], route, dict(body, specialty="BriSás de Junquillar")).status_code == 422
    assert n["send"](n["a"], route, dict(body, description="Llamar al teléfono privado de obra")).status_code == 422
    assert calls == []


def test_review_without_public_assets_return_and_resubmit_same_requirement(network, monkeypatch):
    from app.network_models import NetworkMembership, NetworkNotification

    n = network
    _enable(monkeypatch)
    body = request_body(n)
    body["review_requested"] = True
    made = n["send"](n["a"], "/requirements", body)
    assert made.status_code == 201, made.text
    req = made.json()
    root = "/requirements/" + req["id"]

    def pending_ids():
        return {ad["requirement_id"] for ad in n["send"](n["admin"], "/facebook/center", method="GET")
                .json()["pending_ads"]}

    assert req["id"] in pending_ids()
    payload = {"version": req["version"], "reason": "  Indica las superficies disponibles.  "}
    assert n["send"](n["a"], root + "/return", payload).status_code == 403
    assert n["send"](n["admin"], root + "/return", dict(payload, reason="   ")).status_code == 422
    returned = n["send"](n["admin"], root + "/return", payload)
    assert returned.status_code == 200, returned.text
    assert returned.json()["state"] == "draft"
    assert req["id"] not in pending_ids()
    assert n["send"](n["admin"], root + "/return", payload).status_code == 409

    with n["Session"].begin() as db:
        db.add(NetworkMembership(user_id=n["b_user"]["id"], site_id=n["sites"][0],
                                 assigned_by=n["a_user"]["id"]))
        notifications = db.query(NetworkNotification).filter_by(resource_id=req["id"]).all()
        assert any(note.user_id == n["a_user"]["id"] and "devuelta" in note.title for note in notifications)
    assert n["send"](n["b"], root, method="GET").status_code == 404
    others = n["send"](n["b"], "/requirements", method="GET").json()["rows"]
    assert req["id"] not in {other["id"] for other in others}
    resident_view = n["send"](n["a"], root, method="GET").json()
    assert resident_view["return_reason"] == "Indica las superficies disponibles."
    edit = dict(body, version=resident_view["version"], description="Pintura exterior de fachadas.")
    # The established full editor omits this specification on older clients.
    edit.pop("review_requested")
    submitted = n["send"](n["a"], root, edit, "PUT")
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["id"] == req["id"]
    assert submitted.json()["return_reason"] == ""
    assert req["id"] in pending_ids()
    history_url = "/history/" + req["id"]
    owner_history = n["send"](n["a"], history_url, method="GET")
    peer_history = n["send"](n["b"], history_url, method="GET")
    assert owner_history.status_code == peer_history.status_code == 200
    assert any(row["reason"] == "Indica las superficies disponibles." for row in owner_history.json()["rows"])
    assert all(row["title"] != "Solicitud devuelta" for row in peer_history.json()["rows"])
    assert not process_next(n["Session"])


def test_manual_registration_validates_link_and_stays_out_of_queue(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    made = n["send"](n["a"], "/requirements", request_body(n))
    req = made.json()
    root = "/requirements/" + req["id"]
    local_link = "https://www.facebook.com/1489275590928529/posts/654321"
    payload = {"version": req["version"], "url": local_link}
    assert n["send"](n["a"], root + "/facebook/register", payload).status_code == 403
    invalid = dict(payload, url="https://www.facebook.com.ejemplo.invalid/1489275590928529_654321")
    assert n["send"](n["admin"], root + "/facebook/register", invalid).status_code == 422
    monkeypatch.setenv("FACEBOOK_AUTOPUBLISH_ENABLED", "false")
    settings.cache_clear()
    saved = n["send"](n["admin"], root + "/facebook/register", payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["facebook"]["state"] == "registered"
    assert saved.json()["facebook"]["post_url"] == "https://www.facebook.com/1489275590928529_654321"
    assert not saved.json()["publish_to_facebook"]
    with n["Session"]() as db:
        job = db.query(NetworkFacebookPost).one()
        detail_url = "/facebook/publications/" + job.id
    detail = n["send"](n["admin"], detail_url, method="GET")
    assert detail.status_code == 200, detail.text
    assert detail.json()["state"] == "registered"
    assert detail.json()["permalink_url"] == saved.json()["facebook"]["post_url"]
    assert n["send"](n["admin"], detail_url + "/edit", {"message": "No editar"}).status_code == 409
    second = n["send"](n["a"], "/requirements", request_body(n)).json()
    duplicate = n["send"](n["admin"], "/requirements/" + second["id"] + "/facebook/register",
                           dict(payload, version=second["version"]))
    assert duplicate.status_code == 409
    _enable(monkeypatch)
    assert n["send"](n["admin"], root + "/facebook/sync").status_code == 409
    assert not process_next(n["Session"])


def test_manual_registration_can_reconcile_uncertain_but_not_pending_send(network, monkeypatch):
    n = network
    _enable(monkeypatch)
    made = n["send"](n["admin"], "/requirements", _visual(request_body(n)))
    assert made.status_code == 201, made.text
    req = made.json()
    root = "/requirements/" + req["id"]
    payload = {"version": req["version"],
               "url": "https://m.facebook.com/permalink.php?story_fbid=123456&id=1489275590928529"}
    assert n["send"](n["admin"], root + "/facebook/register", payload).status_code == 409

    def unconfirmed(*args):
        raise URLError("Prueba de resultado desconocido")

    monkeypatch.setattr("app.network_facebook.graph_photo_post", unconfirmed)
    assert process_next(n["Session"])
    saved = n["send"](n["admin"], root + "/facebook/register", payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["facebook"]["state"] == "registered"
    with n["Session"]() as db:
        job = db.query(NetworkFacebookPost).one()
        assert job.post_id == "1489275590928529_123456"
        assert job.action == "manual"
        assert job.attempts == 1
    assert not process_next(n["Session"])


def test_review_migration_adds_columns_to_existing_requirements(network):
    from sqlalchemy import text
    from app.migrations.network_publication_review import upgrade

    n = network
    created = n["send"](n["a"], "/requirements", request_body(n)).json()
    with n["engine"].begin() as connection:
        connection.execute(text("ALTER TABLE network_requirements DROP COLUMN review_requested"))
        connection.execute(text("ALTER TABLE network_requirements DROP COLUMN return_reason"))
        upgrade(connection)
        upgrade(connection)
        restored = connection.execute(text(
            "SELECT title, review_requested, return_reason FROM network_requirements WHERE id = :id"
        ), {"id": created["id"]}).one()
        assert restored.title == created["title"]
        assert not restored.review_requested
        assert restored.return_reason == ""
