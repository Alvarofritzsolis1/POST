"""Transactional local erasure and suppression; never deletes posts or work records."""
from hashlib import sha256
from datetime import timezone
import json
from fastapi import HTTPException
from sqlalchemy import delete, select, text, or_
from .facebook_crm_models import (
    FacebookLead, FacebookChatMessage, FacebookLeadTrade, FacebookNeedAssociation,
    FacebookLeadTrace, FacebookRemovedContact, FacebookDirectoryNote, FacebookDirectoryInterest,
)
from .network_models import NetworkCandidateFollowUp, NetworkCandidateChatNote, NetworkNotification, NetworkRequirement
from .ops_models import OpsChange
from .network_service import lock_org
from .models import AuditEvent, utcnow
from .galancito_knowledge_models import AssistantRun
from .ai_quality_models import AIResponseReview, AIRealPracticeTrial
from .max_power_models import MaxPowerMessengerTrial


def identity_digest(page_id, psid):
    return sha256(json.dumps([page_id, psid], separators=(",", ":")).encode()).hexdigest()


def removed_contact(db, org_id, page_id, psid, event_at=None):
    marker = db.get(FacebookRemovedContact, (org_id, identity_digest(page_id, psid)))
    if marker is None:
        return False
    if event_at is None:
        return True
    cutoff = marker.created_at
    if cutoff.tzinfo is None:
        cutoff = cutoff.replace(tzinfo=timezone.utc)
    if event_at.tzinfo is None:
        event_at = event_at.replace(tzinfo=timezone.utc)
    # Historical replay must not restore the erased conversation. A genuinely
    # new message may establish a fresh contact, without the deleted history.
    return event_at <= cutoff


def remove_contact(db, user, lead_id):
    if user.role != "admin":
        raise HTTPException(403, "Solo administración puede eliminar fichas")
    lock_org(db, user)
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(2075003)"))
    lead = db.scalar(select(FacebookLead).where(
        FacebookLead.id == lead_id, FacebookLead.org_id == user.org_id
    ).with_for_update())
    if lead is None:
        raise HTTPException(404, "Ficha no encontrada")
    # Lock each chat row before checking status; a worker cannot claim a
    # pending message between this check and deletion.
    messages = list(db.scalars(select(FacebookChatMessage).where(
        FacebookChatMessage.org_id == user.org_id,
        FacebookChatMessage.lead_id == lead_id,
    ).order_by(FacebookChatMessage.id).with_for_update()))
    if any(row.state in {"sending", "drafting"} for row in messages):
        raise HTTPException(409, "Hay un mensaje en proceso. Reintenta cuando termine.")
    marker = FacebookRemovedContact(org_id=user.org_id,
                                    identity_digest=identity_digest(lead.page_id, lead.psid))
    previous = db.get(FacebookRemovedContact, (marker.org_id, marker.identity_digest))
    if previous is None:
        db.add(marker)
    else:
        previous.created_at = utcnow()
    message_ids = {row.id for row in messages}
    # Reviews and real practice reference exact message/run IDs, not lead FKs.
    # Do not delete unrelated organization-wide metrics or synthetic training.
    if message_ids:
        run_ids = {run.id for run in db.scalars(select(AssistantRun).where(
            AssistantRun.org_id == user.org_id, AssistantRun.channel == "messenger",
        )) if (run.timings or {}).get("outbound_message_id") in message_ids}
        review_ids = set(db.scalars(select(AIResponseReview.id).where(
            AIResponseReview.org_id == user.org_id,
            AIResponseReview.channel == "messenger",
            or_(AIResponseReview.evidence_id.in_(message_ids),
                AIResponseReview.run_id.in_(run_ids)),
        )))
        db.execute(delete(MaxPowerMessengerTrial).where(
            MaxPowerMessengerTrial.org_id == user.org_id,
            or_(MaxPowerMessengerTrial.review_id.in_(review_ids),
                MaxPowerMessengerTrial.source_run_id.in_(run_ids)),
        ))
        if review_ids:
            db.execute(delete(AIRealPracticeTrial).where(
                AIRealPracticeTrial.org_id == user.org_id,
                AIRealPracticeTrial.review_id.in_(review_ids)))
            db.execute(delete(AIResponseReview).where(
                AIResponseReview.org_id == user.org_id, AIResponseReview.id.in_(review_ids)))
        if run_ids:
            db.execute(delete(AssistantRun).where(
                AssistantRun.org_id == user.org_id, AssistantRun.id.in_(run_ids)))
        db.execute(delete(AuditEvent).where(
            AuditEvent.org_id == user.org_id,
            AuditEvent.resource_id.in_(message_ids | run_ids | review_ids | {lead_id})))
    else:
        db.execute(delete(AuditEvent).where(
            AuditEvent.org_id == user.org_id, AuditEvent.resource_id == lead_id))
    requirement_ids = select(NetworkCandidateFollowUp.requirement_id).where(
        NetworkCandidateFollowUp.org_id == user.org_id, NetworkCandidateFollowUp.lead_id == lead_id,
    )
    for requirement in db.scalars(select(NetworkRequirement).where(
        NetworkRequirement.org_id == user.org_id, NetworkRequirement.id.in_(requirement_ids),
        NetworkRequirement.search_outcome.is_not(None),
    )):
        docs = dict(requirement.search_outcome.get("entry_documents") or {})
        docs.pop(lead_id, None)
        requirement.search_outcome = {
            **requirement.search_outcome,
            **({"entry_documents": docs} if "entry_documents" in requirement.search_outcome else {}),
            "confirmed": [
                {"id": None, "name": "Contacto eliminado", "specialty": ""}
                if row["id"] == lead_id else row for row in requirement.search_outcome["confirmed"]
            ],
        }
    db.execute(delete(FacebookDirectoryInterest).where(FacebookDirectoryInterest.lead_id == lead_id))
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
        OpsChange.entity_type.in_([
            "network_candidate_follow_up", "network_candidate_decision",
            "network_candidate_interest", "network_candidate_profile_corrected", "network_candidate_chat_control", "network_entry_documents",
        ]),
    )):
        change = record.changes or {}
        if any(isinstance(change.get(side), dict) and change[side].get("lead_id") == lead_id
               for side in ("from", "to")):
            db.delete(record)
    db.execute(delete(OpsChange).where(
        OpsChange.org_id == user.org_id, OpsChange.entity_type == "network_directory_profile_edited",
        OpsChange.entity_id == lead.id,
    ))
    db.delete(lead)
    db.commit()
    return {"id": lead_id, "deleted": True}
