"""Publication through GALANT's private, organization-scoped browser worker."""
from __future__ import annotations

import json
import re
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request as WorkerRequest, build_opener

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .config import settings
from .db import get_db
from .models import User
from .network_service import can_review_network, requirement_for
from .security import administrator, authorized_user

router = APIRouter(prefix="/api/v1/network/chiletrabajos", tags=["Chiletrabajos"])


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = build_opener(ProxyHandler({}), NoRedirect())


def configuration(user):
    config = settings()
    if not config.chiletrabajos_org_id or user.org_id != config.chiletrabajos_org_id:
        return None
    address = urlsplit(config.chiletrabajos_worker_url)
    if (address.scheme not in {"http", "https"} or not address.hostname or address.username
            or address.password or address.path not in {"", "/"} or address.query or address.fragment
            or len(config.chiletrabajos_worker_token) < 32):
        return None
    return config


def worker(user, path, data=None, timeout=8):
    config = configuration(user)
    if not config:
        raise HTTPException(409, "Chiletrabajos no está conectado al servidor de esta organización.")
    req = WorkerRequest(
        config.chiletrabajos_worker_url.rstrip("/") + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Authorization": "Bearer " + config.chiletrabajos_worker_token,
                 "Content-Type": "application/json"},
    )
    try:
        with opener.open(req, timeout=timeout) as response:
            result = json.loads(response.read(2_500_000))
        if not isinstance(result, dict):
            raise ValueError("Invalid response")
        return result
    except HTTPError as error:
        if error.code == 409:
            raise HTTPException(409, "El navegador de Chiletrabajos está ocupado.") from None
        raise HTTPException(502, "El navegador de Chiletrabajos no pudo completar la operación.") from None
    except (TimeoutError, URLError, ValueError):
        raise HTTPException(502, "Sin respuesta del navegador de Chiletrabajos. Consulta el estado antes de repetir.") from None


def scoped(db, user, rid=None):
    if not can_review_network(db, user):
        raise HTTPException(403, "Sin permiso de gestión de avisos.")
    if rid is not None:
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,100}", rid):
            raise HTTPException(404, "Solicitud no encontrada.")
        return requirement_for(db, user, rid, detail=True)
    return None


@router.get("/connection")
def connection(response: Response, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    scoped(db, user)
    if not configuration(user):
        return {"state": "unconfigured"}
    return {"state": worker(user, "/status").get("state", "not_connected")}


@router.post("/login/{action}")
def login(action: Literal["open", "frame"], response: Response, user: User = Depends(administrator)):
    response.headers["Cache-Control"] = "no-store"
    return worker(user, "/login/" + action, {}, timeout=24)


@router.post("/login-input")
async def login_input(request: Request, response: Response, user: User = Depends(administrator)):
    response.headers["Cache-Control"] = "no-store"
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 2048:
            raise HTTPException(400, "Entrada de conexión inválida.")
    try:
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        kind = body.get("kind")
        if kind == "text" and isinstance(body.get("text"), str) and 1 <= len(body["text"]) <= 256:
            data = {"kind": "text", "text": body["text"]}
        elif kind == "key" and body.get("key") in ["Tab", "Enter", "Backspace", "Escape"]:
            data = {"kind": "key", "key": body["key"]}
        elif kind == "click" and type(body.get("x")) is int and type(body.get("y")) is int and 0 <= body["x"] < 1200 and 0 <= body["y"] < 900:
            data = {"kind": "click", "x": body["x"], "y": body["y"]}
        else:
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(400, "Entrada de conexión inválida.") from None
    return await run_in_threadpool(worker, user, "/login/input", data)


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    version: int = Field(ge=0)
    confirmed: Literal[True]
    titulo: str = Field(min_length=3, max_length=160)
    empresa: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    ubicacion: str = Field(min_length=2, max_length=100)
    categoria: str = Field(min_length=2, max_length=100)
    vacantes: int = Field(ge=1, le=9999)
    tipo_trabajo: Literal["Full-time", "Part-time", "Part-time & Full-time"]
    confidencial: Literal["Si", "No"]
    descripcion: str = Field(min_length=12, max_length=6000)


@router.get("/requirements/{rid}")
def publication_state(rid: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    scoped(db, user, rid)
    if not configuration(user):
        return {"state": "unconfigured"}
    return worker(user, "/record?id=" + rid)


@router.post("/requirements/{rid}/publish")
def publish(rid: str, body: Offer, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    row = scoped(db, user, rid)
    if row.version != body.version or row.state != "published" or row.search_outcome:
        raise HTTPException(409, "La solicitud cambió o ya no está abierta. Recarga antes de publicar.")
    if len(body.descripcion.split()) < 3 or re.search(
        r"\b(prueba|fictici[ao]s?)\b", " ".join((body.titulo, body.empresa, body.descripcion)), re.I
    ) or body.email.lower().endswith((".invalid", ".test")):
        raise HTTPException(422, "Ingresa una vacante real con una descripción de sus funciones.")
    payload = body.model_dump(exclude={"version", "confirmed"})
    payload.update(pais="Chile", vacantes=str(body.vacantes), ocultar_email="Si")
    return worker(user, "/publish", {"id": rid, "offer": payload}, timeout=85)


@router.post("/requirements/{rid}/verify")
def verify_publication(rid: str, user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    scoped(db, user, rid)
    return worker(user, "/verify", {"id": rid}, timeout=24)
