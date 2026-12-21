"""Directory access and erasure regression with real database transactions."""
from sqlalchemy import select
from datetime import timedelta
from app.models import utcnow
from app.network_service import today
from app.facebook_crm_models import FacebookLead, FacebookChatMessage, FacebookLeadTrade, FacebookDirectoryNote, FacebookNeedAssociation, FacebookLeadTrace
from app.network_models import NetworkCandidateFollowUp, NetworkCandidateChatNote
from test_network import request_body
from app.facebook_contact_removal import removed_contact
from test_network_candidates import _approve, _lead
from test_network import network

def test_directory_shared_and_admin_erasure(network):
    n = network
    lead_id = _lead(n, contact_phone="912345678")
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    version = _approve(n, requirement, lead_id)
    scoped = "/requirements/"+requirement["id"]+"/candidates/"+lead_id
    assert n["send"](n["a"], scoped+"/follow-up", {"stage":"interested","note":"Prueba","version":version}, method="PUT").status_code == 200
    assert n["send"](n["a"], scoped+"/chat", {"message":"Nota de obra","channel":"internal"}).status_code == 202
    path = "/contractors-directory"
    for client in (n["a"], n["b"], n["admin"]):
        result = n["send"](client, path + "?q=carpintero", method="GET")
        assert result.status_code == 200, result.text
        assert lead_id in {r["id"] for r in result.json()["rows"]}
    assert n["send"](n["a"], path + "/" + lead_id, method="DELETE").status_code == 403
    chat = path + "/" + lead_id + "/chat"
    posted = n["send"](n["a"], chat, {"message":"Coordinación privada", "channel":"internal"})
    assert posted.status_code == 202, posted.text
    assert n["send"](n["b"], chat, method="GET").json()["messages"][0]["author_role"] == "resident"
    outside = n["login"]("outside@network.example.cl")
    assert n["send"](outside, chat, method="GET").status_code == 404
    assert n["send"](outside, path + "/" + lead_id, method="DELETE").status_code == 404
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        org, page, psid = lead.org_id, lead.page_id, lead.psid
        db.add(FacebookChatMessage(org_id=org, lead_id=lead_id, page_id=page,
                                  direction="inbound", state="received", body="Mensaje de prueba"))
    result = n["send"](n["admin"], path + "/" + lead_id, method="DELETE")
    assert result.status_code == 200, result.text
    assert n["send"](n["a"], chat, method="GET").status_code == 404
    assert n["send"](n["a"], scoped+"/chat", method="GET").status_code == 404
    assert n["send"](n["a"], "/requirements/"+requirement["id"], method="GET").status_code == 200
    assert lead_id not in {r["id"] for r in n["send"](n["b"], path, method="GET").json()["rows"]}
    with n["Session"]() as db:
        assert db.get(FacebookLead, lead_id) is None
        for model in (FacebookChatMessage, FacebookLeadTrade, FacebookDirectoryNote, FacebookNeedAssociation,
                      FacebookLeadTrace, NetworkCandidateFollowUp, NetworkCandidateChatNote):
            assert db.scalar(select(model.id).where(model.lead_id == lead_id)) is None
        assert removed_contact(db, org, page, psid)
        assert removed_contact(db, org, page, psid, utcnow()-timedelta(days=1))
        assert not removed_contact(db, org, page, psid, utcnow()+timedelta(days=1))


def test_integral_profile_edit_preserves_privacy_and_checks_revision(network):
    n = network
    lead_id = _lead(n, phone_opt_out=True)
    path = "/contractors-directory/" + lead_id + "/profile"
    profile = n["send"](n["admin"], path, method="GET").json()
    assert profile["can_edit"] and profile["opt_out"]["phone"]
    body = {
        "revision": profile["revision"],
        "evidence": "El contratista confirmó los datos en la entrevista",
        "changes": {"workers": 5, "availability": "Por confirmar"},
        "tools": "Herramientas de instalación declaradas",
        "work_summary": "Instala terminaciones en interiores",
        "notes": "Nota interna de administración",
    }
    assert n["send"](n["a"], path, body, method="PATCH").status_code == 403
    refused = {**body, "changes": {"contact_phone": "912345678"}}
    assert n["send"](n["admin"], path, refused, method="PATCH").status_code == 409
    saved = n["send"](n["admin"], path, body, method="PATCH")
    assert saved.status_code == 200, saved.text
    assert saved.json()["workers"] == 5
    assert saved.json()["details"]["notes"] == body["notes"]
    assert n["send"](n["admin"], path, body, method="PATCH").status_code == 409
    visible = n["send"](n["a"], path, method="GET").json()
    assert visible["details"]["tools"] == body["tools"]
    assert "notes" not in visible["details"]



def test_smart_directory_affinity_and_shortlist_are_scoped_to_work(network):
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability=today().isoformat())
    path = "/contractors-directory?smart=true&site_id=" + requirement["site_id"]
    response = n["send"](n["a"], path + "&available=true&commune=Coronel&limit=1", method="GET")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["trade_counts"]["Carpintería"] == 1
    assert payload["available_count"] == 1
    row = payload["rows"][0]
    assert row["id"] == lead_id
    assert row["best_affinity"]["compatibility"] == 100
    assert row["matches"][0]["id"] == requirement["id"]
    assert row["essential_completed"] == row["essential_total"]
    assert n["send"](n["b"], path, method="GET").status_code == 403
    assert n["send"](n["a"], path + "&interested=true", method="GET").json()["total"] == 0
    interest = "/contractors-directory/" + lead_id + "/interest"
    settings = {"site_id": requirement["site_id"], "interested": True}
    assert n["send"](n["b"], interest, settings, method="PUT").status_code == 403
    for _ in range(2):
        assert n["send"](n["a"], interest, settings, method="PUT").status_code == 200
    shortlist = n["send"](n["a"], path + "&interested=true", method="GET").json()
    assert shortlist["interested_count"] == 1
    assert shortlist["rows"][0]["interested"] is True
    assert n["send"](n["admin"], path + "&interested=true", method="GET").json()["total"] == 0
    assert n["send"](n["admin"], "/contractors-directory/" + lead_id, method="DELETE").status_code == 200
    assert n["send"](n["a"], path + "&interested=true", method="GET").json()["interested_count"] == 0


def test_smart_directory_recognizes_legacy_immediate_availability(network):
    lead_id = _lead(network, availability="Desde inmediata")
    response = network["send"](network["admin"], "/contractors-directory?smart=true&available=true", method="GET")
    assert response.status_code == 200, response.text
    row = next(row for row in response.json()["rows"] if row["id"] == lead_id)
    assert "Disponibilidad" not in row["essential_missing"]
