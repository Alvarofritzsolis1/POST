"""BNE integration manual v1.1. Offer operations scoped to authorized environment; no secret or candidate data in logs."""
from __future__ import annotations
import json
import time
import threading
from http.client import HTTPSConnection, HTTPException as TransportError
import ssl
import re
from uuid import uuid4
from .config import settings

BASE = "https://test.api.bne.cl"
TOKEN = "/login-microservice/login/api/token"
O = "/oferta-microservice"
CATALOGS = {
    "regions": "/localizacion-maestra-microservice/regiones",
    "occupations": "/casacion-maestra-microservice/ocupaciones",
    "levels": "/oferta-maestra-microservice/cargos",
    "days": "/oferta-maestra-microservice/dias-publicacion",
    "contracts": O + "/ofertas/relaciones-contractuales?esPracticaProfesional=false",
    "schedules": "/casacion-maestra-microservice/tipos-jornada",
    "salary": "/oferta-maestra-microservice/rangos-salariales-oferta",
    "reasons": "/oferta-maestra-microservice/motivos-desactivacion-oferta",
}
class BneError(Exception):
    def __init__(self, status, correlation=None, waf=False, reason=None, stage=None, error_code=None):
        self.status, self.correlation, self.waf = status, correlation, waf
        self.reason, self.stage = reason, stage
        self.error_code = error_code
        super().__init__(f"BNE HTTP {status}")

_tls = ssl.create_default_context()
_tls.minimum_version = ssl.TLSVersion.TLSv1_2
_lock = threading.RLock()
_token = ""
_expires = 0.0
_next = 0.0
_cache = {}
_token_attempts = []

def configured(org_id):
    cfg = settings()
    return bool(cfg.bne_enabled and cfg.bne_org_id == org_id and cfg.bne_company_id > 0
                and cfg.bne_consumer_key and cfg.bne_consumer_secret)

