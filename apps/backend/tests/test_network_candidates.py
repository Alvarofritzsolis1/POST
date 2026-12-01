"""Regression: per-requirement candidate search, access control and durable follow-up."""
from datetime import date
from app.facebook_crm_models import FacebookLead, FacebookLeadTrade
from app.network_models import NetworkCandidateFollowUp
from app.ops_models import Worksite
from test_network import network, request_body


def _lead(n, **overrides):
    with n["Session"].begin() as db:
        org_id = db.get(Worksite, n["sites"][0]).org_id
        props = {
            "org_id": org_id, "page_id": "test-page", "psid": "profile-1001",
            "display_name": "María Prueba", "specialty": "Carpintería",
            "specialty_source": "message", "workers": 4,
            "availability": str(date.today().replace(year=2099)),
            "interest_type": "service_offer", "work_area": "Coronel",
        }
        props.update(overrides)
        lead = FacebookLead(**props)
        db.add(lead)
        db.flush()
        db.add(FacebookLeadTrade(org_id=org_id, lead_id=lead.id,
                                 trade="Carpintería", source="message"))
        return lead.id


def test_scoped_candidate_workspace_and_follow_up(network):
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability=requirement["start_date"])
    path = "/requirements/" + requirement["id"] + "/candidates"
    read = n["send"](n["a"], path, method="GET")
    assert read.status_code == 200, read.text
    row = next(row for row in read.json()["candidates"] if row["id"] == lead_id)
    assert row["fit"]["compatibility"] == 100
    assert row["fit"]["data_coverage"] == 100
    assert row["tracking"]["stage"] == "suggested"
    assert read.json()["summary"]["interested"] == 0
    assert n["send"](n["b"], path, method="GET").status_code == 403

    save_path = path + "/" + lead_id + "/follow-up"
    saved = n["send"](n["a"], save_path, {
        "stage": "interested", "note": "Interés confirmado por revisión humana",
        "follow_up_on": requirement["start_date"], "version": 0,
    }, method="PUT")
    assert saved.status_code == 200, saved.text
    assert saved.json()["version"] == 1
    assert n["send"](n["a"], save_path, {
        "stage": "selected", "note": "", "version": 0,
    }, method="PUT").status_code == 409
    assert n["send"](n["b"], save_path, {
        "stage": "selected", "note": "", "version": 1,
    }, method="PUT").status_code == 403
    reread = n["send"](n["a"], path, method="GET").json()
    assert reread["summary"]["interested"] == 1
    assert reread["candidates"][0]["tracking"]["note"].startswith("Interés")
    with n["Session"]() as db:
        stored = db.query(NetworkCandidateFollowUp).filter_by(
            requirement_id=requirement["id"], lead_id=lead_id
        ).one()
        assert stored.stage == "interested"


def test_worksite_specialty_conflict_is_advisory_only(network):
    n = network
    req_body = request_body(n)
    req_body["specialty"] = "Electricidad"
    req_body["title"] = "Se necesita gasfiter"
    requirement = n["send"](n["a"], "/requirements", req_body).json()
    result = n["send"](n["a"],
                       "/requirements/" + requirement["id"] + "/candidates",
                       method="GET")
    assert result.status_code == 200, result.text
    assert result.json()["classification_warning"]
    original = n["send"](n["a"],
                         "/requirements/" + requirement["id"],
                         method="GET").json()
    assert original["specialty"] == "Electricidad"


def test_original_network_migration_cannot_create_new_candidate_table():
    """0.7 must not try to create the candidate foreign key before Facebook CRM."""
    from app.migrations.v0_7_0 import LEGACY_NETWORK_TABLES

    assert "network_requirements" in LEGACY_NETWORK_TABLES
    assert "network_candidate_followups" not in LEGACY_NETWORK_TABLES
    assert "network_facebook_posts" not in LEGACY_NETWORK_TABLES


def test_contact_readiness_and_unknown_availability_never_score_as_100(network):
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability="mañana", contact_email="contacto@obra.cl")
    data = n["send"](n["a"], "/requirements/" + requirement["id"] + "/candidates", method="GET").json()
    candidate = next(c for c in data["candidates"] if c["id"] == lead_id)
    assert candidate["fit"]["compatibility"] == 80
    assert candidate["fit"]["data_coverage"] == 80
    assert candidate["email"] == "contacto@obra.cl"
    assert candidate["phone"] == ""
    assert "fecha exacta" in " ".join(candidate["fit"]["missing"]).lower()
    assert candidate["profile"]["percent"] < 100 or candidate["email"]


