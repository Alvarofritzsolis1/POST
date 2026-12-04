"""Metrics for the search workflow, using recorded events and request deadlines."""

from collections import Counter, defaultdict
import csv
from io import StringIO
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .models import User
from .network_models import NetworkMembership, NetworkRequirement, NetworkWorksiteZone, NetworkZone
from .network_service import actor_name, workflow_task, today, workflow_progress, management_assignments, eligible_management
from .ops_models import OpsChange, Worksite


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


CANDIDATE_TIMING = {
    "approve": (None, "enabled", "Primer filtro"),
    "select": ("enabled", "selected", "Selección"),
    "confirm": ("selected", "confirmed", "Acuerdo"),
}


def _record_candidate_time(positions, samples, action, lead_id, at, submitted_at, period_start):
    if not lead_id:
        return
    if action == "withdraw":
        positions[lead_id] = ("enabled", at)
        return
    if action in {"hold", "reopen"}:
        positions.pop(lead_id, None)
        return
    if action not in CANDIDATE_TIMING:
        return
    expected_stage, next_stage, label = CANDIDATE_TIMING[action]
    previous = positions.get(lead_id)
    begin = submitted_at
    if expected_stage is not None:
        begin = previous[1] if previous and previous[0] == expected_stage else None
    if begin and period_start <= at and begin <= at:
        samples[label].append((at - begin).total_seconds() / 3600)
    positions[lead_id] = (next_stage, at)


