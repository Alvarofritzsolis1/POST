"""Directory access and erasure regression with real database transactions."""
from sqlalchemy import select
from datetime import timedelta
from app.models import utcnow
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
