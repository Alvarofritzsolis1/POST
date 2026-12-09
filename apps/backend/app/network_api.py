"""Operational collaboration inside GALANT POST, backed by the shared database."""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User, utcnow
from .facebook_crm_models import FacebookLead
from .network_models import (
    NetworkAward,
    NetworkBnePublication,
    NetworkCapacity,
    NetworkCandidateFollowUp,
    NetworkConversation,
    NetworkCoordination,
    NetworkFacebookPost,
    NetworkItem,
    NetworkMatch,
    NetworkMembership,
    NetworkMessage,
    NetworkNotification,
    NetworkParticipant,
    NetworkPendingItem,
    NetworkRequirement,
    NetworkZone,
    NetworkWorksiteZone,
)
from .network_history import history_view
from .network_bne_lifecycle import ensure_bne_retired
from .network_candidates import candidate_management_summaries
from .galancito_communes import commune_catalog
from .network_analytics import analysis_csv, search_analysis
from .network_facebook import (
    confirmed_post_page, enqueue, has_open_post, public_caption, registration_eligible,
    registration_post_id, requirement_posts, status_view,
)
from .network_posters import store_poster, verified_poster_path
from .network_ad_copy import draft_summary, summary_safe, editorial_diagnostics
from .network_schemas import (
    AmendmentInput,
    AwardEdit,
    AwardInput,
    AwardRevision,
    CapacityInput,
    CoordinationEdit,
    InterestInput,
    MessageInput,
    ParticipantInput,
    RequirementInput,
    Renewal,
)
from .network_service import (
    actor_name,
    allocation,
    assigned_sites,
    award_view,
    capacity_for,
    capacity_view,
    can_review_network,
    check_version,
    clearance,
    committed_workers,
    key,
    coordination_records,
    coordination_view,
    event,
    lock_org,
    manages,
    match_score,
    notify,
    participant_for,
    rebuild_matches,
    record_for,
    require_awarder,
    require_site,
    requirement_for,
    requirement_view,
    workflow_progress,
    management_assignments,
    eligible_management,
    site_users,
    today,
)
from .ops_models import Contractor, ContractorWorksite, OpsChange, Worksite
from .security import administrator, authorized_user

router = APIRouter(prefix="/api/v1/network", tags=["Red de Obras"])


def pagination(query, db, limit, offset):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    return list(db.scalars(query.limit(limit).offset(offset))), total


def scoped_requirements(db, user, include_archived=False, scoped_review=False):
    query = select(NetworkRequirement).where(
        NetworkRequirement.org_id == user.org_id,
        NetworkRequirement.state != "deleted",
    )
    if not include_archived:
        query = query.where(NetworkRequirement.state != "archived")
    if user.role == "resident" and scoped_review:
        return query.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
    if user.role == "resident":
        query = query.where(
            (NetworkRequirement.state != "draft")
            | (
                NetworkRequirement.site_id.in_(assigned_sites(db, user))
                & ((NetworkRequirement.return_reason == "") | (NetworkRequirement.created_by == user.id))
            )
        )
    elif user.role not in {"admin", "supervisor", "analyst"}:
        query = query.where(NetworkRequirement.state != "draft")
    return query


def worksite_zone_name(user):
    zone = select(NetworkZone.name).join(NetworkWorksiteZone, NetworkWorksiteZone.zone_id == NetworkZone.id).where(
        NetworkWorksiteZone.site_id == Worksite.id, NetworkZone.org_id == user.org_id,
    ).correlate(Worksite).scalar_subquery()
    return func.coalesce(zone, Worksite.public_area)


def worksite_accepting_activity(user):
    active = select(NetworkWorksiteZone.active & func.coalesce(NetworkZone.active, True)).outerjoin(
        NetworkZone, (NetworkZone.id == NetworkWorksiteZone.zone_id) & (NetworkZone.org_id == user.org_id),
    ).where(NetworkWorksiteZone.site_id == Worksite.id).correlate(Worksite).scalar_subquery()
    return func.coalesce(active, True)


def require_active_network_site(db, user, site_id):
    active = db.scalar(select(worksite_accepting_activity(user)).where(
        Worksite.id == site_id, Worksite.org_id == user.org_id,
    ))
    if not active:
        raise HTTPException(409, "La obra o su zona está inactiva para nuevas publicaciones")


