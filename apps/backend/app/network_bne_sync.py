"""Bounded, opt-in read-only BNE intake. No network calls with DB row locks held."""
from datetime import timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select, func
from .models import Organization, User, utcnow
from .network_models import NetworkBnePublication, NetworkBneTracking, NetworkBneSyncState, NetworkRequirement
from .network_service import notify
from . import network_bne as bne, network_bne_connections as connections

ACTIVE_STATES={"pending_validation","review_text","published","active"}

def offer_environment(row):
    return "PRODUCTION" if (row.draft_data or {}).get("catalog_environment")=="PRODUCTION" else "TEST"

def active(req,row):
    return bool(req and row and req.org_id==row.org_id and req.id==row.requirement_id
                and req.state=="published" and req.search_outcome is None
                and row.state in ACTIVE_STATES and row.offer_id and row.offer_id.isascii()
                and row.offer_id.isdecimal() and len(row.offer_id)<=20)

def parse_page(data):
    if not isinstance(data,dict) or not isinstance(data.get("content"),list) or len(data["content"])>20 or type(data.get("last")) is not bool:
        raise HTTPException(502,"Página de candidatos BNE inválida")
    ids=set()
    for item in data["content"]:
        p=item.get("persona") if isinstance(item,dict) else None
        pid=p.get("id") if isinstance(p,dict) else None
        if type(pid) is not int or not 0<pid<10**20:
            raise HTTPException(502,"Identificador BNE inválido")
        ids.add(str(pid))
    return ids,data["last"]

def insert_candidates(db,req,row,actor,ids,*,automatic=False):
    new=0
    env=offer_environment(row)
    for pid in sorted(ids):
        existing=db.scalar(select(NetworkBneTracking.id).where(
            NetworkBneTracking.org_id==req.org_id,NetworkBneTracking.requirement_id==req.id,
            NetworkBneTracking.environment==env,NetworkBneTracking.offer_id==row.offer_id,
            NetworkBneTracking.person_id==pid).limit(1))
        if existing is None:
            db.add(NetworkBneTracking(org_id=req.org_id,requirement_id=req.id,
                environment=env,offer_id=row.offer_id,person_id=pid,revision=1,stage="received",
                note="Recepción automática BNE (autorizada)" if automatic else "Registro inicial desde consulta BNE autorizada",
                actor_id=actor.id))
            new+=1
    db.flush()
    return new

def current_offer(db,state):
    req=db.get(NetworkRequirement,state.requirement_id)
    row=db.scalar(select(NetworkBnePublication).where(
        NetworkBnePublication.org_id==state.org_id,NetworkBnePublication.requirement_id==state.requirement_id))
    return req,row

def valid_state(db,state,req,row):
    actor=db.get(User,state.actor_id)
    return bool(actor and actor.enabled and actor.role=="admin" and actor.org_id==state.org_id
                and active(req,row) and row.org_id==state.org_id
                and (offer_environment(row),row.offer_id)==(state.environment,state.offer_id))

def view(state,worker_enabled):
    if not state:
        return {"enabled":False,"worker_enabled":worker_enabled,"status":"idle","page":0,"last_success_at":None}
    return {"enabled":state.enabled,"worker_enabled":worker_enabled,"status":state.status,
            "page":state.page,"last_success_at":state.last_success_at,"due_at":state.due_at}

