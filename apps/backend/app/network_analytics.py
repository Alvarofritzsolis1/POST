"""Metrics for the search workflow, using recorded events and request deadlines."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .models import User
from .network_models import NetworkMembership, NetworkRequirement
from .network_service import actor_name, search_stage, today, workflow_progress
from .ops_models import OpsChange, Worksite


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def search_analysis(db, user, query):
    current = today()
    period_start = current - timedelta(days=89)
    zone = ZoneInfo("America/Santiago")
    start = datetime.combine(period_start, datetime.min.time(), zone)
    requirements = list(db.scalars(query))
    requests = {row.id: row for row in requirements}
    worksites = dict(db.execute(select(Worksite.id, Worksite.name).where(
        Worksite.org_id == user.org_id,
    )).all())
    people = list(db.scalars(select(User).where(
        User.org_id == user.org_id,
        User.role.in_(["admin", "resident", "supervisor", "analyst"]),
    ).order_by(User.enabled.desc(), User.email)))
    activity = defaultdict(Counter)
    last_action = {}
    first = {}
    for action in db.scalars(select(OpsChange).where(
        OpsChange.org_id == user.org_id,
        OpsChange.entity_id.in_(query.with_only_columns(NetworkRequirement.id)),
        OpsChange.entity_type.in_([
            "network_candidate_decision", "network_candidate_follow_up",
            "network_candidate_search_closed", "network_requirement",
            "network_candidate_profile_corrected", "network_candidate_interest",
        ]),
        OpsChange.created_at >= start,
    ).order_by(OpsChange.created_at, OpsChange.id)):
        data = (action.changes.get("to") or {})
        key = data.get("action") if action.entity_type == "network_candidate_decision" else action.entity_type
        activity[action.user_id][key] += 1
        last_action[action.user_id] = action.created_at
        request = requests[action.entity_id]
        if key in {"approve", "select", "confirm", "network_candidate_search_closed"}:
            elapsed = (_aware(action.created_at) - _aware(request.created_at)).total_seconds() / 86400
            first.setdefault((request.id, key), max(0, elapsed))

    enabled = {person.id: person.enabled for person in people}
    memberships = defaultdict(list)
    for member, site in db.execute(select(NetworkMembership.user_id, NetworkMembership.site_id)
                                  .where(NetworkMembership.site_id.in_(worksites))):
        memberships[member].append(worksites[site])

    pending = [row for row in requirements if row.state == "published" and not row.search_outcome]
    progress = workflow_progress(db, user, [row.id for row in pending])
    stages = {"confirmed": "Finalizar requerimiento", "selected": "Confirmar acuerdo", "enabled": "Revisar prospectos"}
    deadline_rows = []
    pending_by_user = Counter()
    names = {person.id: actor_name(db, person.id) for person in people}
    for row in sorted(pending, key=lambda requirement: (requirement.deadline, requirement.id)):
        stage = search_stage(row, progress.get(row.id, {}))
        assigned_resident = stage in stages and enabled.get(row.created_by)
        if assigned_resident:
            pending_by_user[row.created_by] += 1
        deadline_rows.append({
            "id": row.id, "title": row.title, "site": worksites[row.site_id],
            "action": stages.get(stage, "Completar revisión de prospectos"),
            "responsible": names[row.created_by] if assigned_resident else None,
            "deadline": row.deadline, "days_remaining": (row.deadline - current).days,
            "days_open": max(0, (current - _aware(row.created_at).astimezone(zone).date()).days),
        })

    durations = {}
    for key in ("approve", "select", "confirm", "network_candidate_search_closed"):
        values = [days for (_, stage), days in first.items() if stage == key]
        durations[key] = {"count": len(values), "days": round(sum(values) / len(values), 1) if values else None}

    closed = [
        row.search_outcome for row in requirements
        if row.search_outcome and datetime.fromisoformat(row.search_outcome["closed_at"]) >= start
    ]
    return {
        "start": period_start,
        "end": current,
        "created": sum(_aware(row.created_at) >= start for row in requirements),
        "active": len(pending),
        "agreements": sum(outcome["outcome"] == "agreement" for outcome in closed),
        "without_agreement": sum(outcome["outcome"] == "no_agreement" for outcome in closed),
        "overdue": sum(row["days_remaining"] < 0 for row in deadline_rows),
        "durations": durations,
        "people": [{
            "id": person.id, "name": names[person.id], "role": person.role,
            "enabled": person.enabled, "sites": sorted(memberships[person.id]),
            "last_action": last_action.get(person.id),
            "actions": sum(activity[person.id].values()),
            "decisions": sum(activity[person.id][key] for key in ("approve", "select", "confirm")),
            "pending": pending_by_user[person.id],
        } for person in people],
        "deadline_total": len(deadline_rows),
        "deadlines": deadline_rows[:100],
    }