@router.get("/catalog")
def catalog(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    sites = db.execute(select(Worksite, worksite_zone_name(user), worksite_accepting_activity(user))
                       .where(Worksite.org_id == user.org_id).order_by(Worksite.name)).all()
    links = list(
        db.scalars(
            select(ContractorWorksite).where(ContractorWorksite.org_id == user.org_id)
        )
    )
    return {
        "communes": commune_catalog(),
        "can_review_requirements": can_review_network(db, user),
        "sites": [
            {"id": s.id, "name": s.name, "editable": manages(db, user, s.id), "public_location": s.public_area, "network_zone": zone, "network_active": active,
             "management_recipients": [{"id": manager.id, "role": manager.role, "name": actor_name(db, manager.id)} for manager in eligible_management(db, user, s.id)] if manages(db, user, s.id) else []}
            for s, zone, active in sites
        ],
        "contractors": [
            {
                "id": c.id,
                "name": c.name,
                "rut": c.rut,
                "site_ids": [
                    l.worksite_id
                    for l in links
                    if l.contractor_id == c.id and l.contract_status == "active"
                ],
            }
            for c in db.scalars(
                select(Contractor)
                .where(Contractor.org_id == user.org_id)
                .order_by(Contractor.name)
            )
        ],
        "specialties": sorted(
            {
                key(s): s
                for s in db.scalars(
                    select(NetworkCapacity.specialty)
                    .where(NetworkCapacity.org_id == user.org_id)
                    .union(
                        select(NetworkRequirement.specialty).where(
                            NetworkRequirement.org_id == user.org_id
                        )
                    )
                )
            }.values()
        ),
    }


@router.get("/contractors/{contractor_id}/clearance")
def contractor_clearance(
    contractor_id: str,
    site_id: str,
    period: str,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    from .monthly_api import valid_period

    try:
        valid_period(period)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    record_for(db, Contractor, user, contractor_id)
    require_site(db, user, site_id, write=True)
    return clearance(db, user, contractor_id, site_id, period)


@router.get("/requirements")
def requirements(
    site_id: str | None = None,
    specialty: str = "",
    zone: str = "",
    q: str = "",
    priority: str = "",
    mine: bool = False,
    hub: bool = False,
    hub_group: Literal["all", "action", "wait", "done"] = "all",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    management_group: Literal["all", "active", "ready", "incomplete", "contacts", "done"] = "all",
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    reviewer = hub and can_review_network(db, user)
    query = scoped_requirements(db, user, scoped_review=reviewer)
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if user.role == "resident" and mine and not reviewer:
        query = query.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
    if hub and user.role == "resident" and not reviewer:
        query = query.where((NetworkRequirement.state != "draft") | (NetworkRequirement.created_by == user.id))
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    if hub and zone:
        query = query.where(NetworkRequirement.site_id.in_(select(Worksite.id).where(Worksite.org_id == user.org_id, worksite_zone_name(user) == zone)))
    count_query = query
    if q:
        pattern = "%" + q[:180].strip() + "%"
        title = NetworkRequirement.title.ilike(pattern)
        if hub:
            site_match = select(Worksite.id).where(
                Worksite.id == NetworkRequirement.site_id,
                Worksite.org_id == user.org_id,
                Worksite.name.ilike(pattern),
            ).exists()
            contact_match = select(NetworkCandidateFollowUp.id).join(
                FacebookLead, FacebookLead.id == NetworkCandidateFollowUp.lead_id,
            ).where(
                NetworkCandidateFollowUp.org_id == user.org_id,
                FacebookLead.org_id == user.org_id,
                NetworkCandidateFollowUp.requirement_id == NetworkRequirement.id,
                NetworkCandidateFollowUp.review_stage.in_(["enabled", "selected", "confirmed"]),
                FacebookLead.display_name.ilike(pattern),
            ).exists()
            if user.role == "resident":
                contact_match = contact_match & NetworkRequirement.site_id.in_(assigned_sites(db, user))
            zone_match = select(Worksite.id).where(Worksite.id == NetworkRequirement.site_id, Worksite.org_id == user.org_id,
                Worksite.public_area.ilike(pattern) | worksite_zone_name(user).ilike(pattern)).exists()
            private_note = NetworkRequirement.description.ilike(pattern)
            if user.role == "resident":
                private_note = private_note & NetworkRequirement.site_id.in_(assigned_sites(db, user))
            query = query.where(title | NetworkRequirement.specialty.ilike(pattern) | site_match | zone_match | private_note | contact_match)
        else:
            query = query.where(title)
    if priority:
        priority_filter = NetworkRequirement.priority.in_(["high", "urgent"]) if priority == "attention" else NetworkRequirement.priority == priority
        query = query.where(priority_filter)
        count_query = count_query.where(priority_filter)
    counts = None
    order = [NetworkRequirement.created_at.desc(), NetworkRequirement.id]
    if hub:
        delivered = select(NetworkCandidateFollowUp.id).where(
            NetworkCandidateFollowUp.org_id == user.org_id,
            NetworkCandidateFollowUp.requirement_id == NetworkRequirement.id,
            NetworkCandidateFollowUp.review_stage.in_(["enabled", "selected", "confirmed"]),
        ).exists()
        can_act = (NetworkRequirement.created_by == user.id) if user.role == "resident" else (
            NetworkRequirement.id.is_not(None) if user.role == "admin" else NetworkRequirement.id.is_(None)
        )
        review_scope = NetworkRequirement.id.is_(None)
        if can_review_network(db, user):
            review_scope = (NetworkRequirement.site_id.in_(assigned_sites(db, user))
                            if user.role == "resident" else NetworkRequirement.id.is_not(None))
        group = case(
            ((NetworkRequirement.search_outcome.is_not(None)) | NetworkRequirement.state.in_(["archived", "cancelled"]), "done"),
            (can_act & ((NetworkRequirement.state == "draft") | delivered), "action"),
            (review_scope & (NetworkRequirement.state == "published") & ~delivered, "action"),
            else_="wait",
        )
        def count_groups(source):
            result = {"all": 0, "action": 0, "wait": 0, "done": 0}
            grouped = source.with_only_columns(group.label("hub_group"), func.count(NetworkRequirement.id)).group_by("hub_group")
            for name, count in db.execute(grouped):
                result[name] = count
                result["all"] += count
            return result
        counts = count_groups(count_query)
        matched_counts = count_groups(query) if q else counts
        if hub_group != "all":
            query = query.where(group == hub_group)
        order.insert(0, case((group == "action", 0), (group == "wait", 1), else_=2))
    management_counts = None
    management_reviews = {}
    management_view = hub and (reviewer or user.role == "supervisor")
    if management_view:
        scoped = list(db.scalars(query))
        active = [row for row in scoped if not row.search_outcome and row.state not in {"archived", "cancelled"}]
        active_ids = {row.id for row in active}
        management_reviews = candidate_management_summaries(db, user, active)
        progress = workflow_progress(db, user, list(active_ids))
        delivered = {
            row.id: sum(progress.get(row.id, {}).get(stage, 0) for stage in ("enabled", "selected", "confirmed"))
            for row in active
        }
        management_counts = {
            "active": len(active), "done": len(scoped) - len(active),
            "ready": sum(review["ready"] for review in management_reviews.values()),
            "incomplete": sum(review["incomplete"] for review in management_reviews.values()),
            "contacts": sum(delivered.values()),
        }
        if management_group != "all":
            if management_group == "done":
                matching = [row.id for row in scoped if row.id not in active_ids]
            elif management_group == "active":
                matching = list(active_ids)
            elif management_group == "contacts":
                matching = [row_id for row_id, count in delivered.items() if count]
            else:
                matching = [row_id for row_id, review in management_reviews.items() if review[management_group]]
            query = query.where(NetworkRequirement.id.in_(matching))
            matched_counts = count_groups(query)
        order.insert(0, case((NetworkRequirement.priority == "urgent", 0),
                             (NetworkRequirement.priority == "high", 1), else_=2))
    if hub:
        total = matched_counts[hub_group]
        grouped_rows = list(db.execute(query.add_columns(group.label("hub_group")).order_by(*order).limit(limit).offset(offset)))
        rows = [row for row, _ in grouped_rows]
        groups = {row.id: group_name for row, group_name in grouped_rows}
    else:
        rows, total = pagination(query.order_by(*order), db, limit, offset)
        groups = {}
    progress = workflow_progress(db, user, [r.id for r in rows])
    assignments = management_assignments(db, user, [row.id for row in rows]) if hub else {}
    candidate_names = {}
    if hub and rows:
        for req_id, stage, name in db.execute(select(NetworkCandidateFollowUp.requirement_id, NetworkCandidateFollowUp.review_stage, FacebookLead.display_name).join(FacebookLead, FacebookLead.id == NetworkCandidateFollowUp.lead_id).where(NetworkCandidateFollowUp.org_id == user.org_id, FacebookLead.org_id == user.org_id, NetworkCandidateFollowUp.requirement_id.in_([r.id for r in rows if manages(db, user, r.site_id)]), NetworkCandidateFollowUp.review_stage.in_(["selected", "confirmed"])).order_by(FacebookLead.display_name, FacebookLead.id)):
            if name:
                candidate_names.setdefault(req_id, {}).setdefault(stage, []).append(name)
    if management_view:
        management_reviews.update(candidate_management_summaries(
            db, user, [row for row in rows if row.id not in management_reviews and row.search_outcome],
        ))
    row_zones = dict(db.execute(select(Worksite.id, worksite_zone_name(user)).where(
        Worksite.org_id == user.org_id, Worksite.id.in_({row.site_id for row in rows}),
    )).all()) if hub and rows else {}
    views = []
    for row in rows:
        view = requirement_view(db, user, row, progress=progress.get(row.id, {}), assignment=assignments.get(row.id))
        if hub:
            view["hub_group"] = groups[row.id]
            own = manages(db, user, row.site_id)
            view["search_result"] = row.search_outcome.get("outcome") if row.search_outcome and own else None
            view["completed_stages"] = row.search_outcome.get("completed_stages") if row.search_outcome and own else None
            view["hub_names"] = ([item["name"] for item in row.search_outcome.get("confirmed", []) if item.get("name")] if row.search_outcome and own else candidate_names.get(row.id, {}).get(view["search_stage"], []))
            view["hub_zone"] = row_zones.get(row.site_id) or ""
        if management_view:
            view["management_review"] = management_reviews.get(row.id)
        views.append(view)
    result = {"rows": views, "total": total}
    if management_counts is not None:
        result["management_counts"] = management_counts
        result["management_source_limited"] = any(review["source_limited"] for review in management_reviews.values())
    if counts is not None:
        result["counts"] = counts
        result["matched_counts"] = matched_counts
    return result

class DraftCopyInput(BaseModel):
    site_id: str
    specialty: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=8, max_length=2500)


@router.post("/requirements/summary-suggestion")
def requirement_summary_suggestion(body: DraftCopyInput, user: User = Depends(authorized_user),
                                   db: Session = Depends(get_db)):
    """User-initiated/idle drafting, never publishes; actual AI is optional."""
    site = require_site(db, user, body.site_id, write=True)
    # Filtra los dos campos antes de llamar al escritor de IA.
    site_name = key(site.name)
    for value in (body.specialty, body.description):
        normalized = key(value)
        if site_name and site_name in normalized:
            raise HTTPException(422, "Quita el nombre interno de la obra de las labores públicas")
        if re.search(r"(?:https?://|www\.|@|\+?\d[\d .-]{7,}\d|\b(?:rut|telefono|correo|direccion|calle|avenida|pasaje)\b)",
                     normalized):
            raise HTTPException(422, "Quita direcciones y datos de contacto antes de mejorar el anuncio con IA")
    suggestion, source = draft_summary(db, org_id=user.org_id, description=body.description,
                                       specialty=body.specialty)
    if not summary_safe(suggestion, body.description, site_name=site.name):
        raise HTTPException(422, "La descripción incluye datos que deben revisarse antes de publicar")
    return {"suggestion": suggestion, "source": source,
            **editorial_diagnostics(body.description, body.specialty)}


@router.get("/requirements/{record_id}/poster")
def requirement_poster(record_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    """Private authenticated preview; enforce site permissions on every read."""
    row = requirement_for(db, user, record_id, detail=True)
    try:
        path = verified_poster_path(row.poster_path, user.org_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "La imagen no está disponible") from None
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "private, no-store",
                                 "X-Content-Type-Options": "nosniff"})


class PublicPreviewInput(BaseModel):
    site_id: str
    requirement_id: str | None = None
    specialty: str = Field(min_length=2, max_length=100)
    public_location: str = Field(min_length=3, max_length=120)
    public_summary: str = Field(default="", max_length=400)
    start: date | None = None


class PublishRequirementInput(BaseModel):
    version: int = Field(ge=1)
    public_location: str = Field(min_length=3, max_length=120)
    public_summary: str = Field(min_length=8, max_length=400)
    poster_data: str = Field(default="", max_length=3_400_000)
    approved_caption: str = Field(min_length=1, max_length=3900)


def validate_public_fields(site, specialty, location, summary, description):
    if len(location.strip()) < 3:
        raise HTTPException(422, "Indica comuna o sector aproximado para Facebook")
    for value in (specialty, location, summary):
        if key(site.name) and key(site.name) in key(value):
            raise HTTPException(422, "Quita el nombre de la obra del aviso")
    if re.search(r"[0-9@\n\r]|(?:https?://|www\.)|\b(?:calle|avenida|pasaje|numero)\b",
                 location + " " + key(location)):
        raise HTTPException(422, "Publica solo la comuna o el sector aproximado")
    if re.search(r"(?:https?://|www\.|@|\d[\d .-]{7,}\d|\b(?:calle|avenida|pasaje|rut|telefono)\b)", key(specialty)):
        raise HTTPException(422, "Quita los datos privados del oficio")
    if summary and not summary_safe(summary, description, site_name=site.name):
        raise HTTPException(422, "Revisa los datos privados o no respaldados del resumen público")


class PublicWorksiteArea(BaseModel):
    public_location: str = Field(max_length=120)
    previous_location: str = Field(max_length=120)


@router.patch("/sites/{site_id}/public-location")
def update_public_worksite_area(
    site_id: str, body: PublicWorksiteArea,
    user: User = Depends(administrator), db: Session = Depends(get_db),
):
    lock_org(db, user)
    site = require_site(db, user, site_id, write=True)
    location = body.public_location.strip()
    if site.public_area == location:
        return {"public_location": location}
    if site.public_area != body.previous_location:
        raise HTTPException(409, "La zona de la obra cambió. Actualiza antes de guardar.")
    if location:
        validate_public_fields(site, "", location, "", "")
    event(db, user, "worksite_public_area", site.id,
          {"public_location": site.public_area}, {"public_location": location})
    site.public_area = location
    db.commit()
    return {"public_location": location}


def check_public_location(body, site):
    if body.publish_to_facebook and body.state == "published":
        validate_public_fields(site, body.specialty, body.public_location,
                               body.public_summary, body.description)


@router.post("/requirements/public-preview")
def preview_requirement(body: PublicPreviewInput, user: User = Depends(authorized_user),
                        db: Session = Depends(get_db)):
    site = require_site(db, user, body.site_id, write=True)
    if body.requirement_id:
        row = requirement_for(db, user, body.requirement_id, detail=True)
        if row.site_id != site.id:
            raise HTTPException(409, "La vista previa debe corresponder a la obra del requerimiento")
        specialty, description = row.specialty, row.description
        start = None if row.start_date_pending else row.start_date
    else:
        specialty, description, start = body.specialty, body.public_summary, body.start
    validate_public_fields(site, specialty, body.public_location, body.public_summary, description)
    return {"caption": public_caption(specialty, body.public_location.strip(), body.public_summary, start)}


@router.get("/requirements/{record_id}")
def requirement(
    record_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)
):
    return requirement_view(
        db, user, requirement_for(db, user, record_id), detailed=True
    )


def save_items(db, user, row, body):
    existing = {
        i.id: i
        for i in db.scalars(
            select(NetworkItem).where(NetworkItem.requirement_id == row.id)
        )
    }
    seen = set()
    for pos, item in enumerate(body.items):
        if item.id:
            if item.id not in existing or item.id in seen:
                raise HTTPException(422, "Partida duplicada o ajena al requerimiento")
            stored = existing[item.id]
            seen.add(item.id)
            if db.scalar(
                select(NetworkAward.id)
                .where(NetworkAward.item_id == stored.id)
                .limit(1)
            ):
                if stored.quantity != item.quantity or stored.unit != item.unit:
                    raise HTTPException(
                        409,
                        "Una partida con historial requiere una ampliación formal; no cambies su unidad",
                    )
        else:
            stored = NetworkItem(org_id=user.org_id, requirement_id=row.id)
            db.add(stored)
        for field, value in item.model_dump(exclude={"id"}).items():
            setattr(stored, field, value)
        stored.position = pos
    for item_id, stored in existing.items():
        if item_id not in seen:
            if db.scalar(
                select(NetworkAward.id).where(NetworkAward.item_id == item_id).limit(1)
            ):
                raise HTTPException(
                    409,
                    "No se puede eliminar una partida con historial de adjudicación",
                )
            db.delete(stored)


