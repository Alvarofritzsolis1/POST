"""Scoped real BNE employment publication; historical TEST offers retain their environment."""
from __future__ import annotations
from datetime import date, timedelta, timezone
import base64
import binascii
from .bne_defaults import chile_today, ordinary_hours, salary_code, normalize, has_contact, requirement_conditions, manual_trade, managerial_level
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, ConfigDict, SecretStr
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User, utcnow
from .network_models import NetworkBnePublication, NetworkBneWorksiteDefaults, NetworkBneTracking, NetworkBneSyncState
from .ops_models import Worksite, OpsChange
from .bne_worksite import location_hint
from .network_service import can_review_network, requirement_for, lock_org, event, actor_name
from .security import authorized_user, administrator
from . import network_bne as bne
from . import network_bne_connections as connections
from . import network_bne_sync as intake
from .ai_gateway import encryption_ready
from .network_bne_copy import suggest_copy, suggest_offer, initial_offer

router = APIRouter(prefix="/api/v1/network/bne", tags=["BNE"])

def reviewer(db, user):
    if not can_review_network(db, user):
        raise HTTPException(403, "Sin permiso de gestión de avisos")

def ready(db, user, environment="PRODUCTION"):
    reviewer(db,user)
    if environment=="PRODUCTION":
        return connections.production_ready(db,user.org_id)
    if environment=="TEST":
        return connections.test_ready(db,user.org_id)
    raise HTTPException(409,"Ambiente BNE inválido")

def scoped(db, user, rid):
    reviewer(db,user)
    return requirement_for(db,user,rid,detail=True)

def record(db, user, rid):
    return db.scalar(select(NetworkBnePublication).where(
        NetworkBnePublication.org_id == user.org_id, NetworkBnePublication.requirement_id == rid))

def offer_environment(row):
    # Historical sends predate the stored environment and were exclusively TEST.
    return "PRODUCTION" if (row.draft_data or {}).get("catalog_environment")=="PRODUCTION" else "TEST"

def view(row):
    return {"state":row.state,"offer_id":row.offer_id,"offer_code":row.offer_code,
            "draft_data":row.draft_data,"draft_revision":row.draft_revision,"draft_requirement_version":row.draft_requirement_version,
            "http_status":row.http_status,"correlation_id":row.correlation_id,"updated_at":row.updated_at,"environment":offer_environment(row)}

def external_error(exc):
    # No raw upstream bodies: may contain contact details.
    return HTTPException(429 if exc.status == 429 else 502, f"BNE respondió HTTP {exc.status}. Revisa credenciales, permisos o conexión.")