def search_analysis(db, user, query, *, all_deadlines=False, days=90, include_activity=True, site_id=None):
    current = today()
    period_start = current - timedelta(days=days - 1)
    zone = ZoneInfo("America/Santiago")
    start = datetime.combine(period_start, datetime.min.time(), zone)
    now = datetime.now(timezone.utc)
    requirements = list(db.scalars(query))
    requests = {row.id: row for row in requirements}
    worksites = {site.id: site for site in db.scalars(
        select(Worksite).where(Worksite.org_id == user.org_id),
    )}
    site_zones = dict(db.execute(select(NetworkWorksiteZone.site_id, NetworkZone.name)
        .join(NetworkZone, NetworkZone.id == NetworkWorksiteZone.zone_id)
        .where(NetworkZone.org_id == user.org_id)).all())
    people = list(db.scalars(select(User).where(
        User.org_id == user.org_id,
        User.role.in_(["admin", "resident", "supervisor", "analyst"]),
    ).order_by(User.enabled.desc(), User.email)))
    activity = defaultdict(Counter)
    last_action = {}
    first = {}
    milestone = {}
    returned = {}
    candidate_positions = defaultdict(dict)
    stage_samples = {label: [] for _, _, label in CANDIDATE_TIMING.values()}
    stage_samples["Cierre con acuerdo"] = []
    submitted = {}
    historical_goals = {}
    first_review = {}
    completed_stages = {}
    recent_actions = defaultdict(list)
    for action in db.scalars(select(OpsChange).where(
        OpsChange.org_id == user.org_id,
        OpsChange.entity_id.in_(query.with_only_columns(NetworkRequirement.id)),
        OpsChange.entity_type.in_([
            "network_candidate_decision", "network_candidate_follow_up",
            "network_candidate_search_closed", "network_requirement",
            "network_candidate_profile_corrected", "network_candidate_interest",
            "network_requirement_returned", "network_management_assignment", "network_entry_documents",
        ]),
        # Earlier milestones are needed to measure intervals ending within the period.
        OpsChange.created_at <= now,
    ).order_by(OpsChange.created_at, OpsChange.id)):
        data = (action.changes.get("to") or {})
        key = data.get("action") if action.entity_type == "network_candidate_decision" else action.entity_type
        request = requests[action.entity_id]
        at = _aware(action.created_at)
        if at >= start:
            activity[action.user_id][key] += 1
            last_action[action.user_id] = action.created_at
            recent_actions[action.user_id].append({"requirement_id": request.id, "title": request.title, "action": key, "at": action.created_at})
        if key == "network_requirement" and data.get("state") == "published":
            before = action.changes.get("from") or {}
            if before.get("state") != "published":
                submitted[request.id] = at
        if key == "network_requirement_returned":
            returned[request.id] = at
            candidate_positions.pop(request.id, None)
            first_review.pop(request.id, None)
        if key == "network_management_assignment":
            historical_goals[request.id] = data
        hours = None
        label = None
        if action.entity_type == "network_candidate_decision":
            label = CANDIDATE_TIMING.get(key, (None, None, None))[2]
            count = len(stage_samples[label]) if label else 0
            _record_candidate_time(candidate_positions[request.id], stage_samples, key,
                                   data.get("lead_id"), at, submitted.get(request.id), start)
            if label and len(stage_samples[label]) > count:
                hours = stage_samples[label][-1]
        if key == "network_candidate_search_closed" and at >= start and data.get("outcome") == "agreement":
            winners = {winner.get("id") for winner in (request.search_outcome or {}).get("confirmed", [])}
            agreements = [stamp for lead_id, (stage, stamp) in candidate_positions[request.id].items()
                          if lead_id in winners and stage == "confirmed" and stamp <= at]
            if agreements:
                label = "Cierre con acuerdo"
                hours = (at - min(agreements)).total_seconds() / 3600
                stage_samples[label].append(hours)
        def record_stage(stage, elapsed, target):
            completed_stages.setdefault((request.id, stage), {
                "id": request.id, "title": request.title, "site": worksites[request.site_id].name,
                "action": stage, "owner_id": action.user_id,
                "stage_hours": round(elapsed, 2), "target_hours": target,
                "stage_overdue": elapsed > target, "at": action.created_at,
            })

        goals = historical_goals.get(request.id, {})
        submitted_at = submitted.get(request.id)
        if key in {"evaluate", "approve"} and submitted_at and submitted_at <= at and request.id not in first_review:
            first_review[request.id] = at
            if at >= start:
                record_stage("Primera gestión", (at - submitted_at).total_seconds() / 3600, goals.get("management_hours", 24))
        if at >= start and key == "approve":
            reviewed = first_review.get(request.id)
            if reviewed and reviewed < at:
                record_stage("Contacto habilitado", (at - reviewed).total_seconds() / 3600, goals.get("management_hours", 48))
        elif hours is not None and label:
            default_target = 48 if key == "confirm" else 24
            record_stage(label, hours, goals.get("resident_hours", default_target))
        if key in {"approve", "select", "confirm", "network_candidate_search_closed"}:
            elapsed = (_aware(action.created_at) - _aware(request.created_at)).total_seconds() / 86400
            milestone.setdefault((request.id, key), (_aware(action.created_at), action.user_id))
            if milestone[(request.id, key)][0] >= start:
                first.setdefault((request.id, key), max(0, elapsed))

    active_minutes = defaultdict(Counter)
    if include_activity:
        for sample in db.scalars(select(OpsChange).where(
            OpsChange.org_id == user.org_id, OpsChange.entity_type == "network_active_minute",
            OpsChange.created_at >= start,
        )):
            section = (sample.changes.get("to") or {}).get("section")
            if section:
                active_minutes[sample.user_id][section] += 1
    enabled = {person.id: person.enabled for person in people}
    memberships = defaultdict(list)
    for member, site in db.execute(select(NetworkMembership.user_id, NetworkMembership.site_id)
                                  .where(NetworkMembership.site_id.in_(worksites))):
        memberships[member].append(worksites[site].name)

    pending = [
        row for row in requirements
        if not row.search_outcome and (
            row.state == "published" or (row.state == "draft" and bool(row.return_reason))
        )
    ]
    progress = workflow_progress(db, user, [row.id for row in pending])
    deadline_rows = []
    pending_by_user = Counter()
    names = {person.id: actor_name(db, person.id) for person in people}
    assignments = management_assignments(db, user, [row.id for row in pending])
    eligible_by_site = {site_id: {p.id for p in eligible_management(db, user, site_id)} for site_id in {r.site_id for r in pending}}
    for row in sorted(pending, key=lambda requirement: (requirement.deadline, requirement.id)):
        task = workflow_task(row, progress.get(row.id, {}))
        assignment = assignments.get(row.id, {})
        owner = task["owner_id"]
        if task["owner_role"] == "supervisor" and assignment.get("owner_id") in eligible_by_site[row.site_id]:
            owner = assignment["owner_id"]
        assigned = bool(owner and enabled.get(owner))
        task_stage = {"review": "enabled", "confirm": "selected", "close": "confirmed"}.get(task["action"])
        if task_stage:
            starts = [at for stage, at in candidate_positions[row.id].values() if stage == task_stage]
            since = min(starts, default=None)
        elif task["action"] == "correct":
            since = returned.get(row.id)
        elif row.id in first_review:
            since = first_review[row.id]
        else:
            # A resubmission starts management anew; ordinary edits do not.
            since = submitted.get(row.id)
            returned_at = returned.get(row.id)
            if returned_at and (since is None or since < returned_at):
                since = None
        hours = round(max(0, (now - since).total_seconds() / 3600), 2) if since else None
        target = assignment.get("management_hours" if task["owner_role"] == "supervisor" else "resident_hours", 48 if task["owner_role"] == "supervisor" else 24)
        if task["action"] == "manage" and row.id not in first_review:
            target = assignment.get("management_hours", 24)
        if assigned:
            pending_by_user[owner] += 1
        deadline_rows.append({
            "id": row.id, "title": row.title, "site": worksites[row.site_id].name,
            "action": ("Contacto habilitado" if row.id in first_review else "Primera gestión")
                      if task["action"] == "manage" else task["label"],
            "responsible": names[owner] if assigned else None,
            "responsible_role": task["owner_role"],
            "stage_hours": hours, "target_hours": target,
            "stage_overdue": hours > target if hours is not None else None,
            "deadline": row.deadline, "days_remaining": (row.deadline - current).days,
            "days_open": max(0, (current - _aware(row.created_at).astimezone(zone).date()).days),
        })

    durations = {}
    for key in ("approve", "select", "confirm", "network_candidate_search_closed"):
        values = [days for (_, stage), days in first.items() if stage == key]
        durations[key] = {"count": len(values), "days": round(sum(values) / len(values), 1) if values else None}

    stage_metrics = [
        {"label": label, "count": len(values), "hours": round(sum(values) / len(values), 2) if values else None}
        for label, values in stage_samples.items()
    ]
    created = 0
    closed = []
    by_site = defaultdict(Counter)
    by_area = defaultdict(Counter)
    weekly = defaultdict(Counter)
    monthly = defaultdict(Counter)

    def add_event(site, timestamp, label):
        day = _aware(timestamp).astimezone(zone).date()
        by_site[site.name][label] += 1
        by_area[site_zones.get(site.id) or site.public_area or "Zona sin configurar"][label] += 1
        weekly[day - timedelta(days=day.weekday())][label] += 1
        monthly[day.replace(day=1)][label] += 1

    for row in requirements:
        site = worksites[row.site_id]
        if _aware(row.created_at) >= start:
            created += 1
            add_event(site, row.created_at, "created")
        if row.search_outcome:
            timestamp = _aware(datetime.fromisoformat(row.search_outcome["closed_at"]))
            if timestamp >= start:
                closed.append((row, row.search_outcome, timestamp))
                add_event(site, timestamp, row.search_outcome["outcome"])

    on_time = sum(timestamp.astimezone(zone).date() <= row.deadline for row, _, timestamp in closed)
    def breakdown(groups):
        return [
            {"group": group, **{kind: counts[kind] for kind in ("created", "agreement", "no_agreement")}}
            for group, counts in sorted(groups.items())
        ]

    eligible = [person for person in people if person.enabled and (
        not site_id or person.role in {"admin", "supervisor", "analyst"} or worksites[site_id].name in memberships[person.id]
    )]
    completed = [{**row, "responsible": names.get(row["owner_id"]) or actor_name(db, row["owner_id"])}
                 for row in completed_stages.values()]
    return {
        "start": period_start,
        "end": current,
        "created": created,
        "active": len(pending),
        "agreements": sum(outcome["outcome"] == "agreement" for _, outcome, _ in closed),
        "without_agreement": sum(outcome["outcome"] == "no_agreement" for _, outcome, _ in closed),
        "closed_on_time": {"count": on_time, "total": len(closed)},
        "by_site": breakdown(by_site),
        "by_area": breakdown(by_area),
        "weekly": breakdown(weekly),
        "monthly": breakdown(monthly),
        "overdue": sum(row["days_remaining"] < 0 for row in deadline_rows),
        "durations": durations,
        "stage_metrics": stage_metrics,
        "stage_compliance": {"on_time": sum(not row["stage_overdue"] for row in completed), "measured": len(completed)},
        "participation": {"used": sum(bool(activity[person.id]) for person in eligible), "eligible": len(eligible)},
        "cohort_resolved": sum(outcome["outcome"] == "agreement" and _aware(row.created_at) >= start
                               for row, outcome, _ in closed),
        "completed_stages": completed[::-1][:100],
        "activity_scope": "organization" if include_activity else "unavailable_for_filter",
        "pending_by_role": dict(Counter(row["responsible_role"] for row in deadline_rows)),
        "stage_overdue": sum(row["stage_overdue"] is True for row in deadline_rows),
        "people": [{
            "id": person.id, "name": names[person.id], "role": person.role,
            "enabled": person.enabled, "sites": sorted(memberships[person.id]),
            "last_action": last_action.get(person.id),
            "actions": sum(activity[person.id].values()),
            "decisions": sum(activity[person.id][key] for key in ("approve", "select", "confirm")),
            "pending": pending_by_user[person.id],
            "recent_actions": recent_actions[person.id][-10:][::-1],
            "active_minutes": sum(active_minutes[person.id].values()) if active_minutes[person.id] else None,
            "active_by_section": dict(active_minutes[person.id]),
        } for person in people],
        "deadline_total": len(deadline_rows),
        "deadlines": deadline_rows if all_deadlines else deadline_rows[:100],
    }