@router.post("/requirements", status_code=201)
def create_requirement(
    body: RequirementInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    site = require_site(db, user, body.site_id, write=True)
    if body.publish_to_facebook and user.role != "admin":
        raise HTTPException(403, "La difusión en Facebook requiere autorización administrativa")
    check_public_location(body, site)
    prior = db.scalar(
        select(NetworkRequirement).where(
            NetworkRequirement.org_id == user.org_id,
            NetworkRequirement.client_key == body.client_key,
        )
    )
    if prior:
        if prior.state in {"deleted", "archived"}:
            raise HTTPException(409, "La solicitud fue eliminada; crea una nueva publicación")
        if (
            prior.created_by != user.id
            or prior.title != body.title
            or prior.site_id != body.site_id
        ):
            raise HTTPException(409, "La clave de publicación ya se utilizó")
        return requirement_view(db, user, prior, True)
    require_active_network_site(db, user, site.id)
    row = NetworkRequirement(
        org_id=user.org_id,
        created_by=user.id,
        specialty_key=key(body.specialty),
        **body.model_dump(exclude={"items", "version", "reason", "poster_data"}, exclude_none=True),
    )
    db.add(row)
    db.flush()
    if body.poster_data:
        row.poster_path = store_poster(body.poster_data, user.org_id, row.id)
    if row.publish_to_facebook and row.state == "published" and not row.poster_path:
        raise HTTPException(422, "Genera y aprueba la fotografía antes de publicar en Facebook")
    save_items(db, user, row, body)
    event(db, user, "requirement", row.id, None, body.model_dump(mode="json", exclude={"poster_data"}))
    if row.state == "published":
        management_ids = {manager.id for manager in eligible_management(db, user, row.site_id)}
        # Solicitud para gestión: notificar solo a gestores autorizados de la obra.
        # La difusión colaborativa de solicitudes no sujetas a revisión se conserva.
        if row.review_requested and not row.publish_to_facebook:
            recipients = management_ids
        else:
            recipients = management_ids | set(db.scalars(
                select(User.id).where(User.org_id == user.org_id, User.role == "resident")
            ))
        notify(
            db,
            user,
            recipients,
            "requirement:" + row.id,
            "Nueva necesidad: " + row.title,
            "requirement",
            row.id,
        )
    rebuild_matches(db, user)
    enqueue(db, row)
    db.commit()
    return requirement_view(db, user, row, True)


@router.put("/requirements/{record_id}")
def update_requirement(
    record_id: str,
    body: RequirementInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = requirement_for(db, user, record_id, write=True)
    site = require_site(db, user, body.site_id, write=True)
    if row.site_id != site.id or (row.state == "draft" and body.state == "published"):
        require_active_network_site(db, user, site.id)
    public_fields = ("publish_to_facebook", "public_location", "public_summary",
                     "specialty", "start_date", "start_date_pending", "state")
    changes_public = bool(body.poster_data) or any(
        getattr(row, field) != getattr(body, field) for field in public_fields
    )
    if changes_public and row.search_outcome:
        raise HTTPException(409, "La búsqueda finalizada conserva las condiciones del aviso")
    if user.role != "admin" and (row.publish_to_facebook or body.publish_to_facebook):
        if not row.publish_to_facebook or changes_public:
            raise HTTPException(403, "Solicita a administración los cambios del aviso en Facebook")
    if changes_public and body.publish_to_facebook and db.scalar(requirement_posts(row).where(
        NetworkFacebookPost.state == "registered",
    ).limit(1)):
        raise HTTPException(409, "La solicitud ya tiene un aviso registrado manualmente")
    if row.return_reason and body.state == "published" and len(body.description.strip()) < 8:
        raise HTTPException(422, "Describe las labores antes de reenviar la solicitud")
    if changes_public and has_open_post(db, row):
        raise HTTPException(409, "Resuelve el envío en curso antes de modificar el aviso")
    confirmed_page = confirmed_post_page(db, row) if changes_public else None
    if confirmed_page:
        cfg = settings()
        if not cfg.facebook_autopublish_enabled or confirmed_page != cfg.facebook_page_id:
            raise HTTPException(409, "Conecta la página original en Facebook antes de modificar el aviso")
        if (body.state == "published" and body.publish_to_facebook and
                (body.poster_data or body.specialty != row.specialty or body.public_location != row.public_location)):
            raise HTTPException(409, "El oficio, sector y fotografía del aviso publicado requieren una nueva publicación autorizada")
    if changes_public:
        check_public_location(body, site)
    check_version(row, body.version)
    if row.state != "draft" and not body.reason:
        raise HTTPException(422, "Indica el motivo de la modificación")
    before = requirement_view(db, user, row)
    awards = db.scalars(
        select(NetworkAward)
        .join(NetworkItem, NetworkItem.id == NetworkAward.item_id)
        .where(NetworkItem.requirement_id == row.id)
    ).all()
    if row.site_id != body.site_id:
        raise HTTPException(
            409, "La obra de origen es permanente; crea otro requerimiento para otra obra"
        )
    if body.state != "published" and any(a.state != "revoked" for a in awards):
        raise HTTPException(
            409, "Revoca las adjudicaciones antes de cancelar o convertir en borrador"
        )
    if (not row.publish_to_facebook and not body.publish_to_facebook and not body.poster_data
            and (row.specialty != body.specialty or row.public_location != body.public_location)):
        row.poster_path = ""
    for field, value in body.model_dump(
        exclude={"items", "client_key", "version", "reason", "poster_data"}, exclude_none=True
    ).items():
        setattr(row, field, value)
    if body.poster_data:
        row.poster_path = store_poster(body.poster_data, user.org_id, row.id)
    if row.publish_to_facebook and row.state == "published" and not row.poster_path:
        raise HTTPException(422, "Guarda una imagen de convocatoria antes de difundir en Facebook")
    if row.state == "published":
        row.return_reason = ""
    row.version += 1
    row.specialty_key = key(body.specialty)
    row.updated_at = utcnow()
    save_items(db, user, row, body)
    event(
        db,
        user,
        "requirement",
        row.id,
        before,
        body.model_dump(mode="json", exclude={"poster_data"}),
        body.reason,
    )
    rebuild_matches(db, user)
    notify(
        db,
        user,
        site_users(db, user, row.site_id),
        f"request:{row.id}:{row.version}",
        "Se actualizó la programación: " + row.title,
        "requirement",
        row.id,
    )
    if changes_public and user.role == "admin":
        enqueue(db, row, text_only=bool(confirmed_page))
    db.commit()
    return requirement_view(db, user, row, True)


@router.delete("/requirements/{record_id}")
def delete_requirement(
    record_id: str,
    version: int = Query(..., ge=1),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    """Retire a request without destroying its linked records or audit trail."""
    if user.role not in {"admin", "resident"}:
        raise HTTPException(403, "No tienes permiso para eliminar solicitudes")
    lock_org(db, user)
    row = record_for(db, NetworkRequirement, user, record_id, lock=True)
    if user.role == "resident" and row.site_id not in assigned_sites(db, user):
        raise HTTPException(403, "Solo puedes eliminar solicitudes de tus obras asignadas")
    if row.return_reason and user.role == "resident" and row.created_by != user.id:
        raise HTTPException(404, "Requerimiento no encontrado")
    if row.state in {"deleted", "archived"}:
        return {"id": row.id, "deleted": True, "archived": row.state == "archived"}
    bne_row = ensure_bne_retired(db, row)
    if bne_row and bne_row.state in {"draft","rejected"}:
        bne_row.state="cancelled"
        bne_row.updated_at=utcnow()
    if row.publish_to_facebook:
        if user.role != "admin":
            raise HTTPException(403, "Administración debe retirar la solicitud con aviso en Facebook")
    if has_open_post(db, row):
        raise HTTPException(409, "Resuelve el envío en curso antes de retirar la solicitud")
    confirmed_page = confirmed_post_page(db, row)
    if confirmed_page:
        cfg = settings()
        if user.role != "admin" or not cfg.facebook_autopublish_enabled or confirmed_page != cfg.facebook_page_id:
            raise HTTPException(409, "Administración debe retirar el aviso desde la página original de Facebook")
    check_version(row, version)
    # Withdraw linked publications from discovery without breaking existing workflows.
    award_id = db.scalar(
        select(NetworkAward.id)
        .join(NetworkItem, NetworkItem.id == NetworkAward.item_id)
        .where(NetworkItem.requirement_id == row.id)
        .limit(1)
    )
    coordination_id = db.scalar(
        select(NetworkCoordination.id)
        .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
        .where(NetworkMatch.requirement_id == row.id)
        .limit(1)
    )
    candidate_id = db.scalar(select(NetworkCandidateFollowUp.id).where(
        NetworkCandidateFollowUp.org_id == user.org_id,
        NetworkCandidateFollowUp.requirement_id == row.id,
    ).limit(1))
    before = requirement_view(db, user, row)
    row.state = "archived" if award_id or coordination_id or candidate_id or row.search_outcome else "deleted"
    row.version += 1
    row.updated_at = utcnow()
    event(db, user, "requirement", row.id, before,
          {"state": row.state, "version": row.version}, "Eliminación de solicitud de la red")
    rebuild_matches(db, user)
    enqueue(db, row)
    db.commit()
    return {"id": row.id, "deleted": True, "archived": row.state == "archived"}


@router.post("/requirements/{record_id}/facebook/publish")
def publish_requirement(record_id: str, body: PublishRequirementInput,
                        user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "No tienes permiso de gestión de avisos")
    row = requirement_for(db, user, record_id, detail=True)
    if row.state != "published" or row.publish_to_facebook or row.search_outcome:
        raise HTTPException(409, "El aviso ya se gestionó o la solicitud no está activa")
    if db.scalar(requirement_posts(row).limit(1)):
        raise HTTPException(409, "El aviso tiene historial en Facebook. Revisa su estado antes de volver a difundir")
    check_version(row, body.version)
    site = require_site(db, user, row.site_id, write=True)
    location, summary = body.public_location.strip(), body.public_summary.strip()
    validate_public_fields(site, row.specialty, location, summary, row.description)
    start = None if row.start_date_pending else row.start_date
    if body.approved_caption != public_caption(row.specialty, location, summary, start):
        raise HTTPException(409, "Genera y revisa de nuevo la vista previa")
    if not body.poster_data and location != row.public_location.strip():
        raise HTTPException(422, "Genera una imagen nueva para la ubicación del aviso")
    before = requirement_view(db, user, row)
    if body.poster_data:
        row.poster_path = store_poster(body.poster_data, user.org_id, row.id)
    try:
        verified_poster_path(row.poster_path, user.org_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(422, "Selecciona una imagen válida para el aviso") from None
    row.public_location = location
    row.public_summary = summary
    row.publish_to_facebook = True
    row.review_requested = False
    row.version += 1
    row.updated_at = utcnow()
    if enqueue(db, row) is None:
        raise HTTPException(409, "La difusión en Facebook está desactivada")
    event(db, user, "requirement", row.id, before,
          {"version": row.version, "publish_to_facebook": True}, "Aviso aprobado para Facebook")
    db.commit()
    return requirement_view(db, user, row, True)


class ReturnRequirementInput(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=2000)


@router.post("/requirements/{record_id}/return")
def return_requirement(record_id: str, body: ReturnRequirementInput,
                       user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "No tienes permiso de gestión de avisos")
    row = requirement_for(db, user, record_id, detail=True)
    check_version(row, body.version)
    ensure_bne_retired(db, row)
    reason = body.reason.strip()
    if len(reason) < 3:
        raise HTTPException(422, "Indica el motivo de la devolución")
    if row.state != "published" or row.publish_to_facebook or row.search_outcome or db.scalar(requirement_posts(row).limit(1)):
        raise HTTPException(409, "Solo se devuelven solicitudes activas sin historial de difusión")
    award = db.scalar(select(NetworkAward.id).join(NetworkItem, NetworkAward.item_id == NetworkItem.id)
                      .where(NetworkItem.requirement_id == row.id, NetworkAward.state != "revoked").limit(1))
    if award:
        raise HTTPException(409, "La solicitud tiene una adjudicación activa")
    before = requirement_view(db, user, row)
    row.state = "draft"
    row.return_reason = reason
    row.review_requested = True
    row.version += 1
    row.updated_at = utcnow()
    rebuild_matches(db, user)
    event(db, user, "requirement_returned", row.id, before,
          {"state": row.state, "version": row.version}, reason)
    notify(db, user, [row.created_by], f"requirement-return:{row.id}:{row.version}",
           "Solicitud devuelta: " + row.title, "requirement", row.id)
    db.commit()
    return requirement_view(db, user, row, detailed=True)


class RegisterFacebookInput(BaseModel):
    version: int = Field(ge=1)
    url: str = Field(min_length=5, max_length=1000)


@router.post("/requirements/{record_id}/facebook/register")
def register_facebook_post(record_id: str, body: RegisterFacebookInput,
                           user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "No tienes permiso de gestión de avisos")
    row = requirement_for(db, user, record_id, detail=True)
    check_version(row, body.version)
    cfg = settings()
    jobs = list(db.scalars(requirement_posts(row).with_for_update()))
    job = jobs[0] if len(jobs) == 1 else None
    if row.search_outcome or len(jobs) > 1 or not registration_eligible(row, job, cfg):
        raise HTTPException(409, "Resuelve el estado del aviso antes de registrarlo manualmente")
    post_id = registration_post_id(body.url, cfg.facebook_page_id)
    if not post_id:
        raise HTTPException(422, "Ingresa el enlace directo a un aviso de la página configurada en Facebook")
    if db.scalar(select(NetworkFacebookPost.id).where(
        NetworkFacebookPost.org_id == user.org_id, NetworkFacebookPost.post_id == post_id,
    ).limit(1)):
        raise HTTPException(409, "El aviso ya está asociado a una solicitud")
    before = requirement_view(db, user, row)
    if job is None:
        job = NetworkFacebookPost(org_id=user.org_id, requirement_id=row.id, page_id=cfg.facebook_page_id)
        db.add(job)
    row.publish_to_facebook = False
    row.review_requested = False
    row.version += 1
    row.updated_at = utcnow()
    job.action, job.state, job.post_id = "manual", "registered", post_id
    job.target_version, job.updated_at, job.last_error = row.version, row.updated_at, None
    event(db, user, "requirement", row.id, before,
          {"post_id": post_id, "version": row.version}, "Aviso de Facebook registrado manualmente")
    db.commit()
    return requirement_view(db, user, row, detailed=True)


@router.post("/requirements/{record_id}/facebook/sync")
def sync_facebook_requirement(
    record_id: str,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    """Un gestor autorizado puede publicar uno existente o reintentar errores confirmados.

    En resultados de red inciertos NO se repite para evitar duplicaciones.
    """
    lock_org(db, user)
    if not can_review_network(db, user):
        raise HTTPException(403, "No tienes permiso de gestión de avisos")
    row = requirement_for(db, user, record_id, detail=True)
    if row.state != "published" or row.search_outcome:
        raise HTTPException(409, "Solo se difunden requerimientos activos")
    if not row.publish_to_facebook:
        raise HTTPException(409, "Activa la difusión en Facebook antes de sincronizar")
    task = enqueue(db, row, force=True)
    if task is None:
        raise HTTPException(409, "Revisa la configuración y la página original antes de sincronizar")
    if task.state == "uncertain":
        raise HTTPException(409, "Meta pudo haber publicado el aviso. Verifícalo manualmente antes de reintentar")
    db.commit()
    return status_view(db, row)


@router.get("/capacities")
def capacities(
    site_id: str | None = None,
    specialty: str = "",
    q: str = "",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
    contractor_id: str | None = None,
    active_only: bool = False,
    mine: bool = False,
):
    query = select(NetworkCapacity).where(
        NetworkCapacity.org_id == user.org_id,
        NetworkCapacity.state.notin_(["deleted", "archived"]),
    )
    if active_only:
        query = query.where(
            NetworkCapacity.state == "published",
            NetworkCapacity.expires_on >= today(),
            NetworkCapacity.availability.notin_(["discarded", "committed"]),
        )
    if mine and user.role == "resident":
        query = query.where(NetworkCapacity.site_id.in_(assigned_sites(db, user)))
    if user.role == "resident":
        query = query.where(
            (NetworkCapacity.state != "draft")
            | NetworkCapacity.site_id.in_(assigned_sites(db, user))
        )
    elif user.role not in {"admin", "supervisor", "analyst"}:
        query = query.where(NetworkCapacity.state != "draft")
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkCapacity.site_id == site_id)
    if specialty:
        query = query.where(NetworkCapacity.specialty_key == key(specialty))
    if q:
        query = query.join(
            Contractor, Contractor.id == NetworkCapacity.contractor_id
        ).where(Contractor.name.ilike("%" + q[:180] + "%"))
    if contractor_id:
        record_for(db, Contractor, user, contractor_id)
        query = query.where(NetworkCapacity.contractor_id == contractor_id)
    rows, total = pagination(
        query.order_by(NetworkCapacity.updated_at.desc(), NetworkCapacity.id),
        db,
        limit,
        offset,
    )
    return {"rows": [capacity_view(db, user, r) for r in rows], "total": total}


@router.get("/capacities/{record_id}")
def capacity(
    record_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)
):
    return capacity_view(db, user, capacity_for(db, user, record_id))


def capacity_fields(db, user, row, body):
    require_site(db, user, body.site_id, write=True)
    company = record_for(db, Contractor, user, body.contractor_id)
    link = db.scalar(
        select(ContractorWorksite.id).where(
            ContractorWorksite.org_id == user.org_id,
            ContractorWorksite.contractor_id == company.id,
            ContractorWorksite.worksite_id == body.site_id,
            ContractorWorksite.contract_status == "active",
        )
    )
    if not link:
        raise HTTPException(
            422, "El contratista debe estar registrado y activo en la obra de origen"
        )
    for field, value in body.model_dump(
        exclude={"pending_items", "client_key", "version", "validity_days"}
    ).items():
        setattr(row, field, value)
    row.expires_on = today() + timedelta(days=body.validity_days)
    row.updated_at = utcnow()
    row.specialty_key = key(body.specialty)
    row.confirmed_at = utcnow() if body.availability == "confirmed" else None
    db.flush()
    db.execute(
        delete(NetworkPendingItem).where(NetworkPendingItem.capacity_id == row.id)
    )
    for item in body.pending_items:
        db.add(
            NetworkPendingItem(
                org_id=user.org_id, capacity_id=row.id, **item.model_dump()
            )
        )


@router.post("/capacities", status_code=201)
def create_capacity(
    body: CapacityInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    require_site(db, user, body.site_id, write=True)
    prior = db.scalar(
        select(NetworkCapacity).where(
            NetworkCapacity.org_id == user.org_id,
            NetworkCapacity.client_key == body.client_key,
        )
    )
    if prior:
        if prior.state in {"deleted", "archived"}:
            raise HTTPException(409, "La disponibilidad fue eliminada; crea una nueva publicación")
        if prior.created_by != user.id or prior.contractor_id != body.contractor_id:
            raise HTTPException(409, "La clave de publicación ya se utilizó")
        return capacity_view(db, user, prior)
    require_active_network_site(db, user, body.site_id)
    # Fill required values before the first flush.
    row = NetworkCapacity(
        org_id=user.org_id,
        created_by=user.id,
        client_key=body.client_key,
        specialty_key=key(body.specialty),
        expires_on=today() + timedelta(days=body.validity_days),
        **body.model_dump(
            exclude={"pending_items", "client_key", "version", "validity_days"}
        ),
    )
    db.add(row)
    capacity_fields(db, user, row, body)
    event(db, user, "capacity", row.id, None, body.model_dump(mode="json"))
    rebuild_matches(db, user)
    db.commit()
    return capacity_view(db, user, row)


@router.put("/capacities/{record_id}")
def update_capacity(
    record_id: str,
    body: CapacityInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = capacity_for(db, user, record_id, write=True)
    check_version(row, body.version)
    if row.site_id != body.site_id or row.contractor_id != body.contractor_id:
        raise HTTPException(
            409, "Conserva la obra y contratista originales; crea una publicación nueva"
        )
    before = capacity_view(db, user, row)
    capacity_fields(db, user, row, body)
    row.version += 1
    event(db, user, "capacity", row.id, before, body.model_dump(mode="json"))
    rebuild_matches(db, user)
    db.commit()
    return capacity_view(db, user, row)


@router.delete("/capacities/{record_id}")
def delete_capacity(
    record_id: str,
    version: int = Query(..., ge=1),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    if user.role not in {"admin", "resident"}:
        raise HTTPException(403, "No tienes permiso para eliminar disponibilidades")
    lock_org(db, user)
    row = record_for(db, NetworkCapacity, user, record_id, lock=True)
    if user.role == "resident" and row.site_id not in assigned_sites(db, user):
        raise HTTPException(403, "Solo puedes eliminar disponibilidades de tus obras asignadas")
    if row.state in {"deleted", "archived"}:
        return {"id": row.id, "deleted": True, "archived": row.state == "archived"}
    check_version(row, version)
    award_id = db.scalar(select(NetworkAward.id).where(
        NetworkAward.capacity_id == row.id).limit(1))
    coordination_id = db.scalar(
        select(NetworkCoordination.id)
        .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
        .where(NetworkMatch.capacity_id == row.id).limit(1)
    )
    before = capacity_view(db, user, row)
    row.state = "archived" if award_id or coordination_id else "deleted"
    row.version += 1
    row.updated_at = utcnow()
    event(db, user, "capacity", row.id, before,
          {"state": row.state, "version": row.version}, "Eliminación de disponibilidad de la red")
    rebuild_matches(db, user)
    db.commit()
    return {"id": row.id, "deleted": True, "archived": row.state == "archived"}


@router.post("/capacities/{record_id}/renew")
def renew_capacity(
    record_id: str,
    body: Renewal,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = capacity_for(db, user, record_id, write=True)
    check_version(row, body.version)
    before = {"expires_on": str(row.expires_on)}
    row.expires_on = today() + timedelta(days=body.validity_days)
    row.updated_at = utcnow()
    row.version += 1
    event(
        db,
        user,
        "capacity_renewal",
        row.id,
        before,
        {"expires_on": str(row.expires_on)},
    )
    rebuild_matches(db, user)
    db.commit()
    return capacity_view(db, user, row)


@router.get("/matches")
def matches(
    site_id: str | None = None,
    specialty: str = "",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
    capacity_id: str | None = None,
):
    query = (
        select(NetworkMatch)
        .join(NetworkRequirement, NetworkRequirement.id == NetworkMatch.requirement_id)
        .join(NetworkCapacity, NetworkCapacity.id == NetworkMatch.capacity_id)
        .where(
            NetworkMatch.org_id == user.org_id,
            NetworkMatch.active.is_(True),
            NetworkCapacity.expires_on >= today(),
        )
    )
    if site_id:
        require_site(db, user, site_id)
        query = query.where(
            (NetworkRequirement.site_id == site_id)
            | (NetworkCapacity.site_id == site_id)
        )
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    if capacity_id:
        capacity_for(db, user, capacity_id)
        query = query.where(NetworkMatch.capacity_id == capacity_id)
    rows, total = pagination(
        query.order_by(NetworkMatch.score.desc(), NetworkMatch.id), db, limit, offset
    )
    return {
        "rows": [
            {
                "id": m.id,
                "score": m.score,
                "reasons": m.reasons,
                "requirement": requirement_view(
                    db, user, db.get(NetworkRequirement, m.requirement_id)
                ),
                "capacity": capacity_view(
                    db, user, db.get(NetworkCapacity, m.capacity_id)
                ),
            }
            for m in rows
        ],
        "total": total,
    }


@router.post("/coordinations", status_code=201)
def interest(
    body: InterestInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    match = record_for(db, NetworkMatch, user, body.match_id)
    req = requirement_for(db, user, match.requirement_id)
    cap = capacity_for(db, user, match.capacity_id)
    if not (manages(db, user, req.site_id) or manages(db, user, cap.site_id)):
        raise HTTPException(
            403, "Solo las obras involucradas pueden iniciar la coordinación"
        )
    coord = db.scalar(
        select(NetworkCoordination).where(NetworkCoordination.match_id == match.id)
    )
    if coord is None:
        if not match.active or match_score(db, req, cap) is None:
            raise HTTPException(
                409, "La oportunidad ya no está vigente; actualiza los datos"
            )
        coord = NetworkCoordination(
            org_id=user.org_id, match_id=match.id, created_by=user.id
        )
        db.add(coord)
        db.flush()
        conversation = NetworkConversation(org_id=user.org_id, coordination_id=coord.id)
        db.add(conversation)
        db.flush()
        for participant_id in {user.id, req.created_by, cap.created_by}:
            db.add(
                NetworkParticipant(
                    conversation_id=conversation.id, user_id=participant_id
                )
            )
        event(
            db,
            user,
            "coordination",
            coord.id,
            None,
            {"state": "interested", "match_id": match.id},
        )
        notify(
            db,
            user,
            site_users(db, user, req.site_id) + site_users(db, user, cap.site_id),
            "interest:" + coord.id,
            "Interés registrado: " + req.title,
            "coordination",
            coord.id,
        )
    else:
        conversation = db.scalar(
            select(NetworkConversation).where(
                NetworkConversation.coordination_id == coord.id
            )
        )
        if not db.get(NetworkParticipant, (conversation.id, user.id)):
            db.add(NetworkParticipant(conversation_id=conversation.id, user_id=user.id))
            event(db, user, "participant", conversation.id, None, {"joined": user.id})
    db.commit()
    return coordination_view(db, user, coord)


@router.get("/coordinations")
def coordinations(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
    requirement_id: str | None = None,
):
    query = (
        select(NetworkCoordination)
        .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
        .join(NetworkRequirement, NetworkRequirement.id == NetworkMatch.requirement_id)
        .join(NetworkCapacity, NetworkCapacity.id == NetworkMatch.capacity_id)
        .where(NetworkCoordination.org_id == user.org_id)
    )
    if requirement_id:
        requirement_for(db, user, requirement_id)
        query = query.where(NetworkRequirement.id == requirement_id)
    if user.role == "resident":
        ids = assigned_sites(db, user)
        query = query.where(
            NetworkRequirement.site_id.in_(ids) | NetworkCapacity.site_id.in_(ids)
        )
    elif user.role not in {"admin", "supervisor", "analyst"}:
        return {"rows": [], "total": 0}
    rows, total = pagination(
        query.order_by(NetworkCoordination.updated_at.desc(), NetworkCoordination.id),
        db,
        limit,
        offset,
    )
    return {"rows": [coordination_view(db, user, c) for c in rows], "total": total}


STEPS = [
    "interested",
    "contacted",
    "evaluating",
    "confirmed",
    "proposed",
    "approved",
    "documents_pending",
    "documents_complete",
    "finished",
]


@router.patch("/coordinations/{record_id}")
def edit_coordination(
    record_id: str,
    body: CoordinationEdit,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    coord = record_for(db, NetworkCoordination, user, record_id, lock=True)
    _, req, cap = coordination_records(db, user, coord)
    check_version(coord, body.version)
    if coord.state in {"cancelled", "rejected", "finished"}:
        raise HTTPException(409, "La coordinación ya está cerrada")
    terminal = body.state in {"cancelled", "rejected"}
    if terminal:
        if not body.reason:
            raise HTTPException(422, "Indica el motivo de rechazo o cancelación")
    elif body.state != STEPS[STEPS.index(coord.state) + 1]:
        raise HTTPException(409, "Transición de coordinación inválida")
    if body.state == "confirmed":
        require_site(db, user, cap.site_id, write=True)
        if cap.expires_on < today() or cap.availability != "confirmed":
            raise HTTPException(
                409,
                "El residente de origen debe confirmar y mantener vigente la capacidad",
            )
    if body.state in {"approved", "documents_complete", "finished"}:
        require_awarder(db, user, req.site_id)
    if body.state == "proposed":
        require_site(db, user, req.site_id, write=True)
    if (
        body.state == "documents_complete"
        and clearance(
            db, user, cap.contractor_id, req.site_id, req.start_date.strftime("%Y-%m")
        )["state"]
        != "enabled"
    ):
        raise HTTPException(
            409, "La habilitación documental de destino aún está pendiente"
        )
    if body.state == "finished" and not db.scalar(
        select(NetworkAward.id)
        .where(
            NetworkAward.coordination_id == coord.id, NetworkAward.state != "revoked"
        )
        .limit(1)
    ):
        raise HTTPException(
            409,
            "Registra una adjudicación vinculada antes de finalizar la coordinación",
        )
    previous = coord.state
    coord.state, coord.reason = body.state, body.reason
    coord.version += 1
    coord.updated_at = utcnow()
    event(
        db,
        user,
        "coordination",
        coord.id,
        {"state": previous},
        body.model_dump(),
        body.reason,
    )
    notify(
        db,
        user,
        site_users(db, user, req.site_id) + site_users(db, user, cap.site_id),
        f"coordination:{coord.id}:{coord.version}",
        "Coordinación actualizada: " + req.title,
        "coordination",
        coord.id,
    )
    db.commit()
    return coordination_view(db, user, coord)


@router.get("/conversations")
def conversations(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    query = (
        select(NetworkConversation)
        .join(
            NetworkParticipant,
            NetworkParticipant.conversation_id == NetworkConversation.id,
        )
        .where(
            NetworkConversation.org_id == user.org_id,
            NetworkParticipant.user_id == user.id,
        )
    )
    if user.role == "resident":
        ids = assigned_sites(db, user)
        query = (
            query.join(
                NetworkCoordination,
                NetworkCoordination.id == NetworkConversation.coordination_id,
            )
            .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
            .join(
                NetworkRequirement, NetworkRequirement.id == NetworkMatch.requirement_id
            )
            .join(NetworkCapacity, NetworkCapacity.id == NetworkMatch.capacity_id)
            .where(
                NetworkRequirement.site_id.in_(ids) | NetworkCapacity.site_id.in_(ids)
            )
        )
    rows, total = pagination(
        query.order_by(NetworkConversation.created_at.desc(), NetworkConversation.id),
        db,
        limit,
        offset,
    )
    result = []
    for row in rows:
        coord = db.get(NetworkCoordination, row.coordination_id)
        match = db.get(NetworkMatch, coord.match_id)
        req = db.get(NetworkRequirement, match.requirement_id)
        part = db.get(NetworkParticipant, (row.id, user.id))
        unread = select(func.count(NetworkMessage.id)).where(
            NetworkMessage.conversation_id == row.id,
            NetworkMessage.sender_id != user.id,
        )
        if part.read_at:
            unread = unread.where(NetworkMessage.created_at > part.read_at)
        result.append(
            {
                "id": row.id,
                "coordination_id": coord.id,
                "title": req.title,
                "site": db.get(Worksite, req.site_id).name,
                "unread": db.scalar(unread),
            }
        )
    return {"rows": result, "total": total}


@router.get("/conversations/{record_id}/messages")
def messages(
    record_id: str,
    before: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    participant_for(db, user, record_id)
    query = select(NetworkMessage).where(NetworkMessage.conversation_id == record_id)
    if before:
        cursor = record_for(db, NetworkMessage, user, before)
        if cursor.conversation_id != record_id:
            raise HTTPException(422, "Cursor de otra conversación")
        query = query.where(
            (NetworkMessage.created_at < cursor.created_at)
            | (
                (NetworkMessage.created_at == cursor.created_at)
                & (NetworkMessage.id < cursor.id)
            )
        )
    rows = list(
        db.scalars(
            query.order_by(
                NetworkMessage.created_at.desc(), NetworkMessage.id.desc()
            ).limit(limit + 1)
        )
    )
    more = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    participants = []
    for person in db.scalars(
        select(NetworkParticipant).where(
            NetworkParticipant.conversation_id == record_id
        )
    ):
        participants.append(
            {
                "id": person.user_id,
                "name": actor_name(db, person.user_id),
                "sites": list(
                    db.scalars(
                        select(Worksite.name)
                        .join(
                            NetworkMembership, NetworkMembership.site_id == Worksite.id
                        )
                        .where(NetworkMembership.user_id == person.user_id)
                    )
                ),
                "read_at": person.read_at,
            }
        )
    return {
        "rows": [
            {
                "id": r.id,
                "body": r.body,
                "sender_id": r.sender_id,
                "sender": actor_name(db, r.sender_id),
                "created_at": r.created_at,
            }
            for r in rows
        ],
        "next_before": rows[0].id if more else None,
        "participants": participants,
    }


@router.post("/conversations/{record_id}/messages", status_code=201)
def send_message(
    record_id: str,
    body: MessageInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    participant_for(db, user, record_id)
    old = db.scalar(
        select(NetworkMessage).where(
            NetworkMessage.conversation_id == record_id,
            NetworkMessage.sender_id == user.id,
            NetworkMessage.client_key == body.client_key,
        )
    )
    if old:
        if old.body != body.body:
            raise HTTPException(409, "La clave del mensaje ya se utilizó")
        return {"id": old.id}
    row = NetworkMessage(
        org_id=user.org_id,
        conversation_id=record_id,
        sender_id=user.id,
        **body.model_dump(),
    )
    db.add(row)
    db.flush()
    recipients = db.scalars(
        select(NetworkParticipant.user_id).where(
            NetworkParticipant.conversation_id == record_id
        )
    )
    notify(
        db,
        user,
        recipients,
        "message:" + row.id,
        "Nuevo mensaje de " + actor_name(db, user.id),
        "conversation",
        record_id,
    )
    db.commit()
    return {"id": row.id}


@router.post("/conversations/{record_id}/read")
def read_messages(
    record_id: str,
    last_message_id: str | None = None,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    part = participant_for(db, user, record_id)
    if last_message_id:
        message = record_for(db, NetworkMessage, user, last_message_id)
        if message.conversation_id != record_id:
            raise HTTPException(422, "Mensaje de otra conversación")
        if part.read_at is None or part.read_at.replace(
            tzinfo=None
        ) < message.created_at.replace(tzinfo=None):
            part.read_at = message.created_at
    else:
        # Mark only messages already delivered; do not consume concurrent future messages.
        raise HTTPException(422, "Indica el último mensaje visualizado")
    db.commit()
    return {"ok": True}


@router.post("/conversations/{record_id}/participants")
def add_coordinator(
    record_id: str,
    body: ParticipantInput,
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    record_for(db, NetworkConversation, user, record_id)
    target = db.scalar(
        select(User).where(
            User.id == body.user_id, User.org_id == user.org_id, User.enabled.is_(True)
        )
    )
    if target is None or target.role != "admin":
        raise HTTPException(
            422, "El coordinador debe ser un administrador activo de esta organización"
        )
    if not db.get(NetworkParticipant, (record_id, target.id)):
        db.add(NetworkParticipant(conversation_id=record_id, user_id=target.id))
        event(
            db, user, "participant", record_id, None, {"added_coordinator": target.id}
        )
    db.commit()
    return {"ok": True}


@router.post("/awards", status_code=201)
def create_award(
    body: AwardInput,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    item = record_for(db, NetworkItem, user, body.item_id, lock=True)
    req = requirement_for(db, user, item.requirement_id)
    require_awarder(db, user, req.site_id)
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    prior = db.scalar(
        select(NetworkAward).where(
            NetworkAward.org_id == user.org_id,
            NetworkAward.client_key == body.client_key,
        )
    )
    if prior:
        if prior.payload_hash != digest:
            raise HTTPException(
                409, "La clave de adjudicación ya se utilizó con otros datos"
            )
        return award_view(db, user, prior)
    if req.state != "published":
        raise HTTPException(409, "Solo se puede adjudicar un requerimiento publicado")
    if item.notes.startswith("Partida global preliminar;"):
        raise HTTPException(
            409,
            "Esta partida es preliminar: completa fechas, unidad y cantidad reales antes de adjudicar",
        )
    record_for(db, Contractor, user, body.contractor_id)
    _, awarded, _, _, _ = allocation(db, item)
    if body.quantity > item.quantity - awarded:
        raise HTTPException(409, "La cantidad supera el saldo pendiente de la partida")
    if body.start_date < item.start_date or body.end_date > item.end_date:
        raise HTTPException(
            422, "Las fechas de ejecución deben estar dentro de la partida"
        )
    if body.coordination_id:
        coord = record_for(db, NetworkCoordination, user, body.coordination_id)
        match, target, cap = coordination_records(db, user, coord)
        if (
            target.id != req.id
            or cap.contractor_id != body.contractor_id
            or cap.id != body.capacity_id
        ):
            raise HTTPException(
                422,
                "La coordinación no corresponde a esta partida, contratista y capacidad",
            )
        if coord.state not in {
            "approved",
            "documents_pending",
            "documents_complete",
            "finished",
        }:
            raise HTTPException(409, "La propuesta de coordinación debe estar aprobada")
    if body.capacity_id:
        cap = capacity_for(db, user, body.capacity_id)
        if (
            cap.contractor_id != body.contractor_id
            or cap.state != "published"
            or cap.availability != "confirmed"
            or cap.expires_on < today()
        ):
            raise HTTPException(
                409,
                "Confirma la capacidad vigente del contratista antes de comprometerla",
            )
        if body.workers < 1:
            raise HTTPException(422, "Indica los trabajadores comprometidos")
        conflict = (
            committed_workers(db, cap, body.start_date, body.end_date) + body.workers
            > cap.workers
            or body.start_date < cap.available_date
        )
        if conflict and not (
            body.acknowledge_conflict and body.conflict_reason.strip()
        ):
            raise HTTPException(
                409,
                "Existe un conflicto de fecha o capacidad. Revisa las cuadrillas y confirma con motivo",
            )
    row = NetworkAward(
        org_id=user.org_id,
        awarded_by=user.id,
        payload_hash=digest,
        **body.model_dump(exclude={"acknowledge_conflict", "conflict_reason"}),
    )
    db.add(row)
    db.flush()
    event(
        db,
        user,
        "award",
        row.id,
        None,
        body.model_dump(mode="json"),
        body.conflict_reason,
    )
    notify(
        db,
        user,
        site_users(db, user, req.site_id),
        "award:" + row.id,
        "Partida adjudicada: " + item.name,
        "requirement",
        req.id,
    )
    if allocation(db, item)[1] == item.quantity:
        notify(
            db,
            user,
            site_users(db, user, req.site_id),
            "covered:" + row.id,
            "Partida completamente cubierta: " + item.name,
            "requirement",
            req.id,
        )
    if (
        clearance(
            db, user, row.contractor_id, req.site_id, row.start_date.strftime("%Y-%m")
        )["state"]
        != "enabled"
    ):
        notify(
            db,
            user,
            site_users(db, user, req.site_id),
            "clearance:" + row.id,
            "Adjudicación pendiente de habilitación documental: " + item.name,
            "requirement",
            req.id,
        )
    rebuild_matches(db, user)
    db.commit()
    return award_view(db, user, row)


@router.get("/awards")
def awards(
    site_id: str | None = None,
    specialty: str = "",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    query = (
        select(NetworkAward)
        .join(NetworkItem, NetworkItem.id == NetworkAward.item_id)
        .join(NetworkRequirement, NetworkRequirement.id == NetworkItem.requirement_id)
        .where(NetworkAward.org_id == user.org_id)
    )
    if user.role == "resident":
        query = query.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    rows, total = pagination(
        query.order_by(NetworkAward.created_at.desc(), NetworkAward.id),
        db,
        limit,
        offset,
    )
    return {"rows": [award_view(db, user, r) for r in rows], "total": total}


@router.patch("/awards/{record_id}")
def edit_award(
    record_id: str,
    body: AwardEdit,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = record_for(db, NetworkAward, user, record_id, lock=True)
    item = db.get(NetworkItem, row.item_id)
    req = requirement_for(db, user, item.requirement_id)
    require_awarder(db, user, req.site_id)
    check_version(row, body.version)
    allowed = {
        "assigned": {"ready", "revoked"},
        "ready": {"assigned", "in_progress", "revoked"},
        "in_progress": {"in_progress", "completed"},
        "completed": set(),
        "revoked": set(),
    }
    if body.state not in allowed[row.state]:
        raise HTTPException(
            409,
            "Transición de adjudicación inválida; conserva el historial de trabajos ejecutados",
        )
    if body.executed > row.quantity or body.executed < row.executed:
        raise HTTPException(
            422, "La cantidad ejecutada debe ser acumulativa y no superar la adjudicada"
        )
    if body.state in {"assigned", "ready", "revoked"} and body.executed:
        raise HTTPException(
            422, "La ejecución solo puede registrarse después del inicio"
        )
    if body.state == "completed" and body.executed != row.quantity:
        raise HTTPException(422, "Para finalizar, registra la totalidad ejecutada")
    if body.state in {"ready", "in_progress", "completed"}:
        if (
            clearance(
                db,
                user,
                row.contractor_id,
                req.site_id,
                row.start_date.strftime("%Y-%m"),
            )["state"]
            != "enabled"
        ):
            raise HTTPException(
                409,
                "No se puede autorizar la ejecución sin habilitación documental en destino",
            )
    before = award_view(db, user, row, False)
    row.state, row.executed = body.state, body.executed
    row.version += 1
    event(db, user, "award", row.id, before, body.model_dump(mode="json"), body.reason)
    notify(
        db,
        user,
        site_users(db, user, req.site_id),
        f"award:{row.id}:{row.version}",
        "Se actualizó la adjudicación: " + item.name,
        "requirement",
        req.id,
    )
    rebuild_matches(db, user)
    db.commit()
    return award_view(db, user, row)


@router.post("/items/{record_id}/amend")
def amend_item(
    record_id: str,
    body: AmendmentInput,
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = record_for(db, NetworkItem, user, record_id, lock=True)
    if body.quantity <= row.quantity:
        raise HTTPException(422, "La ampliación debe aumentar la cantidad original")
    previous = str(row.quantity)
    row.quantity = body.quantity
    req = db.get(NetworkRequirement, row.requirement_id)
    if req.state in {"deleted", "archived"}:
        raise HTTPException(409, "La publicación fue retirada de la red")
    req.version += 1
    event(
        db,
        user,
        "item_amendment",
        req.id,
        {"item_id": row.id, "quantity": previous},
        {"item_id": row.id, "quantity": str(body.quantity)},
        body.reason,
    )
    rebuild_matches(db, user)
    db.commit()
    return requirement_view(db, user, req, True)


@router.post("/awards/{record_id}/revise")
def revise_award(
    record_id: str,
    body: AwardRevision,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    row = record_for(db, NetworkAward, user, record_id, lock=True)
    item = db.get(NetworkItem, row.item_id)
    req = requirement_for(db, user, item.requirement_id)
    require_awarder(db, user, req.site_id)
    check_version(row, body.version)
    if row.state in {"revoked", "completed"}:
        raise HTTPException(409, "No se puede modificar una adjudicación cerrada")
    if (
        body.quantity < row.executed
        or body.quantity > item.quantity - allocation(db, item)[1] + row.quantity
    ):
        raise HTTPException(
            409,
            "La cantidad debe conservar lo ejecutado y respetar el saldo de la partida",
        )
    if body.start_date < item.start_date or body.end_date > item.end_date:
        raise HTTPException(
            422, "La programación debe estar dentro de las fechas de la partida"
        )
    if row.capacity_id:
        cap = capacity_for(db, user, row.capacity_id)
        reservations = db.scalar(
            select(func.coalesce(func.sum(NetworkAward.workers), 0)).where(
                NetworkAward.capacity_id == cap.id,
                NetworkAward.id != row.id,
                NetworkAward.state.notin_(["revoked", "completed"]),
                NetworkAward.start_date <= body.end_date,
                NetworkAward.end_date >= body.start_date,
            )
        )
        if (
            reservations + row.workers > cap.workers
            or body.start_date < cap.available_date
        ) and not (body.acknowledge_conflict and body.conflict_reason.strip()):
            raise HTTPException(
                409,
                "La reprogramación tiene conflictos de capacidad; confirma la excepción con motivo",
            )
    before = award_view(db, user, row, False)
    row.quantity, row.start_date, row.end_date = (
        body.quantity,
        body.start_date,
        body.end_date,
    )
    row.version += 1
    if row.executed == row.quantity:
        row.state = "completed"
    elif row.state == "ready":
        row.state = (
            "assigned"  # Recheck documentary clearance after changing the schedule.
        )
    event(
        db,
        user,
        "award_revision",
        row.id,
        before,
        body.model_dump(mode="json"),
        body.reason,
    )
    notify(
        db,
        user,
        site_users(db, user, req.site_id),
        f"award:{row.id}:{row.version}",
        "Se modificó una cantidad o programación: " + item.name,
        "requirement",
        req.id,
    )
    rebuild_matches(db, user)
    db.commit()
    return award_view(db, user, row)


@router.get("/history/{requirement_id}")
def history(
    requirement_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    req = requirement_for(db, user, requirement_id, detail=True)
    item_ids = select(NetworkItem.id).where(NetworkItem.requirement_id == req.id)
    award_ids = select(NetworkAward.id).where(NetworkAward.item_id.in_(item_ids))
    coord_ids = (
        select(NetworkCoordination.id)
        .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
        .where(NetworkMatch.requirement_id == req.id)
    )
    query = select(OpsChange).where(
        OpsChange.org_id == user.org_id,
        OpsChange.entity_type.like("network_%"),
        (OpsChange.entity_id == req.id)
        | OpsChange.entity_id.in_(item_ids)
        | OpsChange.entity_id.in_(award_ids)
        | OpsChange.entity_id.in_(coord_ids),
    )
    if user.role == "resident" and not can_review_network(db, user):
        query = query.where(OpsChange.entity_type.notin_([
            "network_candidate_decision", "network_candidate_follow_up", "network_candidate_profile_corrected",
            "network_candidate_interest", "network_candidate_chat_control",
        ]))
        if user.id != req.created_by:
            query = query.where(OpsChange.entity_type != "network_requirement_returned")
    rows, total = pagination(
        query.order_by(OpsChange.created_at.desc(), OpsChange.id), db, limit, offset
    )
    rendered = []
    for r in rows:
        entry = history_view(db, user, r)
        entry["actor"] = actor_name(db, r.user_id)
        rendered.append(entry)
    return {"rows": rendered, "total": total}


@router.get("/notifications")
def notifications(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    query = select(NetworkNotification).where(
        NetworkNotification.user_id == user.id,
        NetworkNotification.org_id == user.org_id,
    )
    unread = db.scalar(
        select(func.count()).select_from(
            query.where(NetworkNotification.read_at.is_(None)).subquery()
        )
    )
    rows, total = pagination(
        query.order_by(NetworkNotification.created_at.desc(), NetworkNotification.id),
        db,
        limit,
        offset,
    )
    return {
        "rows": [
            {
                "id": r.id,
                "title": r.title,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "created_at": r.created_at,
                "read": r.read_at is not None,
            }
            for r in rows
        ],
        "unread": unread,
        "total": total,
    }


@router.post("/notifications/{record_id}/read")
def read_notification(
    record_id: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)
):
    query = select(NetworkNotification).where(
        NetworkNotification.org_id == user.org_id,
        NetworkNotification.user_id == user.id,
    )
    if record_id != "all":
        query = query.where(NetworkNotification.id == record_id)
    rows = list(db.scalars(query))
    if not rows and record_id != "all":
        raise HTTPException(404, "Notificación no encontrada")
    for row in rows:
        row.read_at = utcnow()
    db.commit()
    return {"ok": True}


@router.post("/sync")
def sync(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db, user)
    for cap in db.scalars(
        select(NetworkCapacity).where(
            NetworkCapacity.org_id == user.org_id, NetworkCapacity.state == "published"
        )
    ):
        if cap.expires_on < today() or cap.updated_at.date() < today() - timedelta(
            days=7
        ):
            notify(
                db,
                user,
                site_users(db, user, cap.site_id),
                f"stale:{cap.id}:{cap.version}",
                "Revisar vigencia de capacidad",
                "capacity",
                cap.id,
                include_actor=True,
            )
    for req in db.scalars(
        scoped_requirements(db, user).where(
            NetworkRequirement.state == "published",
            NetworkRequirement.search_outcome.is_(None),
            NetworkRequirement.start_date_pending.is_(False),
            NetworkRequirement.start_date >= today(),
            NetworkRequirement.start_date <= today() + timedelta(days=3),
        )
    ):
        if manages(db, user, req.site_id):
            notify(
                db,
                user,
                site_users(db, user, req.site_id),
                f"upcoming:{req.id}:{req.start_date}",
                "Inicio próximo: " + req.title,
                "requirement",
                req.id,
                include_actor=True,
            )
    rebuild_matches(db, user)
    db.commit()
    return {"ok": True}


class ActivitySample(BaseModel):
    section: Literal["home", "requirements", "profiles", "contractors", "capacities", "matches", "messages", "awards", "configuration", "facebook", "publications", "candidate_review", "candidate_chat"]


@router.post("/activity-sample")
def record_activity_sample(body: ActivitySample, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    if user.role not in {"admin", "resident", "supervisor", "analyst"}:
        raise HTTPException(403, "Perfil no autorizado")
    # At most one sample per server minute across tabs. No text, keypresses,
    # URLs, contact IDs or screenshots are collected.
    lock_org(db, user)
    now = utcnow()
    minute = now.replace(second=0, microsecond=0)
    prior = db.scalar(select(OpsChange.id).where(
        OpsChange.org_id == user.org_id, OpsChange.user_id == user.id,
        OpsChange.entity_type == "network_active_minute",
        OpsChange.created_at >= minute,
    ).limit(1))
    if prior:
        return {"recorded": False}
    db.execute(delete(OpsChange).where(
        OpsChange.org_id == user.org_id, OpsChange.entity_type == "network_active_minute",
        OpsChange.created_at < now - timedelta(days=90),
    ))
    event(db, user, "active_minute", user.id, None, {"section": body.section})
    db.commit()
    return {"recorded": True}


class ManagementAssignmentInput(BaseModel):
    owner_id: str | None = Field(default=None, max_length=36)
    revision: str | None = Field(default=None, max_length=36)
    management_hours: int = Field(default=48, ge=1, le=720)
    resident_hours: int = Field(default=24, ge=1, le=720)


@router.get("/requirements/{record_id}/management-assignment")
def get_management_assignment(record_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)):
    row = requirement_for(db, user, record_id, detail=True)
    return {"assignment": management_assignments(db, user, [row.id]).get(row.id),
            "eligible": [{"id": person.id, "name": actor_name(db, person.id)} for person in eligible_management(db, user, row.site_id)]}


@router.put("/requirements/{record_id}/management-assignment")
def put_management_assignment(record_id: str, body: ManagementAssignmentInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    lock_org(db, user)
    row = requirement_for(db, user, record_id, write=True)
    if row.search_outcome or row.state != "published":
        raise HTTPException(409, "La asignación requiere una búsqueda activa")
    previous = management_assignments(db, user, [row.id]).get(row.id) or {}
    if previous.get("revision") != body.revision:
        raise HTTPException(409, "La asignación cambió. Actualiza antes de guardar")
    eligible = eligible_management(db, user, row.site_id)
    if body.owner_id and body.owner_id not in {person.id for person in eligible}:
        raise HTTPException(422, "El responsable debe estar activo y autorizado para esta obra")
    values = body.model_dump(exclude={"revision"})
    event(db, user, "management_assignment", row.id, previous, values)
    db.flush()
    if body.owner_id and body.owner_id != previous.get("owner_id"):
        notify(db, user, [body.owner_id], "management:" + row.id + ":" + management_assignments(db, user, [row.id])[row.id]["revision"],
               "Responsabilidad de gestión asignada: " + row.title, "requirement", row.id, include_actor=True)
    db.commit()
    return get_management_assignment(record_id, user, db)


@router.get("/publication-queue")
def publication_queue(
    q: str = "",
    site_id: str = "",
    zone: str = "",
    state: Literal["all", "review", "preparing", "published", "returned"] = "all",
    limit: int = Query(12, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    if not can_review_network(db, user):
        raise HTTPException(403, "No tienes permiso de gestión de avisos")
    req, post = NetworkRequirement, NetworkFacebookPost
    order = [post.updated_at.desc(), post.id]
    if page_id := settings().facebook_page_id:
        order.insert(0, (post.page_id == page_id).desc())
    post_state = select(post.state).where(
        post.org_id == user.org_id, post.requirement_id == req.id,
    ).order_by(*order).limit(1).scalar_subquery()
    bne_state = select(NetworkBnePublication.state).where(
        NetworkBnePublication.org_id == user.org_id,
        NetworkBnePublication.requirement_id == req.id,
    ).scalar_subquery()
    publication_state = case(
        ((req.state == "draft") & (req.return_reason != ""), "returned"),
        (bne_state.in_(["draft", "rejected", "uncertain", "sending", "review_text", "closing", "close_uncertain", "close_rejected"]), "preparing"),
        (post_state.in_(["published", "registered"]), "published"),
        ((post_state.is_not(None)) | req.publish_to_facebook.is_(True) | bne_state.is_not(None), "preparing"),
        else_="review",
    )
    query = select(req).join(Worksite, Worksite.id == req.site_id).where(
        req.org_id == user.org_id, req.state != "deleted", Worksite.org_id == user.org_id,
        ((req.state == "published") & req.search_outcome.is_(None))
        | ((req.state == "draft") & (req.return_reason != ""))
        | post_state.is_not(None) | bne_state.is_not(None),
    )
    if user.role == "resident":
        query = query.where(req.site_id.in_(assigned_sites(db, user)))
    if site_id:
        query = query.where(req.site_id == site_id)
    if zone:
        query = query.where(worksite_zone_name(user) == zone)
    if q.strip():
        pattern = "%" + q.strip()[:180] + "%"
        query = query.where(req.title.ilike(pattern) | req.specialty.ilike(pattern) |
                            Worksite.name.ilike(pattern) | Worksite.public_area.ilike(pattern) | worksite_zone_name(user).ilike(pattern))
    counts = dict(db.execute(query.with_only_columns(
        publication_state, func.count(req.id), maintain_column_froms=True,
    ).group_by(publication_state)).all())
    if state != "all":
        query = query.where(publication_state == state)
    records = db.execute(query.add_columns(Worksite.name, worksite_zone_name(user), publication_state)
                         .order_by(req.created_at.desc(), req.id).limit(limit).offset(offset))
    rows = []
    for row, site, area, bucket in records:
        facebook = status_view(db, row)
        bne_post = db.scalar(select(NetworkBnePublication).where(NetworkBnePublication.org_id == user.org_id, NetworkBnePublication.requirement_id == row.id))
        rows.append({
            "id": row.id, "title": row.title, "specialty": row.specialty, "site": site,
            "zone": area, "priority": row.priority, "created_at": row.created_at,
            "start_date": None if row.start_date_pending else row.start_date, "state": bucket,
            "can_manage": facebook["can_prepare"] or facebook["can_register"],
            "post_url": facebook["post_url"], "facebook_state": facebook["state"],
            "bne_state": bne_post.state if bne_post else None,
            "last_interaction": max(row.updated_at, bne_post.updated_at) if bne_post else row.updated_at,
            "can_bne": row.state == "published" and row.search_outcome is None,
            "facebook_selected": row.publish_to_facebook or bool(facebook["post_url"]),
        })
    return {"rows": rows, "counts": counts, "total": sum(counts.values()) if state == "all" else counts.get(state, 0)}


CONFIGURATION_EVENTS = {
    "worksite": "Obra creada",
    "network_account": "Cuenta o permisos actualizados",
    "network_worksite_public_area": "Zona pública actualizada",
    "network_management_assignment": "Responsable o plazo actualizado",
    "network_zone": "Zona de Red de Obras actualizada",
    "network_worksite_zone": "Zona de la obra actualizada",
    "network_worksite_status": "Estado de la obra actualizado",
}


@router.get("/configuration/summary")
def configuration_summary(user: User = Depends(administrator), db: Session = Depends(get_db)):
    zones = db.scalars(select(NetworkZone).where(NetworkZone.org_id == user.org_id).order_by(NetworkZone.name))
    assignments = db.execute(select(NetworkWorksiteZone.site_id, NetworkWorksiteZone.zone_id)
                             .join(Worksite, Worksite.id == NetworkWorksiteZone.site_id)
                             .join(NetworkZone, NetworkZone.id == NetworkWorksiteZone.zone_id)
                             .where(Worksite.org_id == user.org_id, NetworkZone.org_id == user.org_id))
    return {
        "zones": [{"id": zone.id, "name": zone.name, "active": zone.active} for zone in zones],
        "assignments": dict(assignments.all()),
        "work_states": dict(db.execute(select(NetworkWorksiteZone.site_id, NetworkWorksiteZone.active)
            .join(Worksite, Worksite.id == NetworkWorksiteZone.site_id).where(Worksite.org_id == user.org_id)).all()),
        "users": db.scalar(select(func.count(User.id)).where(User.org_id == user.org_id)),
        "history": db.scalar(select(func.count(OpsChange.id)).where(
            OpsChange.org_id == user.org_id, OpsChange.entity_type.in_(CONFIGURATION_EVENTS),
        )),
    }


class NetworkZoneInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    active: bool = True


@router.post("/configuration/zones", status_code=201)
@router.put("/configuration/zones/{zone_id}")
def save_network_zone(body: NetworkZoneInput, zone_id: str | None = None,
                      user: User = Depends(administrator), db: Session = Depends(get_db)):
    lock_org(db, user)
    name = " ".join(body.name.split())
    name_key = key(name)
    if len(name_key) < 2:
        raise HTTPException(422, "Indica un nombre de zona")
    zone = record_for(db, NetworkZone, user, zone_id) if zone_id else None
    duplicate = db.scalar(select(NetworkZone.id).where(NetworkZone.org_id == user.org_id,
                                                       NetworkZone.name_key == name_key))
    if duplicate and duplicate != zone_id:
        raise HTTPException(409, "Ya existe una zona con ese nombre")
    before = {"name": zone.name, "active": zone.active} if zone else None
    if zone is None:
        zone = NetworkZone(org_id=user.org_id)
        db.add(zone)
    zone.name, zone.name_key, zone.active = name, name_key, body.active
    db.flush()
    event(db, user, "zone", zone.id, before, {"name": name, "active": body.active})
    db.commit()
    return {"id": zone.id, "name": zone.name, "active": zone.active}


class WorksiteZoneInput(BaseModel):
    zone_id: str = ""


@router.put("/configuration/sites/{site_id}/zone")
def set_worksite_zone(site_id: str, body: WorksiteZoneInput,
                      user: User = Depends(administrator), db: Session = Depends(get_db)):
    lock_org(db, user)
    require_site(db, user, site_id, write=True)
    assignment = db.get(NetworkWorksiteZone, site_id)
    previous = (assignment.zone_id or "") if assignment else ""
    if body.zone_id == previous:
        return {"zone_id": previous}
    if body.zone_id:
        zone = record_for(db, NetworkZone, user, body.zone_id)
        if not zone.active:
            raise HTTPException(409, "Activa la zona antes de asignarla a una obra")
        if assignment:
            assignment.zone_id = zone.id
        else:
            db.add(NetworkWorksiteZone(site_id=site_id, zone_id=zone.id))
    elif assignment:
        assignment.zone_id = None
    event(db, user, "worksite_zone", site_id, {"zone_id": previous}, {"zone_id": body.zone_id})
    db.commit()
    return {"zone_id": body.zone_id}


class WorksiteStatusInput(BaseModel):
    active: bool


@router.put("/configuration/sites/{site_id}/status")
def set_worksite_status(site_id: str, body: WorksiteStatusInput,
                        user: User = Depends(administrator), db: Session = Depends(get_db)):
    lock_org(db, user)
    require_site(db, user, site_id, write=True)
    assignment = db.get(NetworkWorksiteZone, site_id)
    previous = assignment.active if assignment else True
    if previous != body.active:
        if assignment is None:
            assignment = NetworkWorksiteZone(site_id=site_id)
            db.add(assignment)
        assignment.active = body.active
        event(db, user, "worksite_status", site_id, {"active": previous}, {"active": body.active})
        db.commit()
    return {"active": body.active}


@router.get("/configuration/history")
def configuration_history(
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(OpsChange).where(
        OpsChange.org_id == user.org_id,
        OpsChange.entity_type.in_(CONFIGURATION_EVENTS),
    ).order_by(OpsChange.created_at.desc(), OpsChange.id).limit(50))
    return [{"id": row.id, "action": CONFIGURATION_EVENTS[row.entity_type],
             "actor": actor_name(db, row.user_id), "at": row.created_at} for row in rows]


@router.get("/project-analysis")
def project_analysis(
    site_id: str | None = None,
    specialty: str = "",
    export: Literal["results", "people", "deadlines"] | None = None,
    days: int = Query(90, ge=1, le=90),
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    query = scoped_requirements(db, user)
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    data = search_analysis(db, user, query, all_deadlines=export == "deadlines", days=days,
                           include_activity=not site_id and not specialty, site_id=site_id)
    if export is None:
        return data
    return Response(analysis_csv(data, export), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="red-de-obras-{export}.csv"',
        "Cache-Control": "no-store",
    })


@router.get("/overview")
def overview(
    site_id: str | None = None,
    specialty: str = "",
    mine: bool = False,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    query = scoped_requirements(db, user)
    if mine and user.role == "resident":
        query = query.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    reqs = list(db.scalars(query))
    views = [requirement_view(db, user, r) for r in reqs]
    open_work = [
        r for r in views
        if r["state"] == "published" and r["allocation_state"] not in {"completed", "cancelled"}
    ]
    active = [r for r in open_work if not r["search_closed"]]
    parts = [i for r in open_work for i in r["items"]]
    relevant_awards = [a for i in parts for a in i["awards"]]
    capacities_q = select(NetworkCapacity).where(
        NetworkCapacity.org_id == user.org_id,
        NetworkCapacity.state == "published",
        NetworkCapacity.expires_on >= today(),
        NetworkCapacity.availability.notin_(["discarded", "committed"]),
    )
    if mine and user.role == "resident":
        capacities_q = capacities_q.where(NetworkCapacity.site_id.in_(assigned_sites(db, user)))
    if site_id:
        capacities_q = capacities_q.where(NetworkCapacity.site_id == site_id)
    if specialty:
        capacities_q = capacities_q.where(
            NetworkCapacity.specialty_key == key(specialty)
        )
    by_site, by_specialty = {}, {}
    for r in active:
        by_site[r["site"]] = by_site.get(r["site"], 0) + 1
        by_specialty[r["specialty"]] = by_specialty.get(r["specialty"], 0) + 1
    unread_q = (
        select(func.count(NetworkMessage.id))
        .join(
            NetworkParticipant,
            NetworkParticipant.conversation_id == NetworkMessage.conversation_id,
        )
        .where(
            NetworkMessage.org_id == user.org_id,
            NetworkParticipant.user_id == user.id,
            NetworkMessage.sender_id != user.id,
            (NetworkParticipant.read_at.is_(None))
            | (NetworkMessage.created_at > NetworkParticipant.read_at),
        )
    )
    coord_q = (
        select(func.count(NetworkCoordination.id))
        .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
        .join(NetworkRequirement, NetworkRequirement.id == NetworkMatch.requirement_id)
        .join(NetworkCapacity, NetworkCapacity.id == NetworkMatch.capacity_id)
        .where(
            NetworkCoordination.org_id == user.org_id,
            NetworkCoordination.state.notin_(["finished", "rejected", "cancelled"]),
        )
    )
    if user.role == "resident":
        allowed = assigned_sites(db, user)
        relevant_conversations = (
            select(NetworkConversation.id)
            .join(
                NetworkCoordination,
                NetworkCoordination.id == NetworkConversation.coordination_id,
            )
            .join(NetworkMatch, NetworkMatch.id == NetworkCoordination.match_id)
            .join(
                NetworkRequirement, NetworkRequirement.id == NetworkMatch.requirement_id
            )
            .join(NetworkCapacity, NetworkCapacity.id == NetworkMatch.capacity_id)
            .where(
                NetworkRequirement.site_id.in_(allowed)
                | NetworkCapacity.site_id.in_(allowed)
            )
        )
        unread_q = unread_q.where(
            NetworkMessage.conversation_id.in_(relevant_conversations)
        )
        coord_q = coord_q.where(
            NetworkRequirement.site_id.in_(allowed)
            | NetworkCapacity.site_id.in_(allowed)
        )
    elif user.role not in {"admin", "supervisor", "analyst"}:
        coord_q = coord_q.where(NetworkCoordination.created_by == user.id)
    if site_id:
        coord_q = coord_q.where(
            (NetworkRequirement.site_id == site_id)
            | (NetworkCapacity.site_id == site_id)
        )
    if specialty:
        coord_q = coord_q.where(NetworkRequirement.specialty_key == key(specialty))
    time_to_award = []
    for req in reqs:
        first = db.scalar(
            select(func.min(NetworkAward.created_at))
            .join(NetworkItem, NetworkItem.id == NetworkAward.item_id)
            .where(NetworkItem.requirement_id == req.id)
        )
        if first:
            time_to_award.append(
                max(0, (first - req.created_at).total_seconds() / 86400)
            )
    pending_clearance = sum(
        clearance(
            db,
            user,
            a["contractor_id"],
            a["site_id"],
            a["start_date"].strftime("%Y-%m"),
        )["state"]
        != "enabled"
        for a in relevant_awards
    )
    return {
        "requirements": len(active),
        "urgent": sum(r["priority"] in {"high", "urgent"} for r in active),
        "pending_items": sum(i["pending"] > 0 for i in parts),
        "partial_items": sum(i["state"] == "partial" for i in parts),
        "awarded_items": sum(i["state"] == "allocated" for i in parts),
        "capacities": db.scalar(
            select(func.count()).select_from(capacities_q.subquery())
        ),
        "matches": matches(site_id, specialty, 1, 0, user, db)["total"],
        "active_coordinations": db.scalar(coord_q),
        "awards": len(relevant_awards),
        "pending_clearance": pending_clearance,
        "enabled_awards": len(relevant_awards) - pending_clearance,
        "average_award_days": round(sum(time_to_award) / len(time_to_award), 1)
        if time_to_award
        else None,
        "unread_messages": db.scalar(unread_q),
        "by_site": by_site,
        "by_specialty": by_specialty,
    }


@router.get("/calendar")
def calendar(
    start: date,
    end: date,
    site_id: str | None = None,
    specialty: str = "",
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    if end < start or (end - start).days > 93:
        raise HTTPException(422, "Selecciona un rango de hasta 93 días")
    events = []
    query = scoped_requirements(db, user, include_archived=True).where(
        NetworkRequirement.state.in_(["published", "archived"]),
        NetworkRequirement.start_date_pending.is_(False),
        NetworkRequirement.start_date <= end,
        NetworkRequirement.end_date >= start,
    )
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    for req in db.scalars(query):
        if req.state == "published":
            events.append(
                {
                    "id": req.id,
                    "kind": "requirement",
                    "title": req.title,
                    "site_id": req.site_id,
                    "date": req.start_date,
                    "end_date": req.end_date,
                    "overdue": req.deadline < today(),
                }
            )
        if manages(db, user, req.site_id):
            for award in db.scalars(
                select(NetworkAward)
                .join(NetworkItem, NetworkItem.id == NetworkAward.item_id)
                .where(
                    NetworkItem.requirement_id == req.id,
                    NetworkAward.state != "revoked",
                )
            ):
                events.append(
                    {
                        "id": award.id,
                        "kind": "award",
                        "requirement_id": req.id,
                        "title": db.get(Contractor, award.contractor_id).name,
                        "site_id": req.site_id,
                        "date": award.start_date,
                        "end_date": award.end_date,
                        "overdue": False,
                    }
                )
    cap_query = select(NetworkCapacity).where(
        NetworkCapacity.org_id == user.org_id,
        NetworkCapacity.state == "published",
        NetworkCapacity.available_date >= start,
        NetworkCapacity.available_date <= end,
    )
    if site_id:
        cap_query = cap_query.where(NetworkCapacity.site_id == site_id)
    if specialty:
        cap_query = cap_query.where(NetworkCapacity.specialty_key == key(specialty))
    for cap in db.scalars(cap_query):
        events.append(
            {
                "id": cap.id,
                "kind": "capacity",
                "title": db.get(Contractor, cap.contractor_id).name,
                "site_id": cap.site_id,
                "date": cap.available_date,
                "end_date": cap.available_date,
                "overdue": cap.expires_on < today(),
            }
        )
    return events


@router.get("/report")
def network_report(
    site_id: str | None = None,
    specialty: str = "",
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    import csv
    from io import StringIO

    query = scoped_requirements(db, user, include_archived=True)
    if user.role == "resident":
        query = query.where(NetworkRequirement.site_id.in_(assigned_sites(db, user)))
    if site_id:
        require_site(db, user, site_id)
        query = query.where(NetworkRequirement.site_id == site_id)
    if specialty:
        query = query.where(NetworkRequirement.specialty_key == key(specialty))
    output = StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "Obra",
            "Requerimiento",
            "Partida",
            "Total solicitado",
            "Unidad",
            "Adjudicado a",
            "RUT",
            "Cantidad adjudicada",
            "Saldo pendiente de la partida",
            "Cantidad ejecutada",
            "Estado adjudicación",
            "Inicio",
            "Término",
            "Responsable",
            "Habilitación en destino",
        ]
    )

    def safe(value):
        value = str(value or "")
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    for req in db.scalars(query.order_by(NetworkRequirement.created_at)):
        view = requirement_view(db, user, req, detailed=True)
        for item in view["items"]:
            for award in item["awards"] or [None]:
                writer.writerow(
                    [
                        safe(view["site"]),
                        safe(view["title"]),
                        safe(item["name"]),
                        item["quantity"],
                        safe(item["unit"]),
                        safe(award["contractor"] if award else "Sin asignar"),
                        safe(award["rut"] if award else ""),
                        award["quantity"] if award else 0,
                        item["pending"],
                        award["executed"] if award else 0,
                        safe(award["state"] if award else "pending"),
                        str(award["start_date"]) if award else "",
                        str(award["end_date"]) if award else "",
                        safe(award["awarded_by"] if award else ""),
                        safe(award["clearance"]["label"] if award else ""),
                    ]
                )
    event(
        db,
        user,
        "report",
        user.org_id,
        None,
        {"site_id": site_id, "specialty": specialty},
    )
    db.commit()
    return Response(
        "\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="red-de-obras.csv"',
            "Cache-Control": "no-store",
        },
    )
