"""Encrypted web configuration. Production is restricted to identity verification."""
from collections import OrderedDict
import time
import re
from sqlalchemy import select
from fastapi import HTTPException
from . import network_bne as bne
from .ai_gateway import encrypt_key, decrypt_key, encryption_ready, AIServiceError
from .network_models import NetworkBneConnection, NetworkBnePublication
from .network_service import lock_org, event
from .models import utcnow

_tokens = OrderedDict()
_catalogs = OrderedDict()

def find_connection(db, org_id, environment):
    return db.scalar(select(NetworkBneConnection).where(
        NetworkBneConnection.org_id==org_id, NetworkBneConnection.environment==environment))

def normalize_rut(value):
    rut=value.replace(".","").replace(" ","").upper()
    if not re.fullmatch(r"[0-9]{7,8}-[0-9K]",rut):
        raise HTTPException(422,"RUT de empresa inválido")
    return rut

def safe_error(exc):
    if exc.waf:
        return HTTPException(502,"BNE bloqueó la solicitud en su firewall (HTTP 403 HTML). Contacta soporte BNE con la IP del servidor y la correlación "+str(exc.correlation or "no disponible"))
    messages={400:"Solicitud BNE inválida",401:"Credenciales no válidas para este ambiente",
              403:"BNE rechazó el acceso: revisa permisos, ambiente o firewall",
              404:"Empresa no encontrada o sin permiso",429:"Límite BNE alcanzado; vuelve a intentar más tarde"}
    return HTTPException(429 if exc.status==429 else 502,
                         messages.get(exc.status,"No se pudo completar la conexión BNE")+f" (HTTP {exc.status})")

def bounded_put(cache,key,value,limit):
    cache[key]=value
    cache.move_to_end(key)
    while len(cache)>limit:
        cache.popitem(last=False)

class Client:
    def __init__(self, environment, key, secret, cache_key=None):
        self.environment=environment
        self.key=key
        self.secret=secret
        self.cache_key=cache_key
        self.token=None
        self.expires=0

    def get_token(self, force=False):
        now=time.monotonic()
        cached=_tokens.get(self.cache_key) if self.cache_key else None
        if not force and cached and cached[0]>now:
            return cached[1]
        if not force and self.token and self.expires>now:
            return self.token
        bne.reserve_token_attempt()
        _,result,corr=bne._request("POST",bne.TOKEN,{"consumerKey":self.key,"consumerSecret":self.secret},environment=self.environment)
        if not isinstance(result,dict) or not isinstance(result.get("access_token"),str) or not result["access_token"]:
            raise bne.BneError(502,corr)
        self.token=result["access_token"]
        self.expires=time.monotonic()+1740
        if self.cache_key:
            bounded_put(_tokens,self.cache_key,(self.expires,self.token),32)
        return self.token

    def call(self,method,path,body=None,timeout=30,binary=False):
        with bne._lock:
            if bne._next-time.monotonic()>1:
                raise bne.BneError(429)
            token=self.get_token()
            try:
                return bne._request(method,path,body,token,timeout,binary,self.environment)
            except bne.BneError as exc:
                if exc.status!=401:
                    raise
                return bne._request(method,path,body,self.get_token(True),timeout,binary,self.environment)

    def catalog(self,name,region=None):
        path=(f"/localizacion-maestra-microservice/regiones/{region}/comunas"
              if name=="communes" and type(region) is int and region>0 else bne.CATALOGS.get(name))
        if not path or self.environment!="TEST":
            raise bne.BneError(400)
        key=(self.cache_key,path)
        with bne._lock:
            cached=_catalogs.get(key) if self.cache_key else None
            if cached and cached[0]>time.monotonic():
                return cached[1]
            code,data,corr=self.call("GET",path)
            if code!=200 or not isinstance(data,list):
                raise bne.BneError(502,corr)
            clean=[{"id":item["id"],"codigo":item.get("codigo"),"nombre":item["nombre"]}
                   for item in data if isinstance(item,dict) and type(item.get("id")) is int
                   and isinstance(item.get("nombre"),str) and len(item["nombre"])<=256]
            if self.cache_key:
                bounded_put(_catalogs,key,(time.monotonic()+86400,clean),256)
            return clean

