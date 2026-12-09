"""Scoped, explainable candidate workspace for a single Red de Obras requirement.

Suggestions are advisory; only explicit authorized human replies enter Messenger.
Internal notes never leave the requirement workspace.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from typing import Annotated, Literal
from urllib.parse import urlsplit
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User, utcnow
from .ops_models import OpsChange, Worksite
from .security import authorized_user, administrator
from .facebook_contact_removal import remove_contact
from .network_service import requirement_for, capacity_view, event, today, lock_org, actor_name, notify, can_review_network, assigned_sites, require_site
from .account_permissions import effective_permissions
from .network_models import (
    NetworkMember,
    NetworkCandidateFollowUp, NetworkCandidateChatNote, NetworkMatch, NetworkCapacity,
    NetworkFacebookPost, NetworkMember, NetworkMembership, NetworkRequirement,
)
from .facebook_crm_models import (
    FacebookLead, FacebookLeadTrade, FacebookNeedAssociation, FacebookChatMessage, FacebookDirectoryNote, FacebookDirectoryInterest,
)
from .facebook_publication_models import FacebookPostComment
from .galancito_contact_profile import contact_profile
from .galancito_links import canonical_trade, trade_terms
from .galancito_triage import plain

router = APIRouter(prefix="/api/v1/network", tags=["Red de Obras - candidatos"])

COMMITMENT_MESSAGE = "La dotación o las fechas se cruzan con otro compromiso confirmado. Revisa la disponibilidad antes de continuar."

STAGES = {"suggested", "interested", "contacted", "evaluating", "selected", "discarded"}
REVIEW_STAGES = ("incomplete", "ready", "enabled", "selected", "confirmed", "hold")
DELIVERED_STAGES = {"enabled", "selected", "confirmed"}
REVIEW_PRIORITY = {stage: index for index, stage in enumerate(
    ("selected", "confirmed", "enabled", "ready", "incomplete", "hold", "archived")
)}



def normalized_trade(value: str) -> str:
    return plain(canonical_trade(value or ""))


def _date(value: str | None):
    try:
        return date.fromisoformat(value or "")
    except (TypeError, ValueError):
        return None


def _declares_immediate_availability(value: str | None) -> bool:
    return plain(value or "") in {"inmediata", "disponibilidad inmediata", "disponible ahora", "desde inmediata"}


def _fit(lead, trades: list[str], requirement):
    """Fixed weights: missing evidence never becomes a perfect 100% match."""
    required = trade_terms(requirement.specialty) or [requirement.specialty]
    sought = {normalized_trade(v) for v in required if v}
    declared = {normalized_trade(v) for v in trades if v}
    if not sought.intersection(declared):
        return None
    # The sum of these independently verifiable criteria is exactly 100.
    score, coverage = 60, 60
    missing, reasons = [], ["Oficio relacionado con la necesidad"]
    workers = getattr(lead, "workers", None)
    if workers is not None:
        coverage += 20
        if workers >= requirement.workers:
            score += 20
            reasons.append("Cantidad de personas declarada compatible")
        else:
            reasons.append("Debe confirmar si puede cubrir toda la dotación")
    else:
        missing.append("Cantidad de personas por confirmar")
    available = _date(lead.availability)
    if available:
        coverage += 20
        if available <= requirement.start_date:
            score += 20
            reasons.append("Fecha de disponibilidad compatible")
        else:
            reasons.append("Fecha posterior al inicio solicitado")
    else:
        # 'mañana' or 'la próxima semana' is a declaration, not an exact
        # calendar date. It must not score as verified availability.
        missing.append("Confirmar fecha exacta de disponibilidad")
    return {
        "compatibility": score,
        "data_coverage": coverage,
        "reasons": reasons,
        "missing": missing,
    }


def _handoff_fields(lead, trades):
    name = (lead.display_name or "").strip()
    fields = {
        "Nombre": bool(name and name not in {"Interesado de Facebook", "Contacto sin nombre"}),
        "Oficio": bool(trades),
        "Comuna": bool((lead.work_area or "").strip()),
        "Experiencia": bool((lead.experience or "").strip() and lead.experience != "No informado por el interesado"),
        "Disponibilidad": bool(_date(lead.availability) or _declares_immediate_availability(lead.availability)),
        "Contacto": bool((lead.contact_phone and not lead.phone_opt_out) or
                         (lead.contact_email and not lead.email_opt_out) or lead.phone_opt_out or lead.email_opt_out),
    }
    return {"completed": sum(fields.values()), "total": len(fields),
            "missing": [label for label, present in fields.items() if not present]}


def _commitments(db, user, requirement, lead_ids):
    if not lead_ids:
        return {}
    rows = db.execute(select(
        NetworkCandidateFollowUp.lead_id, NetworkRequirement,
    ).join(NetworkRequirement, NetworkRequirement.id == NetworkCandidateFollowUp.requirement_id).where(
        NetworkCandidateFollowUp.org_id == user.org_id,
        NetworkCandidateFollowUp.lead_id.in_(lead_ids),
        NetworkCandidateFollowUp.review_stage == "confirmed",
        NetworkRequirement.org_id == user.org_id,
        NetworkRequirement.id != requirement.id,
        NetworkRequirement.state.notin_(["deleted", "cancelled"]),
        NetworkRequirement.end_date >= today(),
        (NetworkRequirement.start_date <= requirement.end_date)
        | NetworkRequirement.start_date_pending.is_(True)
        | requirement.start_date_pending,
        (NetworkRequirement.end_date >= requirement.start_date)
        | NetworkRequirement.start_date_pending.is_(True)
        | requirement.start_date_pending,
    ))
    result = {}
    for lead_id, other in rows:
        result.setdefault(lead_id, []).append(other)
    return result


def _commitment_conflict(lead, requirement, others):
    if not others:
        return False
    if not lead.workers or requirement.start_date_pending or any(row.start_date_pending for row in others):
        return True
    # Inclusive dates. Check the peak demand; separate commitments may never overlap each other.
    staffing = {}
    for other in others:
        start = max(requirement.start_date, other.start_date).toordinal()
        release = min(requirement.end_date, other.end_date).toordinal() + 1
        staffing[start] = staffing.get(start, 0) + other.workers
        staffing[release] = staffing.get(release, 0) - other.workers
    committed = 0
    for day in sorted(staffing):
        committed += staffing[day]
        if committed + requirement.workers > lead.workers:
            return True
    return False


def _review_tracking(record, *, show_review, blockers):
    result = _follow_up(record, show_review=show_review)
    # Profile data is shared across requirements. Recompute pending handoffs whenever it changes.
    if result["review_stage"] in {"incomplete", "ready"}:
        review = (record.review or {}) if record else {}
        evaluated_at = (review.get("evaluate") or {}).get("at")
        reopened_at = (review.get("reopen") or {}).get("at")
        evaluated = evaluated_at and (not reopened_at or evaluated_at > reopened_at)
        result["review_stage"] = "ready" if evaluated and not blockers else "incomplete"
    return result


def _follow_up(record, *, show_review=False):
    return {
        "stage": record.stage if record else "suggested",
        "review_stage": record.review_stage if record else "incomplete",
        "review": record.review if record and show_review else None,
        "note": record.note if record else "",
        "follow_up_on": record.follow_up_on.isoformat() if record and record.follow_up_on else None,
        "version": record.version if record else 0,
        "updated_at": record.updated_at.isoformat() if record else None,
    }


def _recent_candidate_leads(db, user):
    return list(db.scalars(select(FacebookLead).where(FacebookLead.org_id == user.org_id)
                           .order_by(FacebookLead.updated_at.desc(), FacebookLead.id).limit(1501)))


def _candidate_trades(db, user, ids):
    result = {lead_id: [] for lead_id in ids}
    if ids:
        for trade in db.scalars(select(FacebookLeadTrade).where(
            FacebookLeadTrade.org_id == user.org_id,
            FacebookLeadTrade.lead_id.in_(ids),
            FacebookLeadTrade.active.is_(True),
        )):
            result[trade.lead_id].append(trade.trade)
    return result


def _candidate_prospects(db, user, requirement, *, resident_view, recent=None, known_trades=None, by_trade=None):
    tracking_query = select(NetworkCandidateFollowUp).where(
        NetworkCandidateFollowUp.org_id == user.org_id,
        NetworkCandidateFollowUp.requirement_id == requirement.id,
    )
    leads_query = select(FacebookLead).where(FacebookLead.org_id == user.org_id)
    if requirement.search_outcome:
        visible_stages = {"confirmed"} if resident_view else {"confirmed", "archived"}
        tracking_query = tracking_query.where(NetworkCandidateFollowUp.review_stage.in_(visible_stages))
    elif resident_view:
        tracking_query = tracking_query.where(NetworkCandidateFollowUp.review_stage.in_(DELIVERED_STAGES))
    records = {row.lead_id: row for row in db.scalars(tracking_query)}
    linked_ids = set(db.scalars(
        select(FacebookNeedAssociation.lead_id).where(
            FacebookNeedAssociation.org_id == user.org_id,
            FacebookNeedAssociation.requirement_id == requirement.id,
            FacebookNeedAssociation.state == "linked",
        )
    ))
    if resident_view or requirement.search_outcome:
        leads = list(db.scalars(leads_query.where(FacebookLead.id.in_(records))))
        limited_source = False
    else:
        leads = recent if recent is not None else _recent_candidate_leads(db, user)
        limited_source = len(leads) > 1500
        leads = leads[:1500]
        if by_trade is not None:
            sought = trade_terms(requirement.specialty) or [requirement.specialty]
            matched = {lead.id: lead for trade in sought for lead in by_trade.get(normalized_trade(trade), ())}
            leads = list(matched.values())
        # Previously tracked or linked candidates stay visible outside the recent window.
        direct_ids = set(db.scalars(select(FacebookLead.id).where(
            FacebookLead.org_id == user.org_id,
            FacebookLead.requirement_id == requirement.id,
        )))
        missing_ids = (direct_ids | linked_ids | records.keys()) - {lead.id for lead in leads}
        if missing_ids:
            leads.extend(db.scalars(leads_query.where(FacebookLead.id.in_(missing_ids))))
    ids = [lead.id for lead in leads]
    known_trades = known_trades or {}
    trades_by_id = _candidate_trades(db, user, [lead_id for lead_id in ids if lead_id not in known_trades])
    commitments = _commitments(db, user, requirement, ids) if not requirement.search_outcome else {}
    return limited_source, _classify_prospects(
        leads, {**known_trades, **trades_by_id}, linked_ids, records, commitments, requirement, resident_view,
    )


def _classify_prospects(leads, trades_by_id, linked_ids, records, commitments, requirement, resident_view):
    for lead in leads:
        trades = list(dict.fromkeys([*trades_by_id[lead.id], *([lead.specialty] if lead.specialty else [])]))
        fit = _fit(lead, trades, requirement)
        linked = lead.id in linked_ids or lead.requirement_id == requirement.id
        tracked = records.get(lead.id)
        if (resident_view or requirement.search_outcome) and tracked is None:
            continue
        if not fit and not linked and not tracked:
            continue
        handoff = _handoff_fields(lead, trades)
        conflict = _commitment_conflict(lead, requirement, commitments.get(lead.id, []))
        blockers = [*handoff["missing"]]
        if fit is None:
            blockers.append("Confirma que el oficio corresponde a la solicitud.")
        if conflict:
            blockers.append(COMMITMENT_MESSAGE)
        if fit is None:
            fit = {
                "compatibility": None, "data_coverage": 0,
                "reasons": ["Relación previa registrada; oficio pendiente de confirmar"],
                "missing": ["Confirmar oficio y compatibilidad"],
            }
        yield lead, trades, fit, linked, tracked, handoff, conflict, blockers


def candidate_management_summaries(db, user, requirements):
    """Summarize the same eligible candidates and stages as the detail screen."""
    if not requirements:
        return {}
    recent = _recent_candidate_leads(db, user) if any(not row.search_outcome for row in requirements) else None
    known_trades = _candidate_trades(db, user, [lead.id for lead in recent[:1500]]) if recent else {}
    by_trade = {}
    for lead in (recent or [])[:1500]:
        trades = {normalized_trade(trade) for trade in [*known_trades[lead.id], lead.specialty] if trade}
        for trade in trades:
            by_trade.setdefault(trade, []).append(lead)
    summaries = {}
    for requirement in requirements:
        limited, prospects = _candidate_prospects(
            db, user, requirement, resident_view=False, recent=recent, known_trades=known_trades, by_trade=by_trade,
        )
        summary = {"ready": 0, "incomplete": 0, "best_affinity": None, "source_limited": limited}
        for _, _, fit, _, tracked, _, _, blockers in prospects:
            stage = _review_tracking(tracked, show_review=False, blockers=blockers)["review_stage"]
            if stage in {"ready", "incomplete"}:
                summary[stage] += 1
            score = fit["compatibility"]
            if score is not None and (summary["best_affinity"] is None or score > summary["best_affinity"]):
                summary["best_affinity"] = score
        summaries[requirement.id] = summary
    return summaries


@router.get("/requirements/{requirement_id}/candidates")
def requirement_candidates(
    requirement_id: str,
    limit: int = Query(80, ge=1, le=150),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    # The existing authorization boundary limits detailed information to the
    # corresponding site. Never use the admin-only Facebook CRM endpoints.
    requirement = requirement_for(db, user, requirement_id, detail=True)
    can_review = can_review_network(db, user)
    resident_view = user.role == "resident" and not can_review
    limited_source, prospects = _candidate_prospects(db, user, requirement, resident_view=resident_view)
    suggestions = []
    for lead, trades, fit, linked, tracked, handoff, conflict, blockers in prospects:
        profile = contact_profile(lead)
        suggestions.append({
            "id": lead.id,
            "source": "messenger",
            "name": lead.display_name or "Contacto sin nombre",
            "name_opt_out": lead.name_opt_out,
            "company": lead.company or "",
            "trades": trades,
            "type": lead.interest_type,
            "entity_type": lead.entity_type,
            "workers": lead.workers,
            "availability": lead.availability or "",
            "work_area": lead.work_area or "",
            "experience": (lead.experience or "")[:600],
            "phone": "" if lead.phone_opt_out else lead.contact_phone or "",
            "email": "" if lead.email_opt_out else lead.contact_email or "",
            "phone_opt_out": lead.phone_opt_out,
            "email_opt_out": lead.email_opt_out,
            "contact_source": {
                "phone": lead.phone_source or "",
                "email": lead.email_source or "",
            },
            "contact_action": (
                "Teléfono y correo disponibles para coordinación."
                if lead.contact_phone and not lead.phone_opt_out and lead.contact_email and not lead.email_opt_out else
                "Teléfono disponible para coordinación."
                if lead.contact_phone and not lead.phone_opt_out else
                "Correo disponible para coordinación."
                if lead.contact_email and not lead.email_opt_out else
                "Prefirió no facilitar datos de contacto; continuar por Messenger si está permitido."
                if lead.phone_opt_out or lead.email_opt_out else
                "Aún falta teléfono o correo. Conversar primero por Messenger y, si se acuerda coordinar, ofrecer compartir el medio que prefiera."
            ),
            "profile_revision": lead.updated_at.isoformat(),
            "handoff": handoff,
            "handoff_blockers": blockers,
            "commitment_conflict": conflict,
            "evaluation_score": (tracked.review or {}).get("evaluate", {}).get("score") if tracked else None,
            "last_inbound_at": lead.last_inbound_at.isoformat() if lead.last_inbound_at else None,
            "profile": {
                "summary": profile["summary"],
                "percent": profile["percent"],
                "missing": profile["missing"],
            },
            "linked": linked,
            "fit": fit,
            "tracking": _review_tracking(tracked, show_review=can_review, blockers=blockers),
            "my_interest": bool(tracked and (tracked.review or {}).get("interest", {}).get(user.id)),
            "worksite_interest": ([{"name": actor_name(db, actor_id), "at": at}
                                  for actor_id, at in (tracked.review or {}).get("interest", {}).items()]
                                 if tracked and can_review else []),
        })
    suggestions.sort(key=lambda row: (
        REVIEW_PRIORITY.get(row["tracking"]["review_stage"], len(REVIEW_PRIORITY)),
        not row["linked"],
        -(row["fit"]["compatibility"] or 0),
        -(row["fit"]["data_coverage"] or 0),
        row["name"].lower(),
    ))

    matches = list(db.scalars(
        select(NetworkMatch).join(
            NetworkCapacity, NetworkMatch.capacity_id == NetworkCapacity.id
        ).where(
            NetworkMatch.org_id == user.org_id,
            NetworkMatch.requirement_id == requirement.id,
            NetworkMatch.active.is_(True),
            NetworkCapacity.expires_on >= today(),
        ).order_by(NetworkMatch.score.desc()).limit(60)
    ))
    capacities = []
    for match in matches:
        cap = db.get(NetworkCapacity, match.capacity_id)
        if cap:
            capacities.append({
                "id": match.id, "score": match.score,
                "reasons": match.reasons,
                "capacity": capacity_view(db, user, cap),
            })
    post_ids = list(db.scalars(
        select(NetworkFacebookPost.id).where(
            NetworkFacebookPost.org_id == user.org_id,
            NetworkFacebookPost.requirement_id == requirement.id,
        )
    ))
    comments = []
    if post_ids:
        for comment in db.scalars(
            select(FacebookPostComment).where(
                FacebookPostComment.org_id == user.org_id,
                FacebookPostComment.post_record_id.in_(post_ids),
                FacebookPostComment.is_deleted.is_(False),
                FacebookPostComment.is_hidden.is_(False),
                FacebookPostComment.classification.in_(["interested", "question", "human_review"]),
            ).order_by(FacebookPostComment.posted_at.desc()).limit(60)
        ):
            comments.append({
                "id": comment.id,
                "name": comment.author_name or "Persona en Facebook",
                "picture_url": comment.author_picture_url or None,
                "body": comment.body[:650],
                "classification": comment.classification,
                "review_state": comment.review_state,
                "posted_at": comment.posted_at.isoformat(),
                # No identity link: a public commenter is not automatically a lead.
                "identity_confirmed": False,
            })
    title_trades = {normalized_trade(t) for t in trade_terms(requirement.title)}
    specialty_trades = {normalized_trade(t) for t in (
        trade_terms(requirement.specialty) or [requirement.specialty]
    )}
    warning = (
        "El título parece indicar otro oficio; revisa la especialidad antes de evaluar coincidencias."
        if title_trades and not title_trades.intersection(specialty_trades) else None
    )
    return {
        "requirement_id": requirement.id,
        "requirement_version": requirement.version,
        "search_outcome": requirement.search_outcome,
        "confirmed_candidates": [
            {"id": row["id"], "name": row["name"], "specialty": ", ".join(row["trades"])}
            for row in suggestions if row["tracking"]["review_stage"] == "confirmed"
        ],
        "candidates": suggestions[:limit],
        "candidate_total": len(suggestions),
        "review_counts": {
            stage: sum(c["tracking"]["review_stage"] == stage for c in suggestions)
            for stage in REVIEW_STAGES
        },
        "source_limited": limited_source,
        "capacities": capacities,
        "comments": comments,
        "classification_warning": warning,
        "summary": {
            "suggested": sum(c["tracking"]["stage"] == "suggested" for c in suggestions),
            "interested": sum(c["tracking"]["stage"] == "interested" for c in suggestions),
            "contacted": sum(c["tracking"]["stage"] == "contacted" for c in suggestions),
            "evaluating": sum(c["tracking"]["stage"] == "evaluating" for c in suggestions),
            "selected": sum(c["tracking"]["stage"] == "selected" for c in suggestions),
            "discarded": sum(c["tracking"]["stage"] == "discarded" for c in suggestions),
        },
    }


class CandidateFollowUpInput(BaseModel):
    stage: Literal["suggested", "interested", "contacted", "evaluating", "selected", "discarded"] | None = None
    note: str = Field(default="", max_length=2000)
    follow_up_on: date | None = None
    version: int = Field(ge=0)


@router.put("/requirements/{requirement_id}/candidates/{lead_id}/follow-up")
def update_candidate_follow_up(
    requirement_id: str,
    lead_id: str,
    body: CandidateFollowUpInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if not requirement or user.role not in {"admin", "resident", "supervisor", "analyst"}:
        raise HTTPException(403, "Sin permisos de seguimiento")
    # Serialize first-time creation, handoff and follow-up on the same candidate.
    lock_org(db, user)
    if requirement.search_outcome:
        raise HTTPException(409, "La búsqueda ya está cerrada")
    lead = _scoped_chat_lead(db, user, requirement.id, lead_id)
    record = _tracking_record(db, user, requirement.id, lead.id, lock=True)
    version = record.version if record else 0
    if body.version != version:
        raise HTTPException(409, "Esta ficha se actualizó en otra sesión. Recarga antes de guardar.")
    before = _follow_up(record)
    if record is None:
        record = NetworkCandidateFollowUp(
            org_id=user.org_id, requirement_id=requirement.id,
            lead_id=lead.id, created_by=user.id,
        )
        db.add(record)
    if body.stage is not None:
        record.stage = body.stage
    record.note = body.note.strip()
    record.follow_up_on = body.follow_up_on
    record.updated_by = user.id
    record.updated_at = utcnow()
    record.version = version + 1
    db.flush()
    result = _follow_up(record, show_review=can_review_network(db, user))
    event(db, user, "candidate_follow_up", requirement.id,
          {"lead_id": lead.id, "candidate_stage": before["stage"],
           "candidate_follow_up_on": before["follow_up_on"], "tracking": before},
          {"lead_id": lead.id, "candidate_stage": result["stage"],
           "candidate_follow_up_on": result["follow_up_on"], "tracking": _follow_up(record)},
          reason="Seguimiento del candidato actualizado")
    db.commit()
    return result


Evidence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=2000)]


class CandidateEvaluation(BaseModel):
    skill: Evidence
    experience: Evidence
    quality: Evidence
    coordination: Evidence


class CandidateRatings(BaseModel):
    skill: int = Field(ge=0, le=5)
    experience: int = Field(ge=0, le=5)
    quality: int = Field(ge=0, le=5)
    coordination: int = Field(ge=0, le=5)


class CandidateDecision(BaseModel):
    action: Literal["evaluate", "approve", "hold", "reopen", "select", "confirm", "withdraw"]
    version: int = Field(ge=0)
    evaluation: CandidateEvaluation | None = None
    ratings: CandidateRatings | None = None
    reason: Evidence | None = None


TRANSITIONS = {
    "evaluate": ({"incomplete", "ready"}, "ready"),
    "approve": ({"ready"}, "enabled"),
    "hold": ({"incomplete", "ready", "enabled"}, "hold"),
    "reopen": ({"hold"}, "incomplete"),
    "select": ({"enabled"}, "selected"),
    "confirm": ({"selected"}, "confirmed"),
    "withdraw": ({"selected"}, "enabled"),
}


def _tracking_record(db, user, requirement_id, lead_id, *, lock=False):
    query = select(NetworkCandidateFollowUp).where(
        NetworkCandidateFollowUp.org_id == user.org_id,
        NetworkCandidateFollowUp.requirement_id == requirement_id,
        NetworkCandidateFollowUp.lead_id == lead_id,
    )
    return db.scalar(query.with_for_update() if lock else query)


@router.put("/requirements/{requirement_id}/candidates/{lead_id}/decision")
def candidate_decision(
    requirement_id: str, lead_id: str, body: CandidateDecision,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    worksite_decision = body.action in {"select", "confirm", "withdraw"}
    lock_org(db, user)
    if worksite_decision:
        if user.role not in {"resident", "admin"}:
            raise HTTPException(403, "Tu perfil no puede tomar esta decisión")
    elif not can_review_network(db, user):
        raise HTTPException(403, "Tu perfil no puede tomar esta decisión")
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if worksite_decision and user.role == "resident" and requirement.created_by != user.id:
        raise HTTPException(403, "Solo puedes decidir sobre tus propios requerimientos")
    if requirement.state != "published" or requirement.search_outcome:
        raise HTTPException(409, "El requerimiento debe estar activo")
    lead = _scoped_chat_lead(db, user, requirement.id, lead_id)
    db.refresh(lead, with_for_update=True)
    record = _tracking_record(db, user, requirement.id, lead.id, lock=True)
    trades = list(db.scalars(select(FacebookLeadTrade.trade).where(
        FacebookLeadTrade.org_id == user.org_id,
        FacebookLeadTrade.lead_id == lead.id,
        FacebookLeadTrade.active.is_(True),
    )))
    if lead.specialty:
        trades.append(lead.specialty)
    missing = _handoff_fields(lead, trades)["missing"]
    incompatible = _fit(lead, trades, requirement) is None
    others = _commitments(db, user, requirement, [lead.id]).get(lead.id, [])
    conflict = _commitment_conflict(lead, requirement, others)
    blocked = bool(missing or incompatible or conflict)
    before = _review_tracking(record, show_review=True, blockers=blocked)
    if body.version != before["version"]:
        raise HTTPException(409, "La ficha cambió. Actualiza antes de decidir.")
    if body.action in {"approve", "select", "confirm"}:
        if incompatible:
            raise HTTPException(409, "El oficio vigente no coincide con la solicitud. Revisa la ficha antes de continuar.")
        if conflict:
            raise HTTPException(409, COMMITMENT_MESSAGE)
        if body.action == "approve" and missing:
            raise HTTPException(409, "Completa la ficha antes de aprobar: " + ", ".join(missing))
    origins, target = TRANSITIONS[body.action]
    if before["review_stage"] not in origins:
        raise HTTPException(409, "La etapa actual no permite esta decisión")
    if body.action == "evaluate":
        if not body.evaluation:
            raise HTTPException(422, "Registra evidencia para los cuatro criterios")
        if blocked:
            target = "incomplete"
    if body.action == "hold" and not body.reason:
        raise HTTPException(422, "Registra el motivo de espera")
    if record is None:
        record = NetworkCandidateFollowUp(
            org_id=user.org_id, requirement_id=requirement.id,
            lead_id=lead.id, created_by=user.id,
        )
        db.add(record)
    stamp = utcnow()
    details = dict(record.review or {})
    role = "supervisor" if user.role == "resident" and not worksite_decision else user.role
    decision = {"by": user.id, "role": role, "at": stamp.isoformat(),
                "reason": body.reason, "site_id": requirement.site_id}
    if body.action == "evaluate":
        decision["evidence"] = body.evaluation.model_dump()
        if body.ratings is not None:
            decision["ratings"] = body.ratings.model_dump()
            decision["score"] = sum(decision["ratings"].values()) * 5
    details[body.action] = decision
    record.review = details
    record.review_stage = target
    record.updated_by = user.id
    record.updated_at = stamp
    record.version = body.version + 1
    db.flush()
    event(db, user, "candidate_decision", requirement.id,
          {"lead_id": lead.id, "review_stage": before["review_stage"]},
          {"lead_id": lead.id, "review_stage": target, "action": body.action, "decision": decision})
    if body.action == "approve":
        notify(db, user, [requirement.created_by], f"candidate-approved:{record.id}:{record.version}",
               "Hay un contacto aprobado en " + requirement.title, "requirement", requirement.id)
    db.commit()
    return _review_tracking(record, show_review=can_review_network(db, user), blockers=blocked)


class CandidateProfileCorrection(BaseModel):
    field: Literal[
        "name", "company", "specialty", "workers", "availability", "work_area", "experience",
        "entity_type", "team_available", "contact_phone", "contact_email",
    ]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    evidence: Evidence
    revision: str


@router.patch("/requirements/{requirement_id}/candidates/{lead_id}/profile")
def correct_candidate_profile(
    requirement_id: str, lead_id: str, body: CandidateProfileCorrection,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    from pydantic import ValidationError
    from .facebook_crm import LeadEdit, apply_lead_edit

    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "Tu perfil no puede corregir datos de prospectos")
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if requirement.state != "published" or requirement.search_outcome:
        raise HTTPException(409, "El requerimiento debe estar activo")
    lead = _scoped_chat_lead(db, user, requirement.id, lead_id)
    db.refresh(lead, with_for_update=True)
    if lead.updated_at.isoformat() != body.revision:
        raise HTTPException(409, "La ficha cambió. Actualiza antes de corregir el dato.")
    if ((body.field == "contact_phone" and lead.phone_opt_out) or
        (body.field == "contact_email" and lead.email_opt_out) or
        (body.field == "name" and lead.name_opt_out)):
        raise HTTPException(409, "El contacto prefirió no compartir ese dato")
    try:
        fields = LeadEdit.model_validate({body.field: body.value})
    except ValidationError:
        raise HTTPException(422, "El dato no tiene el formato esperado") from None
    attribute = "display_name" if body.field == "name" else body.field
    previous = getattr(lead, attribute)
    apply_lead_edit(db, user, lead, fields)
    event(db, user, "candidate_profile_corrected", requirement.id,
          {"lead_id": lead.id, "field": body.field, "value": previous},
          {"lead_id": lead.id, "field": body.field, "value": getattr(lead, attribute),
           "site_id": requirement.site_id, "source": "manual", "role": "admin" if user.role == "admin" else "supervisor"},
          body.evidence)
    db.commit()
    return {"revision": lead.updated_at.isoformat()}


class CandidateInterest(BaseModel):
    interested: bool


@router.put("/requirements/{requirement_id}/candidates/{lead_id}/interest")
def mark_candidate_interest(
    requirement_id: str, lead_id: str, body: CandidateInterest,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    if user.role not in {"resident", "admin"}:
        raise HTTPException(403, "Tu perfil no puede marcar interés")
    lock_org(db, user)
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if requirement.state != "published" or requirement.search_outcome:
        raise HTTPException(409, "El requerimiento debe estar activo")
    lead = _scoped_chat_lead(db, user, requirement.id, lead_id)
    record = _tracking_record(db, user, requirement.id, lead.id, lock=True)
    if record is None or record.review_stage not in DELIVERED_STAGES:
        raise HTTPException(409, "Solo puedes marcar interés en contactos aprobados")
    details = dict(record.review or {})
    interest = dict(details.get("interest", {}))
    if bool(interest.get(user.id)) == body.interested:
        return {"interested": body.interested}
    if body.interested:
        interest[user.id] = utcnow().isoformat()
    else:
        interest.pop(user.id, None)
    details["interest"] = interest
    record.review = details
    record.updated_at = utcnow()
    event(db, user, "candidate_interest", requirement.id, None,
          {"lead_id": lead.id, "interested": body.interested, "site_id": requirement.site_id})
    db.commit()
    return {"interested": body.interested}


class SearchClosure(BaseModel):
    outcome: Literal["agreement", "no_agreement"]
    confirmed_ids: list[str] = Field(default_factory=list)
    version: int = Field(ge=1)
    reason: Evidence | None = None


@router.put("/requirements/{requirement_id}/search-closure")
def close_candidate_search(
    requirement_id: str, body: SearchClosure,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    if user.role not in {"resident", "admin"}:
        raise HTTPException(403, "Tu perfil no puede finalizar la búsqueda")
    lock_org(db, user)
    requirement = requirement_for(db, user, requirement_id, detail=True)
    from .network_bne_lifecycle import ensure_bne_retired
    ensure_bne_retired(db, requirement)
    if user.role == "resident" and user.id != requirement.created_by:
        raise HTTPException(403, "Solo puedes cerrar tus propios requerimientos")
    if requirement.search_outcome:
        if (requirement.search_outcome["outcome"] == body.outcome and
            {row["id"] for row in requirement.search_outcome["confirmed"] if row["id"]} == set(body.confirmed_ids)):
            return requirement.search_outcome
        raise HTTPException(409, "La búsqueda ya tiene un resultado guardado")
    if requirement.state != "published" or requirement.version != body.version:
        raise HTTPException(409, "Actualiza el requerimiento antes de finalizarlo")
    records = list(db.scalars(select(NetworkCandidateFollowUp).where(
        NetworkCandidateFollowUp.org_id == user.org_id,
        NetworkCandidateFollowUp.requirement_id == requirement.id,
    ).with_for_update()))
    ids = {record.lead_id for record in records if record.review_stage == "confirmed"}
    if ids != set(body.confirmed_ids):
        raise HTTPException(409, "Los acuerdos cambiaron. Revisa el resultado antes de finalizar.")
    if bool(ids) != (body.outcome == "agreement"):
        raise HTTPException(422, "El resultado debe coincidir con los acuerdos confirmados")
    if not ids and not body.reason:
        raise HTTPException(422, "Registra el motivo de cierre sin acuerdo")
    confirmed = [{
        "id": lead.id, "name": lead.display_name or "Contacto sin nombre", "specialty": lead.specialty or "",
    } for lead in db.scalars(select(FacebookLead).where(
        FacebookLead.org_id == user.org_id, FacebookLead.id.in_(ids),
    ).order_by(FacebookLead.display_name, FacebookLead.id))]
    if len(confirmed) != len(ids):
        raise HTTPException(409, "Los contactos confirmados cambiaron. Actualiza la solicitud.")
    stamp = utcnow()
    for record in records:
        if record.review_stage != "confirmed":
            record.review_stage = "archived"
            record.version += 1
            record.updated_at = stamp
            record.updated_by = user.id
    review_actions = {action for record in records for action in (record.review or {})}
    completed_stages = ["received", "management"]
    completed_stages += [
        stage for action, stage in (("approve", "enabled"), ("select", "selected"), ("confirm", "confirmed"))
        if action in review_actions or ids
    ]
    requirement.search_outcome = {
        "completed_stages": [*completed_stages, "closed"],
        "outcome": body.outcome, "closed_at": stamp.isoformat(), "by": user.id,
        "reason": body.reason, "confirmed": confirmed,
    }
    requirement.version += 1
    requirement.updated_at = stamp
    for match in db.scalars(select(NetworkMatch).where(
        NetworkMatch.org_id == user.org_id, NetworkMatch.requirement_id == requirement.id,
        NetworkMatch.active.is_(True),
    )):
        match.active = False
    event(db, user, "candidate_search_closed", requirement.id, None, {
        "outcome": body.outcome, "confirmed_count": len(confirmed),
    })
    assigned_reviewers = select(NetworkMembership.user_id).join(
        NetworkMember, NetworkMember.user_id == NetworkMembership.user_id,
    ).where(NetworkMembership.site_id == requirement.site_id, NetworkMember.can_review_network.is_(True))
    recipients = db.scalars(select(User.id).where(
        User.org_id == user.org_id, User.enabled.is_(True),
        (User.role == "admin") | ((User.role == "resident") & User.id.in_(assigned_reviewers)),
    ))
    notify(db, user, recipients, f"candidate-search-closed:{requirement.id}",
           "Búsqueda finalizada: " + requirement.title, "requirement", requirement.id)
    db.commit()
    return requirement.search_outcome


@router.put("/requirements/{requirement_id}/search-closure/review")
def acknowledge_search_closure(
    requirement_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "Tu perfil no puede revisar este cierre")
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if not requirement.search_outcome:
        raise HTTPException(409, "La búsqueda todavía está abierta")
    if not requirement.search_outcome.get("reviewed_at"):
        stamp = utcnow()
        requirement.search_outcome = {
            **requirement.search_outcome, "reviewed_at": stamp.isoformat(), "reviewed_by": user.id,
        }
        event(db, user, "candidate_search_acknowledged", requirement.id, None,
              {"reviewed_at": stamp.isoformat(), "site_id": requirement.site_id})
        db.commit()
    return requirement.search_outcome


class EntryDocumentsInput(BaseModel):
    action: Literal["prepare", "sent", "received", "reviewed"]
    revision: int = Field(ge=0)
    email: str = Field(default="", max_length=150)
    link: str = Field(default="", max_length=1500)
    notes: str = Field(default="", max_length=600)


@router.put("/requirements/{requirement_id}/entry-documents/{lead_id}")
def update_entry_documents(
    requirement_id: str, lead_id: str, body: EntryDocumentsInput,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "Solo gestión puede registrar documentación")
    requirement = requirement_for(db, user, requirement_id, detail=True)
    outcome = requirement.search_outcome or {}
    if outcome.get("outcome") != "agreement" or not any(
        row.get("id") == lead_id for row in outcome.get("confirmed", [])
    ):
        raise HTTPException(409, "Se requiere un cierre con este contratista confirmado")
    lead = _scoped_chat_lead(db, user, requirement_id, lead_id)
    docs = dict(outcome.get("entry_documents") or {})
    previous = docs.get(lead_id) or {}
    if previous.get("revision", 0) != body.revision:
        raise HTTPException(409, "La documentación cambió. Actualiza antes de continuar.")
    status = previous.get("status")
    if body.action == "prepare":
        if status not in {None, "draft"}:
            raise HTTPException(409, "Ya existe un envío registrado")
        email, link = body.email.strip(), body.link.strip()
        try:
            parsed = urlsplit(link)
            safe = parsed.scheme == "https" and bool(parsed.hostname) and "." in parsed.hostname and not parsed.username and not parsed.password
        except ValueError:
            safe = False
        if lead.email_opt_out:
            raise HTTPException(409, "El contratista prefirió no compartir correo")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or email.lower().endswith(".invalid") or not safe:
            raise HTTPException(422, "Ingresa un correo válido y un enlace HTTPS autorizado")
        record = {"email": email, "link": link, "notes": body.notes.strip(), "status": "draft"}
    else:
        expected = {"sent": "draft", "received": "sent", "reviewed": "received"}[body.action]
        if status != expected:
            raise HTTPException(409, "La etapa actual no permite esta acción")
        record = {**previous, "status": body.action}
    record.update({"revision": body.revision + 1, "by": user.id, "actor": actor_name(db, user.id), "at": utcnow().isoformat()})
    docs[lead_id] = record
    requirement.search_outcome = {**outcome, "entry_documents": docs}
    event(db, user, "entry_documents", requirement.id, None,
          {"lead_id": lead_id, "status": record["status"]})
    db.commit()
    return requirement.search_outcome


def _scoped_chat_lead(db: Session, user: User, requirement_id: str, lead_id: str):
    """Authorize BOTH the worksite and the candidate relationship on every call."""
    requirement = requirement_for(db, user, requirement_id, detail=True)
    lead = db.scalar(select(FacebookLead).where(
        FacebookLead.id == lead_id, FacebookLead.org_id == user.org_id
    ))
    if not lead:
        raise HTTPException(404, "Contacto no encontrado")
    tracked = _tracking_record(db, user, requirement.id, lead.id)
    if user.role == "resident" and not can_review_network(db, user):
        if requirement.search_outcome and (tracked is None or tracked.review_stage != "confirmed"):
            raise HTTPException(403, "El contacto no está disponible en este requerimiento")
        if tracked is None or tracked.review_stage not in DELIVERED_STAGES:
            raise HTTPException(403, "El contacto está pendiente de aprobación")
        return lead
    linked = lead.requirement_id == requirement.id or bool(db.scalar(
        select(FacebookNeedAssociation.id).where(
            FacebookNeedAssociation.org_id == user.org_id,
            FacebookNeedAssociation.requirement_id == requirement.id,
            FacebookNeedAssociation.lead_id == lead.id,
            FacebookNeedAssociation.state == "linked",
        )
    ))
    if not linked and not tracked:
        trades = list(db.scalars(select(FacebookLeadTrade.trade).where(
            FacebookLeadTrade.org_id == user.org_id,
            FacebookLeadTrade.lead_id == lead.id,
            FacebookLeadTrade.active.is_(True),
        )))
        if lead.specialty:
            trades.append(lead.specialty)
        if _fit(lead, trades, requirement) is None:
            raise HTTPException(403, "Esta persona no está relacionada con la solicitud")
    return lead


def _reply_mode(lead: FacebookLead) -> str:
    last = lead.last_inbound_at
    config = settings()
    # Only the sender worker receives the Meta token.
    if not (last and config.facebook_messaging_enabled
            and config.facebook_page_id == lead.page_id
            and config.facebook_org_id == lead.org_id):
        return "unavailable"
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age = utcnow() - last
    if timedelta(0) <= age < timedelta(hours=24):
        return "standard"
    if timedelta(hours=24) <= age < timedelta(days=7):
        return "human_agent"
    return "unavailable"


def _can_message(lead: FacebookLead) -> bool:
    return _reply_mode(lead) != "unavailable"


def _operator(db: Session, operator_id: str | None, org_id: str) -> dict:
    operator = db.get(User, operator_id) if operator_id else None
    if operator is None or operator.org_id != org_id:
        return {"author_name": "Equipo GALANT", "author_role": "staff"}
    return {"author_name": actor_name(db, operator.id), "author_role": operator.role}


def _chat_message(row: FacebookChatMessage, author: dict | None = None) -> dict:
    author = dict(author or {})
    if row.operator_role:
        author["author_role"] = row.operator_role
    return {
        "id": row.id,
        "direction": row.direction,
        "state": "pending" if row.state == "pending_human" else row.state,
        "body": row.body,
        "automated": row.direction == "outbound" and row.operator_id is None,
        "channel": "messenger",
        **author,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat() if row.updated_at else row.created_at.isoformat(),
        "error": row.error if row.state in {"failed", "uncertain"} else None,
    }


def _internal_message(row: NetworkCandidateChatNote) -> dict:
    return {
        "id": row.id, "direction": "outbound", "state": "internal",
        "body": row.body, "automated": False, "channel": "internal",
        "author_name": row.author_name, "author_role": row.author_role,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.created_at.isoformat(), "error": None,
    }


@router.get("/requirements/{requirement_id}/candidates/{lead_id}/chat")
def candidate_chat(
    requirement_id: str,
    lead_id: str,
    known_revision: str | None = Query(default=None, max_length=64),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lead = _scoped_chat_lead(db, user, requirement_id, lead_id)
    return _read_chat(db, user, lead, known_revision, requirement_id)


def _read_chat(db, user, lead, known_revision, requirement_id=None):
    rows = list(db.scalars(select(FacebookChatMessage).where(
        FacebookChatMessage.org_id == user.org_id,
        FacebookChatMessage.lead_id == lead.id,
    )))
    note_model = NetworkCandidateChatNote if requirement_id else FacebookDirectoryNote
    note_query = select(note_model).where(
        note_model.org_id == user.org_id, note_model.lead_id == lead.id)
    if requirement_id:
        note_query = note_query.where(NetworkCandidateChatNote.requirement_id == requirement_id)
    notes = list(db.scalars(note_query))
    authors = {operator_id: _operator(db, operator_id, user.org_id)
               for operator_id in {row.operator_id for row in rows if row.operator_id}}
    history = [_chat_message(row, authors.get(row.operator_id)) for row in rows]
    history.extend(_internal_message(note) for note in notes)
    def sort_key(message):
        stamp = datetime.fromisoformat(message["created_at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp, message["id"]
    history.sort(key=sort_key)
    revision = sha256(json.dumps(history, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    can_write = user.role == "admin" or (
        "candidates_write" in effective_permissions(user.role, db.get(NetworkMember, user.id))
    )
    if requirement_id and requirement_for(db, user, requirement_id, detail=True).search_outcome:
        can_write = False
    manage_automation = bool(requirement_id and can_review_network(db, user)
                             and not requirement_for(db, user, requirement_id, detail=True).search_outcome)
    reply_mode = _reply_mode(lead) if can_write else "unavailable"
    can_reply = reply_mode != "unavailable"
    return {
        "lead_id": lead.id,
        "name": lead.display_name,
        "messages": None if known_revision == revision else history,
        "revision": revision,
        "can_write": can_write,
        "automation": {"paused": lead.ai_paused or lead.needs_support} if manage_automation else None,
        "can_reply": can_reply,
        "reply_mode": reply_mode,
        "reply_notice": (
            "Respuesta manual por Messenger (hasta 7 días). Solo responde a su consulta, sin promociones." if reply_mode == "human_agent" else
            "Puedes enviar a la cola de Messenger. Revisa la confirmación de Meta." if can_reply else
            "Messenger no disponible: revisa la conexión o el plazo de 7 días. Si venció, usa otro contacto de la ficha o espera un nuevo mensaje. Las notas internas no se envían."
            if can_write else "Tu perfil puede consultar el historial."
        ),
    }


class ResidentReply(BaseModel):
    message: str = Field(min_length=1, max_length=550)
    channel: Literal["messenger", "internal"] = "messenger"
    human_response: bool = False


@router.post("/requirements/{requirement_id}/candidates/{lead_id}/chat", status_code=202)
def candidate_reply(
    requirement_id: str,
    lead_id: str,
    body: ResidentReply,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    if user.role not in {"admin", "resident"}:
        raise HTTPException(403, "No tienes permiso para escribir en esta conversación")
    lock_org(db, user)
    if requirement_for(db, user, requirement_id, detail=True).search_outcome:
        raise HTTPException(409, "La búsqueda ya está cerrada")
    lead = _scoped_chat_lead(db, user, requirement_id, lead_id)
    return _write_chat(db, user, lead, body, requirement_id)


class ChatOperatorControl(BaseModel):
    paused: bool


@router.put("/requirements/{requirement_id}/candidates/{lead_id}/chat/control")
def set_chat_operator_control(
    requirement_id: str, lead_id: str, body: ChatOperatorControl,
    user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    from .facebook_crm import LeadEdit, apply_lead_edit

    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "Tu perfil no puede cambiar el control del chat")
    requirement = requirement_for(db, user, requirement_id, detail=True)
    if requirement.state != "published" or requirement.search_outcome:
        raise HTTPException(409, "El requerimiento debe estar activo")
    lead = _scoped_chat_lead(db, user, requirement.id, lead_id)
    db.refresh(lead, with_for_update=True)
    if lead.ai_paused != body.paused or (not body.paused and lead.needs_support):
        edit = LeadEdit(ai_paused=True) if body.paused else LeadEdit(ai_paused=False, needs_support=False)
        apply_lead_edit(db, user, lead, edit)
        event(db, user, "candidate_chat_control", requirement.id, None,
              {"lead_id": lead.id, "paused": body.paused, "site_id": requirement.site_id})
        db.commit()
    return {"paused": body.paused}


def _write_chat(db, user, lead, body, requirement_id=None):
    # Prevent concurrent manual and AI pending drafts for the same conversation.
    db.refresh(lead, with_for_update=True)
    operator_role = "supervisor" if requirement_id and user.role == "resident" and can_review_network(db, user) else user.role
    message_text = body.message.strip()
    if not message_text:
        raise HTTPException(422, "Escribe un mensaje")
    if body.channel == "internal":
        note_model = NetworkCandidateChatNote if requirement_id else FacebookDirectoryNote
        query = select(note_model.id).where(
            note_model.org_id == user.org_id, note_model.lead_id == lead.id,
            note_model.author_id == user.id, note_model.body == message_text,
            note_model.created_at >= utcnow() - timedelta(seconds=20))
        if requirement_id:
            query = query.where(NetworkCandidateChatNote.requirement_id == requirement_id)
        duplicate = db.scalar(query.limit(1))
        if duplicate:
            raise HTTPException(409, "Este mensaje interno ya está registrado")
        note = note_model(
            org_id=user.org_id, lead_id=lead.id,
            **({"requirement_id": requirement_id} if requirement_id else {}),
            author_id=user.id, author_name=actor_name(db, user.id),
            author_role=operator_role, body=message_text,
        )
        db.add(note)
        db.flush()
        result = _internal_message(note)
        db.commit()
        return result
    reply_mode = _reply_mode(lead)
    if reply_mode == "unavailable":
        raise HTTPException(409, "Messenger no permite responder ahora. Revisa la conexión o el plazo de 7 días.")
    if reply_mode == "human_agent" and not body.human_response:
        raise HTTPException(422, "Confirma que es una respuesta humana a la consulta del contacto, sin promociones.")
    for earlier in db.scalars(select(FacebookChatMessage).where(
        FacebookChatMessage.org_id == user.org_id,
        FacebookChatMessage.lead_id == lead.id,
        FacebookChatMessage.direction == "outbound",
        FacebookChatMessage.state.in_(["pending", "pending_human", "sending", "sent", "uncertain"]),
        FacebookChatMessage.operator_id == user.id,
        FacebookChatMessage.created_at >= utcnow() - timedelta(seconds=20),
    )):
        if earlier.body.strip() == message_text:
            raise HTTPException(409, "Este mensaje ya está registrado; revisa su estado en el historial")
    for pending in db.scalars(select(FacebookChatMessage).where(
        FacebookChatMessage.org_id == user.org_id,
        FacebookChatMessage.lead_id == lead.id,
        FacebookChatMessage.direction == "outbound",
        FacebookChatMessage.operator_id.is_(None),
        FacebookChatMessage.state.in_(["pending", "ai_pending", "drafting"]),
    )):
        pending.state = "cancelled"
    message = FacebookChatMessage(
        org_id=user.org_id, lead_id=lead.id, page_id=lead.page_id,
        direction="outbound", state="pending_human" if reply_mode == "human_agent" else "pending",
        operator_id=user.id, operator_role=operator_role, body=message_text,
    )
    db.add(message)
    db.commit()
    return _chat_message(message, _operator(db, user.id, user.org_id))


def _directory_role(user):
    if user.role not in {"admin", "resident"}:
        raise HTTPException(403, "No tienes permiso para consultar el directorio")


def _directory_lead(db, user, lead_id):
    _directory_role(user)
    lead = db.scalar(select(FacebookLead).where(
        FacebookLead.id == lead_id, FacebookLead.org_id == user.org_id))
    if lead is None:
        raise HTTPException(404, "Ficha no encontrada")
    return lead


@router.get("/contractors-directory")
def contractors_directory(
    q: str = Query(default="", max_length=160),
    trade: str = Query(default="", max_length=120),
    smart: bool = False,
    site_id: str = "",
    commune: str = Query(default="", max_length=120),
    available: bool = False,
    availability_state: Literal["all", "available", "future", "unknown"] = "all",
    interested: bool = False,
    sort: Literal["affinity", "recent", "availability", "experience"] = "affinity",
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=24, ge=1, le=60),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    """Use current organization records and active trades, not a second CRM."""
    _directory_role(user)
    trades_by_id = {}
    for row in db.scalars(select(FacebookLeadTrade).where(
            FacebookLeadTrade.org_id == user.org_id, FacebookLeadTrade.active.is_(True))):
        trades_by_id.setdefault(row.lead_id, []).append(canonical_trade(row.trade))
    wanted, needle = normalized_trade(trade), plain(q)
    query_trades = {normalized_trade(value) for value in trade_terms(q)}
    site = require_site(db, user, site_id, write=True) if smart and site_id else None
    saved = set(db.scalars(select(FacebookDirectoryInterest.lead_id).where(
        FacebookDirectoryInterest.user_id == user.id, FacebookDirectoryInterest.site_id == site.id,
    ))) if site else set()
    by_trade = {}
    evaluations = {}
    if site:
        requests = db.scalars(select(NetworkRequirement).where(
            NetworkRequirement.org_id == user.org_id, NetworkRequirement.site_id == site.id,
            NetworkRequirement.state == "published", NetworkRequirement.search_outcome.is_(None),
        ).order_by(NetworkRequirement.created_at.desc(), NetworkRequirement.id))
        requests = list(requests)
        for request in requests:
            for key in {normalized_trade(value) for value in (trade_terms(request.specialty) or [request.specialty])}:
                by_trade.setdefault(key, []).append(request)
        if requests:
            evaluation_query = select(NetworkCandidateFollowUp).where(
                NetworkCandidateFollowUp.org_id == user.org_id,
                NetworkCandidateFollowUp.requirement_id.in_([request.id for request in requests]),
            )
            if not can_review_network(db, user):
                evaluation_query = evaluation_query.where(NetworkCandidateFollowUp.review_stage.in_(DELIVERED_STAGES))
            evaluations = {(row.requirement_id, row.lead_id): row for row in db.scalars(evaluation_query)}
    rows, total, available_count, without_commune = [], 0, 0, 0
    counts, areas = {}, {}
    area_filter = plain(commune)
    for lead in db.scalars(select(FacebookLead).where(
        FacebookLead.org_id == user.org_id
    ).order_by(FacebookLead.updated_at.desc(), FacebookLead.id).execution_options(yield_per=100)):
        trades = list(dict.fromkeys(trades_by_id.get(lead.id, []) or
                                   ([canonical_trade(lead.specialty)] if lead.specialty else [])))
        keys = {normalized_trade(value) for value in trades}
        name = lead.display_name or "Contacto sin nombre"
        communes = list(dict.fromkeys(lead.work_communes or ([lead.work_area] if lead.work_area else [])))
        searchable = plain(" ".join([name, lead.company or "", lead.work_area or "", *communes, *trades]))
        if needle and not (needle in searchable or keys.intersection(query_trades)):
            continue
        if smart:
            counts[""] = counts.get("", 0) + 1
            for value in trades:
                counts[value] = counts.get(value, 0) + 1
        if (trade == "__unclassified" and trades) or (trade and trade != "__unclassified" and wanted not in keys):
            continue
        declared = _date(lead.availability)
        is_available = smart and bool((declared and declared <= today())
                                      or _declares_immediate_availability(lead.availability))
        declared_state = "available" if is_available else "future" if declared else "unknown"
        if smart and ((available and not is_available) or (interested and lead.id not in saved)
                      or (availability_state != "all" and availability_state != declared_state)):
            continue
        for value in communes if smart else []:
            areas[value] = areas.get(value, 0) + 1
        if smart and area_filter and not any(plain(value) == area_filter for value in communes):
            continue
        if smart or offset <= total < offset + limit:
            row = {
                "id": lead.id, "name": name, "company": lead.company or "",
                "trades": trades, "work_area": lead.work_area or "",
                "work_communes": lead.work_communes or [],
                "workers": lead.workers, "experience": lead.experience or "",
                "availability": lead.availability or "", "interest": lead.interest_type,
                "updated_at": lead.updated_at.isoformat(),
                "phone": "" if lead.phone_opt_out else lead.contact_phone or "",
                "email": "" if lead.email_opt_out else lead.contact_email or "",
            }
            if smart:
                matches = {}
                for key in keys:
                    for request in by_trade.get(key, []):
                        matches[request.id] = request
                ranked = sorted(((request, _fit(lead, trades, request)) for request in matches.values()),
                                key=lambda item: -(item[1]["compatibility"] if item[1] else 0))
                handoff = _handoff_fields(lead, trades)
                tracked = evaluations.get((ranked[0][0].id, lead.id)) if ranked else None
                evaluation = (tracked.review or {}) if tracked else {}
                score = (evaluation.get("evaluate") or {}).get("score")
                row.update({
                    "evaluation_score": score if not evaluation.get("reopen") or
                        (evaluation.get("evaluate") or {}).get("at", "") > (evaluation.get("reopen") or {}).get("at", "") else None,
                    "matches": [{"id": request.id, "title": request.title, "score": fit["compatibility"]}
                                for request, fit in ranked[:12] if fit],
                    "matched_total": len(ranked), "best_affinity": ranked[0][1] if ranked else None,
                    "is_available": is_available, "interested": lead.id in saved,
                    "same_commune": bool(site and site.public_area and any(plain(value) == plain(site.public_area) for value in communes)),
                    "essential_completed": handoff["completed"], "essential_total": handoff["total"],
                    "essential_missing": handoff["missing"],
                })
            rows.append((lead, row))
        available_count += is_available
        without_commune += not communes
        total += 1
    if smart:
        if sort == "affinity":
            rows.sort(key=lambda item: (-(item[1]["best_affinity"] or {}).get("compatibility", 0),
                                        not item[1]["is_available"], not item[1]["same_commune"]))
        elif sort == "availability":
            rows.sort(key=lambda item: (not item[1]["is_available"], not item[1]["same_commune"]))
        elif sort == "experience":
            def experience(item):
                years = re.search(r"\b(\d{1,2})\s+años?\b", item[1]["experience"], re.IGNORECASE)
                return -int(years[1]) if years else 1
            rows.sort(key=experience)
        rows = rows[offset:offset + limit]
    for lead, row in rows:
        profile = contact_profile(lead)
        row.update(summary=profile["summary"], missing=profile["missing"])
    result = {"rows": [row for _, row in rows], "total": total, "can_delete": user.role == "admin"}
    if smart:
        result.update(trade_counts=counts, communes=areas, available_count=available_count, interested_count=len(saved),
                      without_commune=without_commune,
                      work_area=site.public_area if site else "")
    return result


class DirectoryInterestInput(BaseModel):
    site_id: str
    interested: bool


@router.put("/contractors-directory/{lead_id}/interest")
def directory_interest(lead_id: str, body: DirectoryInterestInput,
                       user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    site = require_site(db, user, body.site_id, write=True)
    lock_org(db, user)
    _directory_lead(db, user, lead_id)
    key = (user.id, site.id, lead_id)
    record = db.get(FacebookDirectoryInterest, key)
    if body.interested and record is None:
        db.add(FacebookDirectoryInterest(user_id=user.id, site_id=site.id, lead_id=lead_id))
    elif not body.interested and record is not None:
        db.delete(record)
    db.commit()
    return {"interested": body.interested}


def _directory_record(db, user, lead):
    admin = user.role == "admin"
    view_evidence = can_review_network(db, user)
    records = select(NetworkCandidateFollowUp, NetworkRequirement.title, Worksite.name).join(
        NetworkRequirement, NetworkRequirement.id == NetworkCandidateFollowUp.requirement_id,
    ).join(Worksite, Worksite.id == NetworkRequirement.site_id).where(
        NetworkCandidateFollowUp.org_id == user.org_id, NetworkCandidateFollowUp.lead_id == lead.id,
    )
    if not admin:
        records = records.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
        if not view_evidence:
            records = records.where(NetworkCandidateFollowUp.review_stage.in_(DELIVERED_STAGES))
    details = dict(lead.directory_details or {})
    if not admin:
        details.pop("notes", None)
    edits = []
    if admin:
        edits = [{
            "id": row.id, "author": actor_name(db, row.user_id), "at": row.created_at,
            "reason": (row.changes or {}).get("reason", ""),
        } for row in db.scalars(select(OpsChange).where(
            OpsChange.org_id == user.org_id,
            OpsChange.entity_type == "network_directory_profile_edited",
            OpsChange.entity_id == lead.id,
        ).order_by(OpsChange.created_at.desc(), OpsChange.id).limit(30))]
    return {
        "name": lead.display_name or "Contacto sin nombre", "company": lead.company,
        "specialty": lead.specialty, "work_area": lead.work_area,
        "experience": lead.experience, "availability": lead.availability,
        "workers": lead.workers, "entity_type": lead.entity_type, "team_available": lead.team_available,
        "phone": "" if lead.phone_opt_out else lead.contact_phone,
        "email": "" if lead.email_opt_out else lead.contact_email,
        "opt_out": {"name": lead.name_opt_out, "phone": lead.phone_opt_out, "email": lead.email_opt_out},
        "revision": lead.updated_at.isoformat(),
        "details": details,
        "edits": edits,
        "records": [{
            "id": row.id, "title": title, "site": site, "stage": row.review_stage,
            "updated_at": row.updated_at,
            "evaluated": "evaluate" in (row.review or {}),
            "evaluation": (row.review or {}).get("evaluate") if view_evidence else None,
        } for row, title, site in db.execute(records.order_by(
            NetworkCandidateFollowUp.updated_at.desc(),
        ).limit(50))],
        "can_edit": admin,
    }


@router.get("/contractors-directory/{lead_id}/profile")
def directory_profile(
    lead_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db),
):
    return _directory_record(db, user, _directory_lead(db, user, lead_id))


class DirectoryProfileEdit(BaseModel):
    revision: str
    evidence: Evidence
    changes: dict[Literal[
        "name", "company", "specialty", "workers", "availability", "work_area", "experience",
        "entity_type", "team_available", "contact_phone", "contact_email",
    ], str | int | bool] = Field(default_factory=dict)
    tools: str | None = Field(default=None, max_length=700)
    work_summary: str | None = Field(default=None, max_length=1200)
    notes: str | None = Field(default=None, max_length=2000)


@router.patch("/contractors-directory/{lead_id}/profile")
def edit_directory_profile(
    lead_id: str, body: DirectoryProfileEdit,
    user: User = Depends(administrator), db: Session = Depends(get_db),
):
    from pydantic import ValidationError
    from .facebook_crm import LeadEdit, apply_lead_edit

    lock_org(db, user)
    lead = _directory_lead(db, user, lead_id)
    db.refresh(lead, with_for_update=True)
    if lead.updated_at.isoformat() != body.revision:
        raise HTTPException(409, "La ficha cambió. Actualiza antes de editar.")
    opt_out = {"name": lead.name_opt_out, "contact_phone": lead.phone_opt_out, "contact_email": lead.email_opt_out}
    if any(opt_out.get(field) for field in body.changes):
        raise HTTPException(409, "El contacto prefirió no compartir uno de esos datos")
    try:
        edits = LeadEdit.model_validate(body.changes)
    except ValidationError:
        raise HTTPException(422, "Revisa los valores y formatos de la ficha") from None
    fields = {field: "display_name" if field == "name" else field for field in body.changes}
    before = {field: getattr(lead, attr) for field, attr in fields.items()}
    previous_details = lead.directory_details or {}
    apply_lead_edit(db, user, lead, edits)
    declared = body.model_dump(include={"tools", "work_summary", "notes"}, exclude_none=True)
    lead.directory_details = {**previous_details, **{field: value.strip() for field, value in declared.items()}}
    event(db, user, "directory_profile_edited", lead.id,
          {"fields": before, "details": previous_details},
          {"fields": {field: getattr(lead, attr) for field, attr in fields.items()},
           "details": lead.directory_details, "source": "manual", "role": "admin"}, body.evidence)
    db.commit()
    return _directory_record(db, user, lead)


@router.get("/contractors-directory/{lead_id}/chat")
def directory_chat(lead_id: str, known_revision: str | None = Query(default=None, max_length=64),
                   user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    return _read_chat(db, user, _directory_lead(db, user, lead_id), known_revision)


@router.post("/contractors-directory/{lead_id}/chat", status_code=202)
def directory_reply(lead_id: str, body: ResidentReply, user: User = Depends(authorized_user),
                    db: Session = Depends(get_db)):
    return _write_chat(db, user, _directory_lead(db, user, lead_id), body)


@router.delete("/contractors-directory/{lead_id}")
def delete_directory_contact(lead_id: str, user: User = Depends(administrator),
                             db: Session = Depends(get_db)):
    return remove_contact(db, user, lead_id)