def analysis_csv(data, section):
    output = StringIO()
    writer = csv.writer(output, delimiter=";")

    def write(row):
        writer.writerow([
            "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
            else value for value in row
        ])

    if section == "people":
        write(["Usuario", "Perfil", "Obras asignadas", "Última acción", "Acciones", "Decisiones", "Solicitudes pendientes"])
        for person in data["people"]:
            write([person["name"], person["role"], ", ".join(person["sites"]), person["last_action"],
                   person["actions"], person["decisions"], person["pending"]])
    elif section == "deadlines":
        write(["Solicitud", "Obra", "Próxima acción", "Cargo responsable", "Responsable asignado", "Plazo", "Días abierta", "Días restantes", "Horas etapa", "Meta horas", "Meta vencida"])
        for row in data["deadlines"]:
            write([row["title"], row["site"], row["action"], row["responsible_role"], row["responsible"] or "Sin responsable asignado",
                   row["deadline"], row["days_open"], row["days_remaining"], row["stage_hours"], row["target_hours"], row["stage_overdue"]])
    else:
        write(["Indicador", "Grupo", "Valor", "Unidad", "Denominador"])
        write(["Inicio del periodo", "", data["start"], "Fecha", ""])
        write(["Fin del periodo", "", data["end"], "Fecha", ""])
        for key, label in [
            ("created", "Creados"), ("active", "Activos"), ("agreements", "Con acuerdo"),
            ("without_agreement", "Sin acuerdo"), ("overdue", "Activos vencidos"),
        ]:
            write([label, "", data[key], "Solicitudes", ""])
        write(["Cierres en plazo", "", data["closed_on_time"]["count"], "Solicitudes", data["closed_on_time"]["total"]])
        write(["Etapas completadas en plazo", "", data["stage_compliance"]["on_time"], "Etapas", data["stage_compliance"]["measured"]])
        write(["Participación", "", data["participation"]["used"], "Usuarios", data["participation"]["eligible"]])
        for key, label in [
            ("approve", "Hasta primer contacto aprobado"), ("select", "Hasta primera selección"),
            ("confirm", "Hasta primer acuerdo"), ("network_candidate_search_closed", "Hasta cierre"),
        ]:
            metric = data["durations"][key]
            write([label, "", metric["days"], "Días promedio", metric["count"]])
        for metric in data["stage_metrics"]:
            write([metric["label"], "", metric["hours"], "Horas promedio por ciclo", metric["count"]])
        for key, label in [("by_site", "Obra"), ("by_area", "Zona"), ("weekly", "Semana"), ("monthly", "Mes")]:
            for group in data[key]:
                for measure, title in [("created", "Creados"), ("agreement", "Con acuerdo"), ("no_agreement", "Sin acuerdo")]:
                    write([title, f"{label} · {group['group']}", group[measure], "Solicitudes", ""])
    return "\ufeff" + output.getvalue()
