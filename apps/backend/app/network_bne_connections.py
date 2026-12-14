"""Encrypted web configuration. Separate production identity and scoped offer operations."""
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
    stages={"token":"Autenticación","lookup":"Búsqueda por RUT","summary":"Resumen de empresa"}
    reasons={"response_size":"Respuesta supera el límite de tamaño", "invalid_json":"BNE no devolvió JSON válido",
             "tls":"Fallo de certificado TLS", "timeout":"Tiempo de espera agotado", "transport":"Fallo de red del contenedor",
             "token_shape":"Respuesta sin token válido", "lookup_shape":"Respuesta de búsqueda sin identificador válido",
             "summary_shape":"Resumen de empresa no válido", "identity_mismatch":"Los datos de identidad no coinciden",
             "rut_missing":"BNE no devolvió RUT verificable", "name_missing":"BNE no devolvió nombre de empresa"}
    context=" · "+stages.get(exc.stage,"Conexión")
    if exc.correlation:
        context+=" · referencia "+str(exc.correlation)
    if exc.reason in reasons:
        return HTTPException(502,reasons[exc.reason]+context)
    if exc.waf:
        return HTTPException(502,"BNE bloqueó la solicitud en su firewall (HTTP 403 HTML). Contacta soporte BNE con la IP del servidor y la correlación "+str(exc.correlation or "no disponible"))
    messages={400:"Solicitud BNE inválida",401:"Credenciales no válidas para este ambiente",
              403:"BNE rechazó el acceso: revisa permisos, ambiente o firewall",
              404:"Empresa no encontrada o sin permiso",429:"Límite BNE alcanzado; vuelve a intentar más tarde"}
    return HTTPException(429 if exc.status==429 else 502,
                         messages.get(exc.status,"No se pudo completar la conexión BNE")+f" (HTTP {exc.status})"+context)

def bounded_put(cache,key,value,limit):
    cache[key]=value
    cache.move_to_end(key)
    while len(cache)>limit:
        cache.popitem(last=False)

class Client:
    def __init__(self, environment, key, secret, cache_key=None, production_operations=False):
        self.environment=environment
        self.key=key
        self.secret=secret
        self.cache_key=cache_key
        self.production_operations=production_operations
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
        try:
            _,result,corr=bne._request("POST",bne.TOKEN,{"consumerKey":self.key,"consumerSecret":self.secret},environment=self.environment)
        except bne.BneError as exc:
            exc.stage="token"
            raise
        if not isinstance(result,dict) or not isinstance(result.get("access_token"),str) or not result["access_token"]:
            raise bne.BneError(502,corr,reason="token_shape",stage="token")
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
                if self.production_operations:
                    return bne._request(method,path,body,token,timeout,binary,self.environment,production_operations=True)
                return bne._request(method,path,body,token,timeout,binary,self.environment)
            except bne.BneError as exc:
                if exc.status!=401 or (self.production_operations and method!="GET"):
                    raise
                if self.production_operations:
                    return bne._request(method,path,body,self.get_token(True),timeout,binary,self.environment,production_operations=True)
                return bne._request(method,path,body,self.get_token(True),timeout,binary,self.environment)

    def catalog(self,name,region=None):
        path=(f"/localizacion-maestra-microservice/regiones/{region}/comunas"
              if name=="communes" and type(region) is int and region>0 else bne.CATALOGS.get(name))
        if not path or (self.environment!="TEST" and name=="reasons" and not self.production_operations):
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

def invalidate_catalogs(client):
    """Drop only the affected credential/environment cache after an ambiguous 5xx."""
    cache_key = getattr(client, "cache_key", None)
    if cache_key is None:
        return
    with bne._lock:
        for key in list(_catalogs):
            if key[0] == cache_key:
                _catalogs.pop(key, None)


def company_id_value(value):
    # The API may serialize an integer as a decimal string. Reject bool, floats and signs.
    if type(value) is int:
        number=value
    elif isinstance(value,str) and re.fullmatch(r"[0-9]{1,10}",value.strip()):
        number=int(value.strip())
    else:
        return None
    return number if 0<number<=2147483647 else None

def response_rut(value):
    if not isinstance(value,str):
        return None
    clean=value.replace(".","").replace(" ","").replace("-","").upper()
    if not re.fullmatch(r"[0-9]{7,8}[0-9K]",clean):
        return None
    return clean[:-1]+"-"+clean[-1]

def identity_read(client,path,stage):
    try:
        code,data,corr=client.call("GET",path)
    except bne.BneError as exc:
        if not exc.stage:
            exc.stage=stage
        raise
    if code!=200 or not isinstance(data,dict):
        raise bne.BneError(502,corr,reason=stage+"_shape",stage=stage)
    return data,corr

def identity(client,rut):
    rut=normalize_rut(rut)
    data,corr=identity_read(client,"/empresa-microservice/empresarios/busqueda-rut?rut="+rut,"lookup")
    company_id=company_id_value(data.get("idEmpresario"))
    if not company_id:
        raise bne.BneError(502,corr,reason="lookup_shape",stage="lookup")
    # The authenticated RUT lookup is authoritative for the returned ID; the summary
    # is a second independent permission check. Missing redundant fields are allowed
    # only when the other response explicitly verifies the requested RUT.
    summary,summary_corr=identity_read(client,f"/empresa-microservice/empresarios/{company_id}/resumen","summary")
    for field in ("idEmpresario","id"):
        if summary.get(field) is not None and company_id_value(summary[field])!=company_id:
            raise bne.BneError(502,summary_corr,reason="identity_mismatch",stage="summary")
    rut_confirmed=False
    for item,stage,ref in ((data,"lookup",corr),(summary,"summary",summary_corr)):
        if item.get("rut") is not None:
            if response_rut(item["rut"])!=rut:
                raise bne.BneError(502,ref,reason="identity_mismatch",stage=stage)
            rut_confirmed=True
    if not rut_confirmed:
        raise bne.BneError(502,summary_corr,reason="rut_missing",stage="summary")
    name=data.get("razonSocial") or data.get("nombreComercial") or summary.get("nombreComercial") or summary.get("razonSocial")
    if not isinstance(name,str) or not name.strip():
        raise bne.BneError(502,summary_corr,reason="name_missing",stage="summary")
    return company_id,rut,name.strip()[:200]


def public_view(row):
    return {"environment":row.environment,"company_id":row.company_id,"rut":row.rut,
            "company_name":row.company_name,"revision":row.revision,"verified_at":row.verified_at,
            "publication_allowed":bool(row.environment=="PRODUCTION" and row.verified_at and encryption_ready()),"configured":True}

def stored_client(row, cached=True, production_operations=False):
    try:
        return Client(row.environment,decrypt_key(row.encrypted_key),decrypt_key(row.encrypted_secret),
                      (row.org_id,row.id,row.environment,row.revision) if cached else None,production_operations=production_operations)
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

def production_ready(db,org_id):
    row=find_connection(db,org_id,"PRODUCTION")
    if not row or not row.verified_at:
        raise HTTPException(409,"Vincula y verifica las credenciales de producción BNE")
    if not encryption_ready():
        raise HTTPException(503,"Cifrado de credenciales no disponible")
    return stored_client(row,production_operations=True),row.company_id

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