def test_worksite_scoped_chat_and_resident_reply_queue(network, monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import app.network_candidates as workspace
    from app.facebook_crm_models import FacebookChatMessage
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability=requirement["start_date"])
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        lead.last_inbound_at = datetime.now(timezone.utc)
        db.add(FacebookChatMessage(
            org_id=lead.org_id, lead_id=lead_id, page_id=lead.page_id,
            direction="inbound", state="received", body="Hola, hago carpintería",
        ))
        org_id, page_id = lead.org_id, lead.page_id
    path = "/requirements/" + requirement["id"] + "/candidates/" + lead_id + "/chat"
    read = n["send"](n["a"], path, method="GET")
    assert read.status_code == 200, read.text
    assert read.json()["messages"][0]["body"].startswith("Hola")
    assert n["send"](n["b"], path, method="GET").status_code == 403
    assert n["send"](n["b"], path, {"message": "Hola"}, method="POST").status_code == 403

    monkeypatch.setattr(workspace, "settings", lambda: SimpleNamespace(
        facebook_messaging_enabled=True, facebook_page_id=page_id,
        facebook_org_id=org_id,
    ))
    ready = n["send"](n["a"], path, method="GET")
    assert ready.status_code == 200 and ready.json()["can_reply"]
    queued = n["send"](n["a"], path, {"message": "Hola, ¿te acomoda conversar por aquí?"}, method="POST")
    assert queued.status_code == 202, queued.text
    assert queued.json()["state"] == "pending"
    assert queued.json()["author_role"] == "resident"
    assert queued.json()["author_name"] == "Residente A"
    assert n["send"](n["a"], path, {"message": "Hola, ¿te acomoda conversar por aquí?"}, method="POST").status_code == 409
    with n["Session"]() as db:
        row = db.get(FacebookChatMessage, queued.json()["id"])
        assert row.operator_id
        assert row.state == "pending"



def test_candidate_contact_opt_out_is_respected(network):
    """Missing phone/email is not permission to repeat a declined request."""
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, phone_opt_out=True, contact_phone="", contact_email="")
    path = "/requirements/" + requirement["id"] + "/candidates"
    read = n["send"](n["a"], path, method="GET")
    assert read.status_code == 200, read.text
    candidate = next(item for item in read.json()["candidates"] if item["id"] == lead_id)
    assert candidate["phone_opt_out"]
    assert "Prefirió no facilitar" in candidate["contact_action"]
    assert "ofrecer compartir" not in candidate["contact_action"]


def test_resident_internal_chat_always_available_and_history_complete(network):
    from datetime import datetime, timedelta, timezone
    from app.facebook_crm_models import FacebookChatMessage
    from app.network_models import NetworkCandidateChatNote
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        lead.last_inbound_at = datetime.now(timezone.utc) - timedelta(days=30)
        for i in range(125):
            db.add(FacebookChatMessage(
                org_id=lead.org_id, lead_id=lead.id, page_id=lead.page_id,
                direction="inbound", state="received", body=f"Historial {i}",
                created_at=lead.last_inbound_at + timedelta(seconds=i),
            ))
    path = "/requirements/" + requirement["id"] + "/candidates/" + lead_id + "/chat"
    read = n["send"](n["a"], path, method="GET").json()
    assert read["can_write"] and not read["can_reply"]
    assert len(read["messages"]) == 125
    assert read["messages"][0]["body"] == "Historial 0"
    assert n["send"](n["a"], path, {"message": "No permitido"}).status_code == 409
    saved = n["send"](n["a"], path, {"message": "Coordinar visita", "channel": "internal"})
    assert saved.status_code == 202, saved.text
    assert saved.json()["state"] == "internal"
    assert saved.json()["author_role"] == "resident"
    assert saved.json()["author_name"] == "Residente A"
    assert n["send"](n["b"], path, {"message": "Ajeno", "channel": "internal"}).status_code == 403
    assert n["send"](n["a"], path, {"message": "Coordinar visita", "channel": "internal"}).status_code == 409
    history = n["send"](n["a"], path, method="GET").json()["messages"]
    assert len(history) == 126 and history[-1]["channel"] == "internal"
    admin = n["send"](n["admin"], path, method="GET").json()
    assert admin["messages"] == history
    unchanged = n["send"](n["a"], path + "?known_revision=" + admin["revision"], method="GET").json()
    assert unchanged["messages"] is None and unchanged["can_write"]
    with n["Session"]() as db:
        assert db.query(FacebookChatMessage).filter_by(lead_id=lead_id).count() == 125
        note = db.query(NetworkCandidateChatNote).filter_by(lead_id=lead_id).one()
        assert note.author_id and note.requirement_id == requirement["id"]


