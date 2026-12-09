"""BNE integration manual v1.1, TEST only. No secrets or candidate data in logs."""
from __future__ import annotations
import json
import time
import threading
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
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
    def __init__(self, status, correlation=None):
        self.status, self.correlation = status, correlation
        super().__init__(f"BNE HTTP {status}")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

_opener = build_opener(ProxyHandler({}), NoRedirect())
_lock = threading.RLock()
_token = ""
_expires = 0.0
_next = 0.0
_cache = {}

def configured(org_id):
    cfg = settings()
    return bool(cfg.bne_enabled and cfg.bne_org_id == org_id and cfg.bne_company_id > 0
                and cfg.bne_consumer_key and cfg.bne_consumer_secret)

def _request(method, path, body=None, bearer="", timeout=30):
    global _next
    correlation = str(uuid4())
    headers = {"Accept":"application/json", "X-Correlation-Id":correlation}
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
    try:
        with _opener.open(Request(BASE + path, data=data, headers=headers, method=method), timeout=timeout) as res:
            raw = res.read(10 * 1024 * 1024 + 1)
            if len(raw) > 10 * 1024 * 1024:
                raise BneError(502, correlation)
            return res.status, json.loads(raw) if raw else None, correlation
    except HTTPError as exc:
        if exc.code == 429:
            try: delay = max(1, int(exc.headers.get("Retry-After", "1")))
            except ValueError: delay = 60
            _next = max(_next, time.monotonic() + delay)
        raise BneError(exc.code, correlation) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise BneError(502, correlation) from None

def _get_token(force=False):
    global _token, _expires
    cfg = settings()
    if force or not _token or time.monotonic() >= _expires:
        _, result, correlation = _request("POST", TOKEN, {"consumerKey":cfg.bne_consumer_key,
                                                           "consumerSecret":cfg.bne_consumer_secret})
        if not isinstance(result, dict) or not isinstance(result.get("access_token"), str) or not result["access_token"]:
            raise BneError(502, correlation)
        _token = result["access_token"]
        _expires = time.monotonic() + 1740
    return _token

def call(method, path, body=None, timeout=30):
    with _lock:
        # Do not block workers for a long Retry-After. Caller may retry later.
        if _next - time.monotonic() > 1:
            raise BneError(429)
        try:
            return _request(method, path, body, _get_token(), timeout)
        except BneError as exc:
            if exc.status != 401:
                raise
            return _request(method, path, body, _get_token(True), timeout)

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
                 for item in data if isinstance(item, dict) and item.get("id") is not None]
        _cache[path] = (time.monotonic()+86400, clean)
        return clean