def identity(client,rut):
    rut=normalize_rut(rut)
    _,data,corr=client.call("GET","/empresa-microservice/empresarios/busqueda-rut?rut="+rut)
    if not isinstance(data,dict) or type(data.get("idEmpresario")) is not int or not 0<data["idEmpresario"]<=2147483647:
        raise bne.BneError(502,corr)
    company_id=data["idEmpresario"]
    _,summary,corr=client.call("GET",f"/empresa-microservice/empresarios/{company_id}/resumen")
    if not isinstance(summary,dict) or str(summary.get("idEmpresario"))!=str(company_id):
        raise bne.BneError(502,corr)
    for item in (data,summary):
        if not isinstance(item.get("rut"),str) or item["rut"].replace(".","").replace(" ","").upper()!=rut:
            raise bne.BneError(502,corr)
    name=data.get("razonSocial") or summary.get("nombreComercial")
    if not isinstance(name,str) or not name.strip():
        raise bne.BneError(502,corr)
    return company_id,rut,name.strip()[:200]

def public_view(row):
    return {"environment":row.environment,"company_id":row.company_id,"rut":row.rut,
            "company_name":row.company_name,"revision":row.revision,"verified_at":row.verified_at,
            "publication_allowed":row.environment=="TEST","configured":True}

def stored_client(row, cached=True):
    try:
        return Client(row.environment,decrypt_key(row.encrypted_key),decrypt_key(row.encrypted_secret),
                      (row.org_id,row.id,row.environment,row.revision) if cached else None)
    except AIServiceError:
        raise HTTPException(503,"No se pueden leer las credenciales cifradas") from None

def test_ready(db,org_id):
    row=find_connection(db,org_id,"TEST")
    if row:
        if not encryption_ready():
            raise HTTPException(503,"Cifrado de credenciales no disponible")
        return stored_client(row),row.company_id
    if bne.configured(org_id):
        from .config import settings
        return bne,settings().bne_company_id
    raise HTTPException(409,"Configura una conexión TEST antes de enviar ofertas de prueba")

def save_connection(db,user,body):
    if not encryption_ready():
        raise HTTPException(503,"El cifrado del servidor no está disponible")
    rut=normalize_rut(body.rut)
    key=body.consumer_key.get_secret_value().strip()
    secret=body.consumer_secret.get_secret_value().strip()
    if not key or not secret:
        raise HTTPException(422,"Completa ambas credenciales")
    try:
        company_id,rut,name=identity(Client(body.environment,key,secret),rut)
        encrypted_key=encrypt_key(key)
        encrypted_secret=encrypt_key(secret)
    except bne.BneError as exc:
        raise safe_error(exc) from None
    except AIServiceError:
        raise HTTPException(422,"No se pudieron cifrar las credenciales") from None
    lock_org(db,user)
    if user.role!="admin":
        raise HTTPException(403,"Solo el administrador puede configurar BNE")
    row=find_connection(db,user.org_id,body.environment)
    if (row.revision if row else 0)!=body.revision:
        raise HTTPException(409,"La conexión cambió. Actualiza antes de guardar.")
    if row and row.company_id!=company_id:
        raise HTTPException(409,"No se permite sustituir la empresa de una conexión existente.")
    if body.environment=="TEST":
        from .config import settings
        if bne.configured(user.org_id) and settings().bne_company_id!=company_id:
            raise HTTPException(409,"La empresa TEST debe coincidir con la configuración histórica.")
        if not row and not bne.configured(user.org_id):
            historical=db.scalar(select(NetworkBnePublication.id).where(
                NetworkBnePublication.org_id==user.org_id,
                NetworkBnePublication.state.not_in(["draft","cancelled"])).limit(1))
            if historical:
                raise HTTPException(409,"Existe historial TEST sin configuración original; requiere conciliación.")
    if not row:
        row=NetworkBneConnection(org_id=user.org_id,environment=body.environment,revision=0)
        db.add(row)
    row.company_id=company_id
    row.rut=rut
    row.company_name=name
    row.encrypted_key=encrypted_key
    row.encrypted_secret=encrypted_secret
    row.revision+=1
    row.verified_at=utcnow()
    row.actor_id=user.id
    db.flush()
    event(db,user,"bne_connection",row.id,None,{"environment":row.environment,"company_id":row.company_id,"revision":row.revision},"Credenciales BNE verificadas y guardadas")
    db.commit()
    return public_view(row)
