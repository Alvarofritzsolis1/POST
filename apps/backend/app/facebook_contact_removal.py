"""Transactional local erasure and suppression; never deletes posts or work records."""
from hashlib import sha256
import json
from fastapi import HTTPException
from sqlalchemy import delete, select, text
from .facebook_crm_models import (
    FacebookLead, FacebookChatMessage, FacebookLeadTrade, FacebookNeedAssociation,
    FacebookLeadTrace, FacebookRemovedContact, FacebookDirectoryNote,
)
from .network_models import NetworkCandidateFollowUp, NetworkCandidateChatNote, NetworkNotification
from .ops_models import OpsChange


def identity_digest(page_id, psid):
    return sha256(json.dumps([page_id, psid], separators=(",", ":")).encode()).hexdigest()


def removed_contact(db, org_id, page_id, psid):
    return db.get(FacebookRemovedContact, (org_id, identity_digest(page_id, psid))) is not None


def remove_contact(db, user, lead_id):
    if user.role != "admin":
        raise HTTPException(403, "Solo administración puede eliminar fichas")
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(2075003)"))
    lead = db.scalar(select(FacebookLead).where(
        FacebookLead.id == lead_id, FacebookLead.org_id == user.org_id
    ).with_for_update())
    if lead is None:
        raise HTTPException(404, "Ficha no encontrada")
    busy = db.scalar(select(FacebookChatMessage.id).where(
        FacebookChatMessage.org_id == user.org_id,
        FacebookChatMessage.lead_id == lead_id,
        FacebookChatMessage.state.in_(["sending", "drafting"]),
    ).limit(1))
    if busy:
        raise HTTPException(409, "Hay un mensaje en proceso. Reintenta cuando termine.")
    marker = FacebookRemovedContact(org_id=user.org_id,
                                    identity_digest=identity_digest(lead.page_id, lead.psid))
    if db.get(FacebookRemovedContact, (marker.org_id, marker.identity_digest)) is None:
        db.add(marker)
    for model in (FacebookDirectoryNote, NetworkCandidateChatNote, NetworkCandidateFollowUp,
                  FacebookLeadTrace, FacebookNeedAssociation, FacebookLeadTrade, FacebookChatMessage):
        db.execute(delete(model).where(model.org_id == user.org_id, model.lead_id == lead_id))
    db.execute(delete(NetworkNotification).where(
        NetworkNotification.org_id == user.org_id,
        NetworkNotification.resource_type == "facebook",
        NetworkNotification.resource_id == lead_id,
    ))
    for record in db.scalars(select(OpsChange).where(
        OpsChange.org_id == user.org_id,
        OpsChange.entity_type == "network_candidate_follow_up",
    )):
        change = record.changes or {}
        if any(isinstance(change.get(side), dict) and change[side].get("lead_id") == lead_id
               for side in ("from", "to")):
            db.delete(record)
    db.delete(lead)
    db.commit()
    return {"id": lead_id, "deleted": True}
