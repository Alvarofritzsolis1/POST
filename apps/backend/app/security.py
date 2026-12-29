import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from .account_permissions import ROLE_PERMISSIONS, effective_permissions, request_permission
from .config import settings
from .db import get_db
from .models import User

hasher = PasswordHasher()
SESSION = "galant_post_session"
CSRF = "galant_post_csrf"


def hash_password(value: str) -> str:
    if len(value) < 6:
        raise ValueError("La contraseña requiere al menos 6 caracteres")
    return hasher.hash(value)


def verify_password(value: str, digest: str) -> bool:
    try:
        return hasher.verify(digest, value)
    except Exception:
        return False


def new_session(user: User, db: Session | None = None) -> tuple[str, str]:
    secret = settings().app_secret
    if len(secret) < 48 or secret == "INSECURE_LOCAL_ONLY":
        raise RuntimeError("Configurar APP_SECRET fuerte antes de iniciar sesión")
    jti = secrets.token_hex(24)
    now = datetime.now(timezone.utc)
    from .network_models import NetworkMember
    member = db.get(NetworkMember, user.id) if db is not None else None
    data = {"sub": user.id, "org": user.org_id, "jti": jti,
            "ver": member.session_version if member else 0,
            "iat": now, "exp": now + timedelta(hours=settings().session_hours)}
    token = jwt.encode(data, secret, algorithm="HS256")
    csrf = hmac.new(secret.encode(), jti.encode(), hashlib.sha256).hexdigest()
    return token, csrf


def authorized_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get(SESSION)
    if not raw:
        raise HTTPException(401, "Inicia sesión")
    try:
        secret = settings().app_secret
        if len(secret) < 48 or secret == "INSECURE_LOCAL_ONLY":
            raise HTTPException(503, "Autenticación temporalmente no disponible")
        payload = jwt.decode(
            raw, secret, algorithms=["HS256"],
            options={"require": ["sub", "org", "jti", "iat", "exp"]},
        )
        if (any(not isinstance(payload[key], str) or not payload[key] or len(payload[key]) > 128
                for key in ("sub", "org", "jti"))
                or type(payload.get("ver", 0)) is not int or payload.get("ver", 0) < 0):
            raise HTTPException(401, "Sesión inválida")
        user = db.get(User, payload["sub"])
    except (jwt.PyJWTError, KeyError):
        raise HTTPException(401, "Sesión inválida") from None
    if not user or not user.enabled or payload.get("org") != user.org_id:
        raise HTTPException(401, "Sesión no autorizada")
    from .network_models import NetworkMember
    member = db.get(NetworkMember, user.id)
    if payload.get("ver", 0) != (member.session_version if member else 0):
        raise HTTPException(401, "La sesión fue revocada. Inicia sesión nuevamente")
    db.info["network_auth"] = (user.id, payload.get("ver", 0))
    if user.role not in ROLE_PERMISSIONS:
        raise HTTPException(403, "Perfil anterior: un administrador debe asignarte un perfil vigente")
    if user.role == "doc_reviewer":
        # Restrict reviewers to the explicitly-scoped document review API.
        path = request.url.path
        # Solo recursos de revisión. No abrir rutas generales de JAVIERA
        # ni expedientes operativos a este perfil.
        reviewer_read = (
            (request.method in {"GET", "HEAD"} and path.startswith("/api/v1/ine/")) or
            (request.method == "GET" and path == "/api/v1/javiera/studio/catalog")
        )
        if not (reviewer_read or
                path in {"/api/v1/auth/me", "/api/v1/auth/logout"}):
            raise HTTPException(403, "El revisor solo puede acceder a la revisión documental")
    if user.role == "ine_supervisor" and not (request.url.path.startswith("/api/v1/ine/") or
            request.url.path in {"/api/v1/auth/me", "/api/v1/auth/logout"}):
        raise HTTPException(403, "Supervisor INE: acceso limitado al módulo INE")
    if user.role == "resident" and not ((request.method in {"GET", "HEAD"} and request.url.path.startswith("/api/v1/ine/")) or
            request.url.path.startswith("/api/v1/network/") or
            request.url.path in {"/api/v1/auth/me", "/api/v1/auth/logout"}):
        raise HTTPException(403, "El residente solo tiene acceso a Red de Obras")
    if user.role == "administrative":
        path = request.url.path
        allowed = ((request.method in {"GET", "HEAD"} and path.startswith("/api/v1/ine/")) or
                   path.startswith("/api/v1/attendance/") or
                   path.startswith("/api/v1/attendance-v81/") or
                   path in {"/api/v1/ops/sites", "/api/v1/network/profile",
                            "/api/v1/labor/contract-alerts",
                            "/api/v1/auth/me", "/api/v1/auth/logout"} or
                   (request.method == "PATCH" and
                    path.startswith("/api/v1/labor/workers/") and path.endswith("/code")) or
                   (request.method == "POST" and path in {
                       "/api/v1/labor/workers", "/api/v1/labor/contracts",
                   }))
        if not allowed:
            raise HTTPException(403, "El administrativo solo tiene acceso a Control de Asistencia")
    permission = request_permission(user.role, request.url.path, request.method)
    # This role is isolated: only explicitly mapped JAVIERA paths or session endpoints.
    # Existing authorization behavior for all other roles is unchanged.
    if user.role == "preventionist" and permission is not None:
        grants = effective_permissions(user.role, member)
        if "javiera_view" not in grants or permission not in grants:
            raise HTTPException(403, "La cuenta no tiene permiso para esta acción de JAVIERA")
    if permission is not None and permission not in effective_permissions(user.role, member):
        raise HTTPException(403, "Esta cuenta no tiene permiso para realizar esta acción")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        expected = hmac.new(settings().app_secret.encode(), payload["jti"].encode(), hashlib.sha256).hexdigest()
        header = request.headers.get("X-CSRF-Token", "")
        cookie = request.cookies.get(CSRF, "")
        if not (header and hmac.compare_digest(header, expected) and hmac.compare_digest(cookie, expected)):
            raise HTTPException(403, "Token CSRF inválido")
    return user


def editor(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin"}:
        raise HTTPException(403, "Sin permiso de escritura")
    return user


def document_reviewer(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin", "doc_reviewer"}:
        raise HTTPException(403, "Sin permiso de revisión documental")
    return user


def attendance_editor(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin", "administrative"}:
        raise HTTPException(403, "Sin permiso para registrar asistencia")
    return user


def contract_entry_editor(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin", "administrative"}:
        raise HTTPException(403, "Sin permiso para registrar contratos laborales")
    return user


def attendance_reviewer(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin"}:
        raise HTTPException(403, "Sin permiso para revisar asistencia")
    return user


def document_uploader(user: User = Depends(authorized_user)) -> User:
    if user.role not in {"admin"}:
        raise HTTPException(403, "Sin permiso para cargar documentos")
    return user


def administrator(user: User = Depends(authorized_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Solo el administrador puede realizar esta acción")
    return user


def javiera_access(user: User = Depends(authorized_user)) -> User:
    # Used only by explicitly scoped JAVIERA endpoints, not by administrative APIs.
    if user.role not in {"admin", "preventionist"}:
        raise HTTPException(403, "Sin permiso para JAVIERA")
    return user


def javiera_catalog_reader(user: User = Depends(authorized_user)) -> User:
    if user.role == "doc_reviewer":
        return user
    return javiera_access(user)