def test_resident_manual_delivery_and_expired_claim(network, monkeypatch):
    from datetime import datetime, timezone
    from app.config import settings
    from app.facebook_crm_models import FacebookChatMessage
    import app.facebook_chat_worker as worker
    from test_facebook_crm import enable_messaging
    n = network
    enable_messaging(n, monkeypatch)
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, page_id=settings().facebook_page_id, psid="123456789012345",
                    last_inbound_at=datetime.now(timezone.utc))
    path = "/requirements/" + req["id"] + "/candidates/" + lead_id + "/chat"
    delivered = []
    monkeypatch.setattr(worker, "graph_send", lambda *args: delivered.append(args[2]) or "synthetic-delivery")
    monkeypatch.setattr(worker, "graph_sender_action", lambda *args: None)
    first = n["send"](n["a"], path, {"message": "Visita mañana"})
    assert first.status_code == 202, first.text
    assert worker.process_chat_next(n["Session"])
    assert delivered == ["Visita mañana"]
    history = n["send"](n["admin"], path, method="GET").json()
    assert history["messages"][-1]["state"] == "sent"
    assert history["messages"][-1]["author_name"] == "Residente A"
    assert n["send"](n["a"], path, {"message": "Visita mañana"}).status_code == 409
    second = n["send"](n["a"], path, {"message": "Otra coordinación"})
    assert second.status_code == 202, second.text
    window = iter([True, False])
    monkeypatch.setattr(worker, "_within_24h", lambda lead: next(window))
    assert worker.process_chat_next(n["Session"])
    with n["Session"]() as db:
        assert db.get(FacebookChatMessage, second.json()["id"]).state == "failed"
    assert delivered == ["Visita mañana"]
    # Production API does not receive the sender token. Do not regress to read-only.
    monkeypatch.setenv("FACEBOOK_PAGE_TOKEN", "")
    settings.cache_clear()
    api_only = n["send"](n["a"], path, method="GET").json()
    assert api_only["can_write"] and api_only["can_reply"]
    monkeypatch.setenv("FACEBOOK_MESSAGING_ENABLED", "false")
    settings.cache_clear()
    blocked = n["send"](n["a"], path, method="GET").json()
    assert blocked["can_write"] and not blocked["can_reply"]


def test_resident_human_agent_five_day_reply(network, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.config import settings
    from app.facebook_crm_models import FacebookChatMessage, FacebookLead
    import app.facebook_chat_worker as worker
    from test_facebook_crm import enable_messaging
    n = network
    enable_messaging(n, monkeypatch)
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, page_id=settings().facebook_page_id, psid="123456789012345",
                    last_inbound_at=datetime.now(timezone.utc) - timedelta(days=5))
    path = "/requirements/" + req["id"] + "/candidates/" + lead_id + "/chat"
    thread = n["send"](n["a"], path, method="GET").json()
    assert thread["can_reply"] and thread["reply_mode"] == "human_agent"
    assert n["send"](n["b"], path, {"message": "Respuesta", "human_response": True}).status_code == 403
    assert n["send"](n["a"], path, {"message": "Respuesta"}).status_code == 422
    queued = n["send"](n["a"], path, {"message": "Respuesta a tu consulta", "human_response": True})
    assert queued.status_code == 202, queued.text
    assert queued.json()["state"] == "pending"
    assert n["send"](n["a"], path, {"message": "Respuesta a tu consulta", "human_response": True}).status_code == 409
    payloads = []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): return b'{"message_id":"synthetic-human-1"}'
    class Opener:
        def open(self, request, timeout):
            import json
            payloads.append(json.loads(request.data))
            return Response()
    monkeypatch.setattr(worker, "_opener", Opener())
    assert worker.process_chat_next(n["Session"])
    assert payloads == [{"recipient": {"id": "123456789012345"}, "messaging_type": "MESSAGE_TAG",
                         "tag": "HUMAN_AGENT", "message": {"text": "Respuesta a tu consulta"}}]
    history = n["send"](n["a"], path, method="GET").json()["messages"]
    assert history[-1]["state"] == "sent" and history[-1]["author_name"] == "Residente A"
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        db.add(FacebookChatMessage(org_id=lead.org_id, page_id=lead.page_id,
            lead_id=lead.id, direction="outbound", state="pending", body="Automático"))
    assert worker.process_chat_next(n["Session"])
    assert len(payloads) == 1
    next_reply = n["send"](n["a"], path, {"message": "Otra respuesta", "human_response": True})
    assert next_reply.status_code == 202, next_reply.text
    with n["Session"].begin() as db:
        db.get(FacebookLead, lead_id).last_inbound_at = datetime.now(timezone.utc) - timedelta(days=8)
    assert worker.process_chat_next(n["Session"])
    with n["Session"]() as db:
        assert db.get(FacebookChatMessage, next_reply.json()["id"]).state == "failed"
    expired = n["send"](n["a"], path, method="GET").json()
    assert not expired["can_reply"] and expired["can_write"]
    assert n["send"](n["a"], path, {"message": "Fuera de plazo", "human_response": True}).status_code == 409
    assert len(payloads) == 1