@router.get("/status")
def status(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    reviewer(db,user)
    test=connections.find_connection(db,user.org_id,"TEST")
    prod=connections.find_connection(db,user.org_id,"PRODUCTION")
    return {"configured":bool(prod and prod.verified_at and encryption_ready()),"environment":"PRODUCTION",
            "production_verified_at":prod.verified_at if prod and encryption_ready() else None,
            "test_verified_at":test.verified_at if test and encryption_ready() else None,
            "production_publication_allowed":bool(prod and prod.verified_at and encryption_ready())}

class ConnectionInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    environment: Literal["TEST","PRODUCTION"]
    rut: str=Field(min_length=9,max_length=16)
    consumer_key: SecretStr=Field(min_length=1,max_length=256)
    consumer_secret: SecretStr=Field(min_length=1,max_length=4096)
    revision: int=Field(ge=0)

@router.get("/connections")
def list_connections(response: Response,user: User=Depends(administrator),db: Session=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    rows=[connections.find_connection(db,user.org_id,env) for env in ("TEST","PRODUCTION")]
    return {"encryption_ready":encryption_ready(),"connections":[connections.public_view(r) for r in rows if r],
            "production_publication_allowed":any(r and r.environment=="PRODUCTION" and r.verified_at for r in rows) and encryption_ready()}

@router.put("/connections")
def configure_connection(body: ConnectionInput,response: Response,user: User=Depends(administrator),db: Session=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    return connections.save_connection(db,user,body)

@router.post("/connections/{environment}/verify")
def verify_connection(environment: Literal["TEST","PRODUCTION"],response: Response,user: User=Depends(administrator),db: Session=Depends(get_db)):
    response.headers["Cache-Control"]="no-store"
    row=connections.find_connection(db,user.org_id,environment)
    if not row:
        raise HTTPException(404,"Conexión no configurada")
    revision=row.revision
    try:
        company_id,rut,name=connections.identity(connections.stored_client(row,cached=False),row.rut)
    except bne.BneError as exc:
        raise connections.safe_error(exc) from None
    lock_org(db,user)
    if user.role!="admin":
        raise HTTPException(403,"Solo el administrador puede verificar BNE")
    db.refresh(row)
    if row.revision!=revision or row.company_id!=company_id or row.rut!=rut:
        raise HTTPException(409,"La conexión cambió durante la verificación")
    row.verified_at=utcnow()
    row.company_name=name
    db.commit()
    return connections.public_view(row)

@router.get("/defaults")
def defaults(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    reviewer(db,user)
    cfg=settings()
    today=chile_today()
    try: valid_until=date.fromisoformat(cfg.bne_salary_verified_until)
    except ValueError: valid_until=date.min
    return {"salary":cfg.bne_minimum_salary,"salary_verified_until":valid_until,
            "salary_current":today<=valid_until,"hours":ordinary_hours(today),
            "today":today,"suggested_start":today+timedelta(days=1)}

@router.post("/verify")
def verify(user: User = Depends(administrator), db: Session = Depends(get_db)):
    client,company_id=ready(db,user)
    try:
        result, data, correlation = client.call("GET", f"/empresa-microservice/empresarios/{company_id}/resumen")
    except bne.BneError as exc:
        raise external_error(exc) from None
    if result != 200 or not isinstance(data,dict) or str(data.get("idEmpresario"))!=str(company_id):
        raise HTTPException(502,"No se pudo verificar la empresa BNE")
    return {"verified":True,"environment":"PRODUCTION","correlation_id":correlation}

def catalog_client(db,user,environment):
    reviewer(db,user)
    if environment=="TEST":
        return ready(db,user,"TEST")[0]
    row=connections.find_connection(db,user.org_id,"PRODUCTION")
    if not row:
        raise HTTPException(409,"Configura BNE antes de consultar catálogos oficiales")
    return connections.stored_client(row)

def site_defaults(db,user,req):
    return db.scalar(select(NetworkBneWorksiteDefaults).where(
        NetworkBneWorksiteDefaults.org_id==user.org_id, NetworkBneWorksiteDefaults.site_id==req.site_id))

@router.get("/requirements/{rid}/preparation")
def preparation(rid: str,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    req=scoped(db,user,rid)
    site=db.get(Worksite,req.site_id)
    saved=site_defaults(db,user,req)
    public=req.public_location.strip()
    area=(site.public_area or "").strip() if site and site.org_id==user.org_id else ""
    location=location_hint(public) if public else ((saved.location if saved else None) or location_hint(area))
    if not public and not location and area:
        location=location_hint(area)
    # A private site name is not proof of a commune; never include it in the public copy.
    hint=location_hint(site.name) if site and site.org_id==user.org_id and not location and not public and not area else None
    editorial=initial_offer(req.title[:100],req.public_summary or ("Se requiere personal para labores de "+req.specialty+"."),req.specialty,site.name) if site and site.org_id==user.org_id else None
    return {"editorial":editorial,"public_location":public or area,"location":location,"site_hint":hint,
            "location_source":"solicitud" if public else "obra guardada" if saved and saved.location else "zona pública de obra" if area else "",
            "defaults":(saved.specialties or {}).get(req.specialty_key,{}) if saved else {},
            "conditions":requirement_conditions(req),
            "revision":saved.revision if saved else 0,"can_remember":user.role=="admin"}

class WorksiteDefaultsInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    environment: Literal["TEST","PRODUCTION"]
    revision: int=Field(ge=0)
    region_id: int=Field(gt=0)
    commune_id: int=Field(gt=0)
    occupation_id: int=Field(gt=0)
    level_id: int=Field(gt=0)
    contract_id: int=Field(gt=0)
    salary: int=Field(gt=0,le=100000000)
    experience: int=Field(ge=0,le=80)

@router.put("/requirements/{rid}/worksite-defaults")
def remember_worksite(rid: str,body: WorksiteDefaultsInput,user: User=Depends(administrator),db: Session=Depends(get_db)):
    req=scoped(db,user,rid)
    req_version=req.version
    req_site=req.site_id
    req_specialty=req.specialty_key
    client=catalog_client(db,user,body.environment)
    def label(name,value,region=None):
        try: options=client.catalog(name,region)
        except bne.BneError as exc: raise connections.safe_error(exc) from None
        matches=[o["nombre"] for o in options if o.get("id")==value]
        if len(matches)!=1:
            raise HTTPException(422,"Selecciona un valor oficial para "+name)
        return matches[0]
    location={"region":label("regions",body.region_id),"commune":label("communes",body.commune_id,body.region_id)}
    values={"occupation":label("occupations",body.occupation_id),"level":label("levels",body.level_id),
            "contract":label("contracts",body.contract_id),"salary":body.salary,"experience":body.experience}
    if manual_trade(req.specialty,req.title) and managerial_level(values["level"]):
        raise HTTPException(422,"Un oficio operativo no puede guardar un nivel ejecutivo o de jefatura")
    if body.salary<settings().bne_minimum_salary:
        raise HTTPException(422,"Remuneración inferior al mínimo configurado")
    lock_org(db,user)
    if user.role!="admin":
        raise HTTPException(403,"Solo administración puede guardar valores de obra")
    req=scoped(db,user,rid)
    if (req.version,req.site_id,req.specialty_key)!=(req_version,req_site,req_specialty):
        raise HTTPException(409,"La solicitud cambió. Actualiza antes de guardar preferencias.")
    row=site_defaults(db,user,req)
    if (row.revision if row else 0)!=body.revision:
        raise HTTPException(409,"La configuración de la obra cambió. Actualiza antes de guardar.")
    if row is None:
        row=NetworkBneWorksiteDefaults(org_id=user.org_id,site_id=req.site_id,revision=0,location={},specialties={})
        db.add(row)
    profiles=dict(row.specialties or {})
    if len(profiles)>=100 and req.specialty_key not in profiles:
        raise HTTPException(409,"Límite de especialidades configuradas para esta obra")
    profiles[req.specialty_key]=values
    row.specialties=profiles
    row.location=location
    row.revision+=1
    row.updated_at=utcnow()
    row.actor_id=user.id
    event(db,user,"bne_worksite_defaults",req.site_id,None,{"specialty":req.specialty_key,"revision":row.revision},"Preferencias BNE de obra confirmadas")
    db.commit()
    return {"revision":row.revision,"location":location,"defaults":values}

@router.get("/catalog/{name}")
def catalog(name: Literal["regions","communes","occupations","levels","days","contracts","schedules","salary","reasons"],
            region: int | None = Query(None, ge=1), environment: Literal["TEST","PRODUCTION"]="PRODUCTION",
            user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    client=ready(db,user,environment)[0] if name=="reasons" else catalog_client(db,user,environment)
    try:
        return client.catalog(name,region)
    except bne.BneError as exc:
        raise connections.safe_error(exc) from None

@router.get("/requirements")
def records(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    reviewer(db,user)
    rows = db.scalars(select(NetworkBnePublication).where(NetworkBnePublication.org_id==user.org_id)
                      .order_by(NetworkBnePublication.updated_at.desc()).limit(100))
    result = []
    for row in rows:
        try: req = scoped(db,user,row.requirement_id)
        except HTTPException: continue
        result.append({"id":req.id,"title":req.title,"specialty":req.specialty,**view(row)})
    return result

@router.post("/requirements/{rid}/draft")
def draft(rid: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db,user)
    req = scoped(db,user,rid)
    if req.state != "published" or req.search_outcome:
        raise HTTPException(409, "Solicitud no activa")
    row = record(db,user,rid)
    if row is None:
        row = NetworkBnePublication(org_id=user.org_id,requirement_id=rid,actor_id=user.id,state="draft")
        db.add(row)
        event(db,user,"requirement",rid,None,{"bne_state":"draft"},"Canal BNE seleccionado")
        db.commit()
    return view(row)

class BneCopyInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    description: str = Field(min_length=10,max_length=1800)
    title: str | None = Field(default=None,min_length=3,max_length=100)
    version: int = Field(ge=0)

@router.post("/requirements/{rid}/copy-suggestion")
def copy_suggestion(rid: str,body: BneCopyInput,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if req.state!="published" or req.search_outcome or req.version!=body.version or row is None or row.state not in {"draft","rejected"}:
        raise HTTPException(409,"La solicitud o el borrador cambió. Actualiza antes de redactar.")
    site=db.get(Worksite,req.site_id)
    if not site or site.org_id!=user.org_id:
        raise HTTPException(404,"Obra no encontrada")
    try:
        if body.title is not None:
            seed=initial_offer(body.title,body.description,req.specialty,site.name)
            if seed:
                return {"title":seed["title"],"suggestion":seed["description"],"source":"automatico","title_source":"automatico","message":"Redacción preparada a partir de las labores indicadas. Revisa antes de aplicar."}
            return suggest_offer(db,title=body.title,description=body.description,site_name=site.name)
        return suggest_copy(db,description=body.description,site_name=site.name)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None

class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    draft_revision: int = Field(ge=0)
    catalog_environment: Literal["PRODUCTION"]
    search_kind: Literal["plant","direct_worksite"]
    salary_clp: int = Field(gt=0,le=100000000)
    weekly_hours: int = Field(gt=0,le=45)
    confirmed: Literal[True]
    tituloOferta: str = Field(min_length=3,max_length=100)
    descripcionOferta: str = Field(min_length=10,max_length=1800)
    idOcupacion: int = Field(gt=0)
    idNivelCargo: int = Field(gt=0)
    experienciaRequerida: int = Field(ge=0,le=80)
    fechaInicioPublicacion: date
    idDiasPublicacion: int = Field(ge=1,le=12)
    idTipoContrato: int = Field(gt=0)
    idTipoJornada: int = Field(gt=0)
    codigoRangoSalarial: str = Field(pattern=r"^S(0[1-9]|1[0-4])$")
    fechaIncorporacion: date
    idRegion: int = Field(gt=0)
    idComuna: int = Field(gt=0)
    numeroPuestos: int = Field(gt=0,le=1000)

DRAFT_FIELDS = {"tituloOferta","descripcionOferta","idOcupacion","idNivelCargo","experienciaRequerida",
                "fechaInicioPublicacion","idDiasPublicacion","idTipoContrato","idTipoJornada",
                "codigoRangoSalarial","fechaIncorporacion","idRegion","idComuna","numeroPuestos",
                "salary_clp","weekly_hours","catalog_environment","search_kind"}

class DraftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    draft_revision: int = Field(ge=0)
    fields: dict[str, str] = Field(max_length=18)

@router.put("/requirements/{rid}/draft")
def save_draft(rid: str, body: DraftInput, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    lock_org(db,user)
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or row.state not in {"draft","rejected"} or req.state!="published" or req.search_outcome:
        raise HTTPException(409,"El borrador ya no está disponible")
    if row.offer_id:
        raise HTTPException(409,"La oferta ya tiene ID confirmado; no se permite cambiar su ambiente")
    if req.version!=body.version or row.draft_revision!=body.draft_revision:
        raise HTTPException(409,"La solicitud o el borrador cambió. Recarga los datos.")
    if any(k not in DRAFT_FIELDS or len(v)>(1800 if k=="descripcionOferta" else 100) for k,v in body.fields.items()):
        raise HTTPException(422,"Campos de borrador inválidos")
    if body.fields.get("search_kind","") not in {"","plant","direct_worksite","contractor"}:
        raise HTTPException(422,"Tipo de búsqueda inválido")
    if body.fields.get("catalog_environment","TEST") not in {"TEST","PRODUCTION","NONE"}:
        raise HTTPException(422,"Ambiente de catálogo inválido")
    if has_contact(body.fields.get("tituloOferta","")+" "+body.fields.get("descripcionOferta","")):
        raise HTTPException(422,"No guardes información de contacto en el aviso público")
    row.draft_data={**body.fields}
    if row.draft_data.get("search_kind")=="direct_worksite":
        row.draft_data["search_kind"]="plant"
    row.draft_requirement_version=req.version
    row.draft_revision+=1
    row.actor_id=user.id
    row.updated_at=utcnow()
    event(db,user,"requirement",rid,None,{"bne_state":row.state,"draft_revision":row.draft_revision},"Borrador BNE guardado")
    db.commit()
    return view(row)

@router.post("/requirements/{rid}/publish")
def publish(rid: str, body: Offer, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    client,company_id=ready(db,user,body.catalog_environment)
    initial_req=scoped(db,user,rid)
    if len(body.tituloOferta.strip()) < 3 or len(body.descripcionOferta.strip()) < 10:
        raise HTTPException(422,"Revisa el título y la descripción: no pueden contener solo espacios")
    if has_contact(body.descripcionOferta+" "+body.tituloOferta):
        raise HTTPException(422,"No incluyas datos de contacto ni enlaces en la oferta BNE")
    if body.fechaIncorporacion < body.fechaInicioPublicacion:
        raise HTTPException(422,"La incorporación no puede preceder a la publicación")
    cfg = settings()
    try: verified_until = date.fromisoformat(cfg.bne_salary_verified_until)
    except ValueError: verified_until = date.min
    if max(chile_today(),body.fechaIncorporacion,body.fechaInicioPublicacion)>verified_until:
        raise HTTPException(409,"El valor del sueldo mínimo necesita actualización y verificación administrativa")
    if body.fechaInicioPublicacion < chile_today():
        raise HTTPException(422,"No se permite publicar con fecha de inicio pasada")
    if body.salary_clp < cfg.bne_minimum_salary or body.weekly_hours != ordinary_hours(body.fechaIncorporacion):
        raise HTTPException(422,"Verifica la jornada ordinaria completa y la remuneración mínima vigente")
    try: salary_options=client.catalog("salary")
    except bne.BneError as exc: raise external_error(exc) from None
    if salary_code(salary_options,body.salary_clp) != body.codigoRangoSalarial:
        raise HTTPException(422,"No se pudo verificar el tramo salarial con el catálogo vigente BNE")
    # Validate all coded inputs against the actual production catalog, not example IDs.
    for key,val,field in [
        ("occupations",body.idOcupacion,"id"),("levels",body.idNivelCargo,"id"),
        ("days",body.idDiasPublicacion,"id"),("contracts",body.idTipoContrato,"id"),
        ("schedules",body.idTipoJornada,"id"),("salary",body.codigoRangoSalarial,"codigo"),
        ("regions",body.idRegion,"id"),("communes",body.idComuna,"id")]:
        try: options = client.catalog(key,body.idRegion if key=="communes" else None)
        except bne.BneError as exc: raise external_error(exc) from None
        matching=[item for item in options if str(item.get(field)) == str(val)]
        if len(matching)!=1:
            raise HTTPException(422,f"Valor de catálogo inválido: {key}")
        if key=="levels" and manual_trade(initial_req.specialty,initial_req.title) and managerial_level(matching[0].get("nombre")):
            raise HTTPException(422,"El nivel de cargo no corresponde al oficio solicitado")
        if key=="schedules" and normalize(matching[0].get("nombre")) not in {"jornada completa","completa","tiempo completo"}:
            raise HTTPException(422,"Selecciona jornada completa según el catálogo BNE")
    lock_org(db,user)
    current_client,current_company=ready(db,user,body.catalog_environment)
    if current_company!=company_id or getattr(current_client,"cache_key",None)!=getattr(client,"cache_key",None):
        raise HTTPException(409,"La conexión de producción cambió; revisa el aviso antes de enviar.")
    req = scoped(db,user,rid)
    if body.numeroPuestos != req.workers:
        raise HTTPException(422,"Las vacantes deben coincidir con la solicitud vigente")
    if req.state != "published" or req.search_outcome or req.version != body.version:
        raise HTTPException(409,"La solicitud cambió o ya no está activa. Vuelve a cargarla.")
    row = record(db,user,rid)
    if row is None or row.state not in {"draft","rejected"}:
        raise HTTPException(409,"No hay borrador disponible o ya existe un envío. Revisa BNE antes de repetir.")
    if row.offer_id:
        raise HTTPException(409,"Ya existe una oferta confirmada; no se permite repetir el envío")
    if row.draft_revision != body.draft_revision:
        raise HTTPException(409,"Otro usuario modificó el borrador. Recarga antes de enviar.")
    # A commercial classification cannot be bypassed by changing only the publish payload.
    if (row.draft_data or {}).get("search_kind")=="contractor":
        raise HTTPException(409,"Guarda primero la clasificación de trabajador de planta si corresponde a una vacante laboral real")
    row.draft_data = {k:str(v) for k,v in body.model_dump(mode="json",exclude={"version","confirmed","draft_revision"}).items()}
    if row.draft_data.get("search_kind")=="direct_worksite":
        row.draft_data["search_kind"]="plant"
    row.draft_requirement_version = req.version
    row.draft_revision += 1
    row.http_status, row.correlation_id = None, None
    row.state, row.actor_id, row.updated_at = "sending", user.id, utcnow()
    event(db,user,"requirement",rid,None,{"bne_state":"sending"},"Envío BNE PRODUCCIÓN confirmado")
    db.commit() # Durable reservation before the external POST. Never blindly retry.
    payload = body.model_dump(mode="json",exclude={"version","confirmed","salary_clp","weekly_hours","draft_revision","catalog_environment","search_kind"})
    # BNE documents ISO-8601 timestamps with Chilean local offset for publication.
    from datetime import datetime, time
    from zoneinfo import ZoneInfo
    zone=ZoneInfo("America/Santiago")
    payload["fechaInicioPublicacion"]=datetime.combine(body.fechaInicioPublicacion,time.min,zone).isoformat()
    payload["fechaIncorporacion"]=datetime.combine(body.fechaIncorporacion,time.min,zone).isoformat()
    payload["descripcionOferta"] = body.descripcionOferta.strip() + f"\nJornada ordinaria: {body.weekly_hours} horas semanales. Remuneración bruta mensual: ${body.salary_clp} CLP."
    payload.update(idEmpresario=company_id,practicaProfesional=False,numeroInvitaciones=min(100,body.numeroPuestos*10))
    diagnostic = {}
    try:
        code,data,corr = client.call("POST",bne.O+"/ofertas/v2",payload,timeout=60)
        row.http_status,row.correlation_id = code,corr
        if code == 201 and isinstance(data,dict) and data.get("idOferta") and data.get("codigoOferta"):
            row.offer_id,row.offer_code = str(data["idOferta"]),str(data["codigoOferta"])
            row.state = "review_text" if data.get("tieneIncumplimientos") else "pending_validation"
        else: row.state = "uncertain"
    except bne.BneError as exc:
        row.http_status,row.correlation_id = exc.status,exc.correlation
        # Token-stage errors precede the offer POST; a 5xx from the offer remains ambiguous.
        row.state = "rejected" if exc.stage == "token" or exc.status in {400,401,403,422,429} else "uncertain"
        diagnostic = {"bne_error_code":exc.error_code,"bne_reason":exc.reason,"bne_stage":exc.stage or "offer"}
        if exc.status >= 500:
            connections.invalidate_catalogs(client)
    row.updated_at = utcnow()
    event(db,user,"requirement",rid,None,{"bne_state":row.state,"http_status":row.http_status,
        "correlation_id":row.correlation_id,"company_id":company_id,**diagnostic},"Resultado BNE PRODUCCIÓN")
    db.commit()
    return view(row)

# Keep the exact submitted catalog IDs, not the automatically edited frontend form.
BNE_CODED_FIELDS = (
    ("occupations", "idOcupacion", "id"), ("levels", "idNivelCargo", "id"),
    ("days", "idDiasPublicacion", "id"), ("contracts", "idTipoContrato", "id"),
    ("schedules", "idTipoJornada", "id"), ("salary", "codigoRangoSalarial", "codigo"),
    ("regions", "idRegion", "id"), ("communes", "idComuna", "id"),
)


def submitted_catalog_checks(client, draft):
    """Read-only comparison against the production catalog. No POST to offers."""
    checks = []
    for key, field, attribute in BNE_CODED_FIELDS:
        value = draft.get(field)
        item = {"field": field, "value": str(value) if value is not None else None,
                "status": "unverified", "label": None}
        if value is None or str(value).strip() == "":
            item["status"] = "missing"
        else:
            try:
                region = int(draft.get("idRegion", "")) if key == "communes" else None
                if key == "communes" and region <= 0:
                    raise ValueError("invalid region")
                options = client.catalog(key, region)
                matches = [option for option in options if str(option.get(attribute)) == str(value)]
                if len(matches) == 1:
                    item.update(status="valid", label=matches[0].get("nombre"))
                else:
                    item["status"] = "not_found" if not matches else "ambiguous"
            except (ValueError, TypeError, bne.BneError):
                # Unavailable catalog is not proof of an invalid identifier.
                pass
        checks.append(item)
    return checks


@router.get("/requirements/{rid}/publication-diagnostic")
def publication_diagnostic(rid: str, response: Response, user: User = Depends(authorized_user),
                           db: Session = Depends(get_db)):
    scoped(db, user, rid)
    row = record(db, user, rid)
    if not row or row.state not in {"uncertain", "rejected"} or offer_environment(row) != "PRODUCTION":
        raise HTTPException(409, "No hay un intento de publicación BNE pendiente de diagnóstico")
    response.headers["Cache-Control"] = "no-store"
    # Correlate strictly with the failed attempt, never another offer or organization.
    audit = None
    if row.correlation_id:
        audit = db.scalar(select(OpsChange).where(
            OpsChange.org_id == user.org_id,
            OpsChange.entity_type == "network_requirement",
            OpsChange.entity_id == rid,
            OpsChange.changes["reason"].as_string() == "Resultado BNE PRODUCCIÓN",
            OpsChange.changes["to"]["correlation_id"].as_string() == row.correlation_id,
        ).order_by(OpsChange.created_at.desc()).limit(1))
    details = (audit.changes.get("to") or {}) if audit else {}
    # Never return raw upstream response bodies, token or public advert content.
    import re
    code = details.get("bne_error_code")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", code):
        code = None
    client, company_id = ready(db, user, "PRODUCTION")
    checks = submitted_catalog_checks(client, row.draft_data or {})
    return {"http_status": row.http_status, "correlation_id": row.correlation_id,
            "audit_found": audit is not None, "error_code": code,
            "reason": details.get("bne_reason") if details.get("bne_reason") in
                ("response_size", "invalid_json", "tls", "timeout", "transport", "token_shape") else None,
            "stage": details.get("bne_stage") if details.get("bne_stage") in ("token", "offer") else None,
            "company_matches": (details.get("company_id") == company_id) if audit else None,
            "catalog_checks": checks, "publication_confirmed": False}


class RecoveryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_revision: int = Field(ge=0)
    confirmation: Literal["BNE_CONFIRMED_NOT_CREATED"]
    support_reference: str = Field(min_length=3,max_length=100,pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{2,99}$")


@router.post("/requirements/{rid}/recover")
def recover_publication(rid: str, body: RecoveryInput, user: User = Depends(administrator), db: Session = Depends(get_db)):
    """An administrator records external BNE confirmation; this endpoint never publishes."""
    lock_org(db,user)
    req = scoped(db,user,rid)
    row = record(db,user,rid)
    if (not row or row.state != "uncertain" or row.offer_id or row.offer_code
            or offer_environment(row) != "PRODUCTION" or row.draft_revision != body.draft_revision
            or req.state != "published" or req.search_outcome):
        raise HTTPException(409,"El envío cambió o no admite recuperación segura.")
    client,_ = ready(db,user,"PRODUCTION")
    connections.invalidate_catalogs(client)
    event(db,user,"requirement",rid,None,{"bne_state":"rejected","previous_http_status":row.http_status,
        "previous_correlation_id":row.correlation_id,"support_reference":body.support_reference},
        "Administrador declara confirmación externa BNE de que la oferta no fue creada")
    row.state = "rejected"
    row.draft_revision += 1
    row.actor_id = user.id
    row.updated_at = utcnow()
    db.commit()
    return view(row)


@router.get("/requirements/{rid}/candidates")
def candidates(rid: str,response: Response,page: int=Query(0,ge=0,le=10000),
               user: User = Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal():
        raise HTTPException(409,"La oferta no tiene ID confirmado")
    client,_company_id=ready(db,user,offer_environment(row))
    try:
        _,data,_=client.call("POST",f"{bne.O}/ofertas/{row.offer_id}/postulantes/busqueda?page={page}&size=20",{})
    except bne.BneError as exc: raise external_error(exc) from None
    if not isinstance(data,dict) or not isinstance(data.get("content"),list):
        raise HTTPException(502,"Respuesta BNE inválida")
    response.headers["Cache-Control"]="no-store"
    people=[]
    for item in data["content"]:
        if not isinstance(item,dict) or not isinstance(item.get("persona"),dict):
            continue
        p=item["persona"]
        people.append({"id":item.get("id"),"person_id":p.get("id"),"name":" ".join(str(p.get(k) or "") for k in ("nombre","primerApellido","segundoApellido")).strip(),
                       "phone":p.get("telefonoNotificaciones") or p.get("telefonoAlternativo"),
                       "email":p.get("email"),"fit":item.get("ajustePuesto"),
                       "bne_stage":item.get("etapaPostulacion"),"bne_rating":item.get("puntuacion"),
                       "bne_saved":item.get("guardado"),"bne_discarded":item.get("tieneDescarte"),
                       "contract_started":bool(item.get("idContrato")),
                       "employer_signature":item.get("firmaEmpleador"),
                       "worker_signature":item.get("firmaTrabajador"),
                       "contract_step":item.get("pasoContrato"),"contract_state":item.get("estadoRel")})
    for person in people:
        pid=person.get("person_id")
        if type(pid) is int and 0<pid<10**20:
            tracked=db.scalar(tracking_query((user.org_id,rid,offer_environment(row),row.offer_id,str(pid))).limit(1))
            person["local_stage"]=tracked.stage if tracked else "received"
            person["last_activity_at"]=tracked.created_at if tracked else None
    return {"rows":people,"last":bool(data.get("last")),"page":page,"total":data.get("totalElements")}

# Local stages are intentionally independent from BNE's read-only selection status.
BNE_STAGES = ("received","reviewed","shortlisted","contacted","interviewed","approved","documents","entered","discarded")
BNE_TRANSITIONS = {
    "received":{"reviewed","discarded"}, "reviewed":{"shortlisted","discarded"},
    "shortlisted":{"contacted","discarded"}, "contacted":{"interviewed","discarded"},
    "interviewed":{"approved","discarded"}, "approved":{"documents","discarded"},
    "documents":{"entered","discarded"}, "entered":set(), "discarded":{"reviewed"},
}

def tracking_scope(db,user,rid,person_id,page,*,local=False):
    scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal() or not 0<person_id<10**20:
        raise HTTPException(409,"Oferta o postulante no confirmado")
    env=offer_environment(row)
    scope=(user.org_id,rid,env,row.offer_id,str(person_id))
    # Existing local history remains available even when BNE is temporarily unavailable.
    if local and db.scalar(tracking_query(scope).limit(1)) is not None:
        return scope
    client,_=ready(db,user,env)
    try:
        _,data,_=client.call("POST",f"{bne.O}/ofertas/{row.offer_id}/postulantes/busqueda?page={page}&size=20",{})
    except bne.BneError as exc:
        raise external_error(exc) from None
    if not isinstance(data,dict) or not isinstance(data.get("content"),list):
        raise HTTPException(502,"Respuesta BNE inválida")
    if not any(isinstance(i,dict) and isinstance(i.get("persona"),dict) and i["persona"].get("id")==person_id for i in data["content"]):
        raise HTTPException(409,"La página cambió o el postulante no pertenece a esta oferta. Actualiza los candidatos.")
    return scope

def tracking_query(scope):
    org,rid,env,offer,person=scope
    return select(NetworkBneTracking).where(
        NetworkBneTracking.org_id==org,NetworkBneTracking.requirement_id==rid,
        NetworkBneTracking.environment==env,NetworkBneTracking.offer_id==offer,
        NetworkBneTracking.person_id==person).order_by(NetworkBneTracking.revision.desc())

def tracking_view(db,scope):
    rows=list(db.scalars(tracking_query(scope).limit(100)))
    return {"stage":rows[0].stage if rows else "received","revision":rows[0].revision if rows else 0,
            "history_truncated":len(rows)==100,
            "history":[{"revision":r.revision,"stage":r.stage,"note":r.note,
                        "actor":actor_name(db,r.actor_id),"at":r.created_at} for r in reversed(rows)],
            "chat_mode":"internal_only"}

class TrackingInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    revision: int=Field(ge=0)
    stage: Literal["received","reviewed","shortlisted","contacted","interviewed","approved","documents","entered","discarded"]
    note: str=Field(default="",max_length=1000)

class AutoSyncInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: bool

@router.get("/requirements/{rid}/auto-sync")
def auto_sync_status(rid: str,response: Response,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    state=db.scalar(select(NetworkBneSyncState).where(NetworkBneSyncState.org_id==user.org_id,NetworkBneSyncState.requirement_id==rid))
    response.headers["Cache-Control"]="no-store, private"
    return intake.view(state,settings().bne_auto_sync_enabled)

@router.put("/requirements/{rid}/auto-sync")
def configure_auto_sync(rid: str,body: AutoSyncInput,response: Response,user: User=Depends(administrator),db: Session=Depends(get_db)):
    lock_org(db,user)
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    state=db.scalar(select(NetworkBneSyncState).where(NetworkBneSyncState.org_id==user.org_id,NetworkBneSyncState.requirement_id==rid).with_for_update())
    if body.enabled:
        if not settings().bne_auto_sync_enabled:
            raise HTTPException(409,"Recepción autónoma deshabilitada en el servidor")
        if not intake.active(req,row):
            raise HTTPException(409,"No hay búsqueda BNE activa")
        env=offer_environment(row)
        connection=connections.find_connection(db,user.org_id,env)
        if not connection or not connection.verified_at or not encryption_ready():
            raise HTTPException(409,"Se requiere conexión BNE cifrada y verificada")
        if not state:
            state=NetworkBneSyncState(org_id=user.org_id,requirement_id=rid,environment=env,offer_id=row.offer_id,actor_id=user.id)
            db.add(state)
        if (state.environment,state.offer_id)!=(env,row.offer_id):
            raise HTTPException(409,"La oferta cambió; requiere conciliación de recepción")
        state.enabled=True;state.actor_id=user.id;state.page=0
        state.due_at=utcnow();state.status="scheduled";state.failures=0;state.lease=None
    elif state:
        state.enabled=False;state.status="paused";state.lease=None
    db.commit()
    response.headers["Cache-Control"]="no-store, private"
    return intake.view(state,settings().bne_auto_sync_enabled)

@router.post("/requirements/{rid}/sync-candidates")
def sync_candidates(rid: str,response: Response,page: int=Query(0,ge=0,le=10000),
                    user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    """One bounded, read-only upstream page per call; persist only candidate IDs."""
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal() or req.state!="published" or req.search_outcome is not None or row.state in {"deactivated","cancelled","closing","close_uncertain","rejected"}:
        raise HTTPException(409,"No existe una búsqueda BNE activa")
    env,offer=offer_environment(row),row.offer_id
    client,_=ready(db,user,env)
    try:
        _,data,_=client.call("POST",f"{bne.O}/ofertas/{offer}/postulantes/busqueda?page={page}&size=20",{})
    except bne.BneError as exc: raise external_error(exc) from None
    if not isinstance(data,dict) or not isinstance(data.get("content"),list) or len(data["content"])>20 or type(data.get("last")) is not bool:
        raise HTTPException(502,"Página de candidatos BNE inválida")
    ids=set()
    for item in data["content"]:
        if not isinstance(item,dict) or not isinstance(item.get("persona"),dict):
            raise HTTPException(502,"Candidato BNE inválido")
        pid=item["persona"].get("id")
        if type(pid) is not int or not 0<pid<10**20:
            raise HTTPException(502,"Identificador BNE inválido")
        ids.add(str(pid))
    lock_org(db,user)
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or (offer_environment(row),row.offer_id)!=(env,offer) or req.state!="published" or req.search_outcome is not None or row.state in {"deactivated","cancelled","closing","close_uncertain","rejected"}:
        raise HTTPException(409,"La búsqueda cambió durante la consulta")
    new=0
    for pid in sorted(ids):
        scope=(user.org_id,rid,env,offer,pid)
        if db.scalar(tracking_query(scope).limit(1)) is None:
            db.add(NetworkBneTracking(org_id=user.org_id,requirement_id=rid,environment=env,offer_id=offer,
                    person_id=pid,revision=1,stage="received",note="Registro inicial desde consulta BNE autorizada",actor_id=user.id))
            new+=1
    db.commit()
    response.headers["Cache-Control"]="no-store, private"
    return {"new":new,"seen":len(ids),"page":page,"last":data["last"]}

@router.get("/requirements/{rid}/candidates/{person_id}/tracking")
def candidate_tracking(rid: str,person_id: int,response: Response,page: int=Query(0,ge=0,le=10000),
                       user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scope=tracking_scope(db,user,rid,person_id,page,local=True)
    response.headers["Cache-Control"]="no-store, private"
    return tracking_view(db,scope)

@router.put("/requirements/{rid}/candidates/{person_id}/tracking")
def update_candidate_tracking(rid: str,person_id: int,body: TrackingInput,response: Response,page: int=Query(0,ge=0,le=10000),
                              user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scope=tracking_scope(db,user,rid,person_id,page,local=True)
    lock_org(db,user)
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or (offer_environment(row),row.offer_id)!=scope[2:4] or req.state in {"deleted","archived"} or req.search_outcome is not None:
        raise HTTPException(409,"La oferta cambió o el requerimiento está cerrado")
    current=db.scalar(tracking_query(scope).limit(1))
    revision=current.revision if current else 0
    stage=current.stage if current else "received"
    if body.revision!=revision:
        raise HTTPException(409,"El seguimiento cambió. Actualiza antes de guardar.")
    note=body.note.strip()
    if body.stage!=stage and body.stage not in BNE_TRANSITIONS[stage]:
        raise HTTPException(422,"Transición de etapa no permitida")
    if body.stage==stage and not note:
        raise HTTPException(422,"Escribe una nota o cambia la etapa")
    if body.stage=="approved" and body.stage!=stage and user.id!=req.created_by:
        raise HTTPException(403,"La aprobación final corresponde al autor del requerimiento de obra")
    if body.stage in {"approved","entered","discarded"} and body.stage!=stage and not note:
        raise HTTPException(422,"Registra el motivo o la evidencia de gestión")
    db.add(NetworkBneTracking(org_id=scope[0],requirement_id=rid,environment=scope[2],offer_id=scope[3],
                             person_id=scope[4],revision=revision+1,stage=body.stage,note=note,actor_id=user.id))
    db.flush()
    result=tracking_view(db,scope)
    db.commit()
    response.headers["Cache-Control"]="no-store, private"
    return result

@router.get("/requirements/{rid}/candidates/{person_id}/documents")
def candidate_documents(rid: str,person_id: int,response: Response,
                        user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal() or not 0<person_id<10**20:
        raise HTTPException(409,"Oferta o postulante no confirmado")
    client,_=ready(db,user,offer_environment(row))
    try:
        _,data,_=client.call("GET",f"{bne.O}/ofertas/{row.offer_id}/postulantes/{person_id}/documentos")
    except bne.BneError as exc:
        if exc.status==404: raise HTTPException(404,"No es postulante de esta oferta") from None
        raise external_error(exc) from None
    if not isinstance(data,list): raise HTTPException(502,"Respuesta BNE inválida")
    response.headers["Cache-Control"]="no-store, private"
    return {"rows":[{"id":d.get("id"),"type":d.get("tipoDocumento"),"name":d.get("nombre")}
                    for d in data if isinstance(d,dict)]}


DOCUMENT_FORMATS={
    "pdf":("application/pdf",b"%PDF-"),
    "doc":("application/msword",b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
    "docx":("application/vnd.openxmlformats-officedocument.wordprocessingml.document",b"PK\x03\x04"),
    "jpg":("image/jpeg",b"\xff\xd8\xff"),
}

def decode_bne_document(data,document_id,person_id):
    # The documented BNE response carries duplicated base64. Never echo raw JSON.
    if not isinstance(data,dict) or data.get("id")!=document_id or data.get("idPersona")!=person_id:
        raise HTTPException(502,"Identidad del adjunto no confirmada")
    ext=data.get("extension")
    if not isinstance(ext,str) or ext.lower().lstrip(".") not in DOCUMENT_FORMATS:
        raise HTTPException(415,"Formato de documento no admitido")
    ext=ext.lower().lstrip(".")
    encoded=data.get("archivo")
    if not isinstance(encoded,str) or len(encoded)>4*1024*1024:
        raise HTTPException(502,"Tamaño de documento inválido")
    try: content=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error): raise HTTPException(502,"Documento BNE inválido") from None
    media,magic=DOCUMENT_FORMATS[ext]
    if len(content)>3*1024*1024 or not content.startswith(magic):
        raise HTTPException(502,"El contenido no coincide con el documento informado")
    return content,media,ext

@router.get("/requirements/{rid}/candidates/{person_id}/documents/{document_id}")
def download_candidate_document(rid: str,person_id: int,document_id: int,
                                user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal() or not 0<person_id<10**20 or not 0<document_id<10**20:
        raise HTTPException(409,"Oferta o adjunto no confirmado")
    client,_=ready(db,user,offer_environment(row))
    try:
        _,data,_=client.call("GET",f"{bne.O}/ofertas/{row.offer_id}/postulantes/{person_id}/documentos/{document_id}")
    except bne.BneError as exc:
        if exc.status==404: raise HTTPException(404,"Documento no encontrado") from None
        raise external_error(exc) from None
    content,media,ext=decode_bne_document(data,document_id,person_id)
    return Response(content,media_type=media,headers={"Content-Disposition":f"attachment; filename=bne-documento-{document_id}.{ext}",
                    "Cache-Control":"no-store, private","X-Content-Type-Options":"nosniff"})

@router.get("/requirements/{rid}/tracking-summary")
def tracking_summary(rid: str,response: Response,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id:
        raise HTTPException(409,"Oferta BNE sin confirmar")
    filters=(NetworkBneTracking.org_id==user.org_id,NetworkBneTracking.requirement_id==rid,
             NetworkBneTracking.environment==offer_environment(row),NetworkBneTracking.offer_id==row.offer_id)
    latest=select(NetworkBneTracking.person_id.label("person"),func.max(NetworkBneTracking.revision).label("rev")).where(*filters).group_by(NetworkBneTracking.person_id).subquery()
    records=db.scalars(select(NetworkBneTracking).join(latest,(NetworkBneTracking.person_id==latest.c.person)&(NetworkBneTracking.revision==latest.c.rev)).where(*filters))
    counts={stage:0 for stage in BNE_STAGES}
    stale24=stale48=0
    now=utcnow()
    if now.tzinfo is None: now=now.replace(tzinfo=timezone.utc)
    for item in records:
        counts[item.stage]+=1
        at=item.created_at
        if at.tzinfo is None: at=at.replace(tzinfo=timezone.utc)
        if item.stage not in {"entered","discarded"}:
            hours=(now-at).total_seconds()/3600
            stale24+=int(24<=hours<48)
            stale48+=int(hours>=48)
    response.headers["Cache-Control"]="no-store, private"
    return {"counts":counts,"tracked":sum(counts.values()),"required":req.workers,
            "reported_entries":counts["entered"],"stale24":stale24,"stale48":stale48}

@router.get("/requirements/{rid}/candidates/{person_id}/cv")
def cv(rid: str,person_id: int,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal() or person_id<=0:
        raise HTTPException(409,"No hay una oferta BNE confirmada")
    client,_company_id=ready(db,user,offer_environment(row))
    try:
        _,content,_=client.call("GET",f"{bne.O}/ofertas/{row.offer_id}/postulantes/{person_id}/cv-bne",binary=True)
    except bne.BneError as exc:
        if exc.status==404:
            raise HTTPException(404,"No es postulante de esta oferta") from None
        raise external_error(exc) from None
    return Response(content,media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=cv-bne.pdf",
                    "Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

class RetireInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    reason_id: int=Field(gt=0)
    confirmed: Literal[True]

@router.post("/requirements/{rid}/deactivate")
def deactivate(rid: str,body: RetireInput,user: User=Depends(authorized_user),db: Session=Depends(get_db)):
    scoped(db,user,rid)
    initial=record(db,user,rid)
    if not initial or not initial.offer_id:
        raise HTTPException(409,"No hay oferta BNE confirmada")
    environment=offer_environment(initial)
    client,company_id=ready(db,user,environment)
    try: reasons=client.catalog("reasons")
    except bne.BneError as exc: raise external_error(exc) from None
    if not any(item.get("id")==body.reason_id for item in reasons):
        raise HTTPException(422,"Motivo de desactivación inválido")
    lock_org(db,user)
    req=scoped(db,user,rid)
    row=record(db,user,rid)
    if not row or not row.offer_id or not row.offer_id.isascii() or not row.offer_id.isdecimal():
        raise HTTPException(409,"No hay oferta BNE confirmada")
    current_client,current_company=ready(db,user,environment)
    if offer_environment(row)!=environment or current_company!=company_id or getattr(current_client,"cache_key",None)!=getattr(client,"cache_key",None):
        raise HTTPException(409,"La conexión o el ambiente de la oferta cambió")
    if row.state=="deactivated":
        return view(row)
    if row.state not in {"pending_validation","review_text","close_uncertain","close_rejected"}:
        raise HTTPException(409,"La oferta no está disponible para desactivación")
    row.state="closing"
    row.actor_id=user.id
    row.updated_at=utcnow()
    db.commit()
    try:
        code,_,corr=client.call("PATCH",f"{bne.O}/ofertas/{row.offer_id}/activar",
                           {"idTipoOferta":0,"activada":"0","idMotivoDesactivacion":body.reason_id})
        row.http_status,row.correlation_id=code,corr
        row.state="deactivated" if code==204 else "close_uncertain"
    except bne.BneError as exc:
        row.http_status,row.correlation_id=exc.status,exc.correlation
        row.state="close_rejected" if exc.status in {400,401,403,422,429} else "close_uncertain"
    row.updated_at=utcnow()
    event(db,user,"requirement",req.id,None,{"bne_state":row.state},"Retiro BNE "+environment)
    db.commit()
    return view(row)