def _request(method, path, body=None, bearer="", timeout=30, binary=False, environment="TEST", production_operations=False):
    global _next
    correlation = str(uuid4())
    if not path.startswith("/") or path.startswith("//") or any(c in path for c in ("\r","\n","#")):
        raise BneError(400, correlation)
    headers = {"Accept":"application/pdf" if binary else "application/json", "X-Correlation-Id":correlation}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if len(data) > 131072:
            raise BneError(422, correlation)
        headers["Content-Type"] = "application/json"
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    # A conservative single-process budget. Deployment must share a budget if scaled.
    time.sleep(max(0, _next - time.monotonic()))
    _next = time.monotonic() + 0.4
    if environment == "PRODUCTION":
        lookup = re.fullmatch(r"/empresa-microservice/empresarios/busqueda-rut\?rut=[0-9]{7,8}-[0-9K]", path)
        summary = re.fullmatch(r"/empresa-microservice/empresarios/[0-9]{1,10}/resumen", path)
        catalog_read = path in {value for key,value in CATALOGS.items() if key!="reasons"} or re.fullmatch(r"/localizacion-maestra-microservice/regiones/[0-9]{1,10}/comunas",path)
        offer_operation = production_operations and ((method=="POST" and (path==O+"/ofertas/v2" or re.fullmatch(re.escape(O)+r"/ofertas/[0-9]{1,20}/postulantes/busqueda\?page=[0-9]{1,5}&size=20",path))) or (method=="GET" and (path==CATALOGS["reasons"] or re.fullmatch(re.escape(O)+r"/ofertas/[0-9]{1,20}/postulantes/[0-9]{1,20}/(?:cv-bne|documentos(?:/[0-9]{1,20})?)",path))) or (method=="PATCH" and re.fullmatch(re.escape(O)+r"/ofertas/[0-9]{1,20}/activar",path)))
        if not ((method == "POST" and path == TOKEN) or (method == "GET" and (lookup or summary or catalog_read)) or offer_operation):
            raise BneError(403, correlation)
        conn = HTTPSConnection("api.bne.cl", timeout=timeout, context=_tls)
    elif environment == "TEST":
        conn = HTTPSConnection("test.api.bne.cl", timeout=timeout, context=_tls)
    else:
        raise BneError(400, correlation)
    try:
        conn.request(method, path, body=data, headers=headers)
        res = conn.getresponse()
        # Keep the upstream reference, if valid; otherwise retain our sent UUID.
        getheader = getattr(res, "getheader", lambda key, default=None: default)
        response_correlation = getheader("X-Correlation-Id", "")
        if isinstance(response_correlation, str) and re.fullmatch(r"[A-Za-z0-9-]{1,100}", response_correlation):
            correlation = response_correlation
        if res.status == 429:
            try: delay=max(1,int(res.getheader("Retry-After","1")))
            except ValueError: delay=60
            _next=max(_next,time.monotonic()+delay)
        if not 200<=res.status<300:
            # The manual defines errorCode/message; never persist arbitrary message or raw body.
            # Preserve HTTP status even if the diagnostic body is malformed or unreadable.
            error_code = None
            content_type = getheader("Content-Type", "") or ""
            if "json" in content_type.lower():
                try:
                    error_raw = res.read(16385)
                    error_data = json.loads(error_raw) if len(error_raw) <= 16384 else None
                    candidate = error_data.get("errorCode") if isinstance(error_data, dict) else None
                    if isinstance(candidate, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", candidate):
                        error_code = candidate
                except (ValueError, UnicodeError, OSError, TransportError):
                    pass
            raise BneError(res.status, correlation, waf=res.status==403 and "text/html" in content_type.lower(), error_code=error_code)
        raw=res.read(10*1024*1024+1)
        if len(raw)>10*1024*1024:
            raise BneError(502,correlation,reason="response_size")
        if binary:
            if res.status!=200 or res.getheader("Content-Type","").split(";")[0].strip()!="application/pdf" or not raw.startswith(b"%PDF-"):
                raise BneError(502,correlation)
            return res.status,raw,correlation
        try:
            return res.status,json.loads(raw) if raw else None,correlation
        except (ValueError,UnicodeError):
            raise BneError(502,correlation,reason="invalid_json") from None
    except ssl.SSLError:
        raise BneError(502,correlation,reason="tls") from None
    except TimeoutError:
        raise BneError(502,correlation,reason="timeout") from None
    except (TransportError,OSError,ValueError):
        raise BneError(502,correlation,reason="transport") from None
    finally:
        conn.close()


def reserve_token_attempt():
    now=time.monotonic()
    _token_attempts[:]=[t for t in _token_attempts if now-t<60]
    if len(_token_attempts)>=5:
        raise BneError(429)
    _token_attempts.append(now)


def _get_token(force=False):
    global _token, _expires
    cfg = settings()
    if force or not _token or time.monotonic() >= _expires:
        reserve_token_attempt()
        _, result, correlation = _request("POST", TOKEN, {"consumerKey":cfg.bne_consumer_key,
                                                           "consumerSecret":cfg.bne_consumer_secret})
        if not isinstance(result, dict) or not isinstance(result.get("access_token"), str) or not result["access_token"]:
            raise BneError(502, correlation)
        _token = result["access_token"]
        _expires = time.monotonic() + 1740
    return _token

def call(method, path, body=None, timeout=30, binary=False):
    with _lock:
        # Do not block workers for a long Retry-After. Caller may retry later.
        if _next - time.monotonic() > 1:
            raise BneError(429)
        try:
            return _request(method, path, body, _get_token(), timeout, binary)
        except BneError as exc:
            if exc.status != 401:
                raise
            return _request(method, path, body, _get_token(True), timeout, binary)

def catalog(name, region=None):
    path = (f"/localizacion-maestra-microservice/regiones/{region}/comunas"
            if name == "communes" and isinstance(region, int) and region > 0 else CATALOGS.get(name))
    if not path:
        raise BneError(400)
    with _lock:
        entry = _cache.get(path)
        if entry and time.monotonic() < entry[0]:
            return entry[1]
        status, data, correlation = call("GET", path)
        if status != 200 or not isinstance(data, list):
            raise BneError(502, correlation)
        clean = [{"id": item.get("id"), "codigo": item.get("codigo"), "nombre": item.get("nombre")}
                 for item in data if isinstance(item, dict) and type(item.get("id")) is int and isinstance(item.get("nombre"),str) and len(item["nombre"])<=256]
        _cache[path] = (time.monotonic()+86400, clean)
        return clean