def notify_activity(db,req,row,actor,new,now):
    admins=list(db.scalars(select(User.id).where(User.org_id==req.org_id,User.enabled.is_(True),User.role=="admin")))
    recipients=set(admins+[req.created_by])
    if new:
        # One notification for the successful batch; no contact details or applicant IDs.
        notify(db,actor,recipients,"bne-new:"+str(uuid4()),f"BNE: {new} nuevos postulantes en una solicitud","requirement",req.id,include_actor=True)
    scope=(NetworkBneTracking.org_id==req.org_id,NetworkBneTracking.requirement_id==req.id,
           NetworkBneTracking.environment==offer_environment(row),NetworkBneTracking.offer_id==row.offer_id)
    latest=select(NetworkBneTracking.person_id.label("pid"),func.max(NetworkBneTracking.revision).label("rev")).where(*scope).group_by(NetworkBneTracking.person_id).subquery()
    records=db.scalars(select(NetworkBneTracking).join(latest,
        (NetworkBneTracking.person_id==latest.c.pid)&(NetworkBneTracking.revision==latest.c.rev)).where(
        *scope,NetworkBneTracking.stage.not_in(("entered","discarded")),NetworkBneTracking.created_at<=now-timedelta(hours=24)).order_by(NetworkBneTracking.created_at).limit(100))
    for item in records:
        # Independent thresholds with a stable per-history-record key. No duplicate reminders.
        for hours in (24,48):
            stamp=item.created_at
            if stamp.tzinfo is None: stamp=stamp.replace(tzinfo=now.tzinfo)
            if stamp<=now-timedelta(hours=hours):
                notify(db,actor,recipients,f"bne-stale:{item.id}:{hours}",
                       f"BNE: postulante sin gestión durante {hours} h","requirement",req.id,include_actor=True)

def run_one(Session,now=None):
    """Process at most one page. Lease permits recovery after restart; stale writes are discarded."""
    now=now or utcnow()
    lease=str(uuid4())
    with Session.begin() as db:
        state=db.scalar(select(NetworkBneSyncState).where(
            NetworkBneSyncState.enabled.is_(True),NetworkBneSyncState.due_at<=now).order_by(
            NetworkBneSyncState.due_at,NetworkBneSyncState.id).with_for_update(skip_locked=True).limit(1))
        if state is None: return False
        req,row=current_offer(db,state)
        if not valid_state(db,state,req,row):
            state.enabled=False;state.status="paused";state.lease=None
            return True
        state.lease=lease
        state.due_at=now+timedelta(minutes=5)
        state.status="polling"
        state_id,org,env,offer,page=state.id,state.org_id,state.environment,state.offer_id,state.page
    ids=set();last=False;error=None
    try:
        with Session() as db:
            # Only explicitly verified encrypted connections are used by the worker.
            connection=connections.find_connection(db,org,env)
            if not connection or not connection.verified_at:
                raise HTTPException(409,"Conexión BNE no verificada")
            client=connections.stored_client(connection,production_operations=env=="PRODUCTION")
            _,data,_=client.call("POST",f"{bne.O}/ofertas/{offer}/postulantes/busqueda?page={page}&size=20",{},timeout=10)
            ids,last=parse_page(data)
    except bne.BneError as exc:
        error=exc.status
    except HTTPException as exc:
        error=exc.status_code
    except (RuntimeError,ValueError,TypeError):
        error=502
    with Session.begin() as db:
        db.scalar(select(Organization).where(Organization.id==org).with_for_update())
        state=db.scalar(select(NetworkBneSyncState).where(NetworkBneSyncState.id==state_id).with_for_update())
        if not state or not state.enabled or state.lease!=lease:
            return True
        req,row=current_offer(db,state)
        if not valid_state(db,state,req,row):
            state.enabled=False;state.status="paused";state.lease=None
            return True
        state.lease=None
        if error is not None:
            state.failures+=1
            state.status="http_"+str(error)
            if error in (400,401,403,404,409,422):
                state.enabled=False
            # Back off; a 429 conservatively pauses for an hour. Operator can inspect and re-enable.
            if error==429:
                state.enabled=False
            state.due_at=now+timedelta(minutes=min(60,2**min(6,state.failures)))
            return True
        actor=db.get(User,state.actor_id)
        new=insert_candidates(db,req,row,actor,ids,automatic=True)
        notify_activity(db,req,row,actor,new,now)
        state.page=0 if last else page+1
        state.last_success_at=now
        state.failures=0
        state.status="ok"
        if state.page>10000:
            state.enabled=False;state.status="page_limit";state.page=0
        state.due_at=now+timedelta(minutes=1)
    return True
