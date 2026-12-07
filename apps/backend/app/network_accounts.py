"""Single-use invitations and account scopes. Tokens are never stored in plaintext."""

import hashlib
import json
import logging
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .account_permissions import OPERATIONAL_ROLES, ROLE_PERMISSIONS, effective_permissions, validate_permissions
from .config import settings
from .login_guard import LoginGuard
from .shared_rate import require_shared
from .db import get_db
from .models import User, utcnow
from .network_models import NetworkMember, NetworkMembership, NetworkToken
from .network_schemas import (
    AccountEdit,
    AccountInput,
    AccountStatus,
    ForgotPassword,
    NetworkProfile,
    SetPassword,
)
from .network_service import (
    actor_name,
    assigned_sites,
    event,
    lock_org,
    member_for,
    require_site,
)
from .ops_models import Worksite
from .platform_models import UserPreferences
from .security import administrator, authorized_user, hash_password

router = APIRouter(prefix="/api/v1", tags=["Cuentas Red de Obras"])
attempts = LoginGuard(max_keys=5000)


def throttle(request, label, db=None, identity=None):
    # Same bounded, synchronized admission control as login, isolated by purpose.
    remote = request.client.host if request.client else "unknown"
    if db is not None:
        dimensions = [(label + "-ip", remote, 40)]
        if identity:
            dimensions.append((label + "-identity", identity, 12))
        require_shared(db, dimensions)
    if attempts.reserve(f"{remote}:{label}") is None:
        raise HTTPException(429, "Demasiados intentos. Intenta más tarde",
                            headers={"Retry-After": "600"})


def revoke_sessions(db, user):
    member = member_for(db, user)
    member.session_version += 1


def revoke_links(db, target):
    for old in db.scalars(
        select(NetworkToken)
        .where(NetworkToken.user_id == target.id, NetworkToken.used_at.is_(None))
        .with_for_update()
    ):
        old.used_at = utcnow()


def issue_token(db, target, purpose):
    revoke_links(db, target)
    raw = secrets.token_urlsafe(48)
    expiry = utcnow() + timedelta(hours=48 if purpose == "invite" else 1)
    db.add(
        NetworkToken(
            user_id=target.id,
            digest=hashlib.sha256(raw.encode()).hexdigest(),
            purpose=purpose,
            expires_at=expiry,
        )
    )
    return {"activation_path": "/#establecer-clave=" + raw, "expires_at": expiry}


def deliver_link(email, path):
    cfg = settings()
    if not cfg.smtp_host or not cfg.smtp_from or not cfg.public_url:
        return False
    message = EmailMessage()
    message["Subject"] = "GALANT POST · Establece tu contraseña"
    message["From"], message["To"] = cfg.smtp_from, email
    message.set_content(
        "Abre este enlace de un solo uso para establecer tu contraseña:\n\n"
        + cfg.public_url.rstrip("/")
        + path
        + "\n\nSi no lo solicitaste, ignora este mensaje."
    )
    try:
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if cfg.smtp_user:
                smtp.login(cfg.smtp_user, cfg.smtp_password)
            smtp.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logging.getLogger(__name__).warning(
            "No se pudo entregar el enlace de acceso por SMTP"
        )
        return False


def account_view(db, target):
    member = db.get(NetworkMember, target.id)
    account = {
        "id": target.id,
        "email": target.email,
        "name": actor_name(db, target.id),
        "title": member.title if member else "",
        "role": target.role,
        "enabled": target.enabled,
        "site_ids": sorted(assigned_sites(db, target)),
        "can_award": target.role == "resident" and bool(member and member.can_award),
        "can_review_network": target.role == "resident" and bool(member and member.can_review_network),
        "permissions": effective_permissions(target.role, member),
    }
    account["revision"] = hashlib.sha256(json.dumps(account, sort_keys=True).encode()).hexdigest()
    return account


def managed_account(db, actor, target_id):
    target = db.scalar(
        select(User)
        .where(User.id == target_id, User.org_id == actor.org_id)
        .with_for_update()
    )
    if target is None:
        raise HTTPException(404, "Cuenta no encontrada")
    return target


def check_revision(before, expected):
    if expected is not None and before["revision"] != expected:
        raise HTTPException(409, "La cuenta cambió mientras la editabas. Vuelve a abrirla para revisar los datos actualizados")


def protect_admin(db, actor, target, role, enabled):
    if role == "admin" and enabled:
        return
    if target.id == actor.id:
        raise HTTPException(409, "No puedes dar de baja ni cambiar el rol de tu propia cuenta")
    if target.role == "admin" and target.enabled:
        count = db.scalar(select(func.count(User.id)).where(
            User.org_id == actor.org_id, User.enabled.is_(True), User.role == "admin"
        ))
        if count <= 1:
            raise HTTPException(409, "Debe quedar al menos un administrador activo")


def finish_account_edit(db, actor, target, before):
    after = account_view(db, target)
    access_fields = ("role", "enabled", "site_ids", "can_award", "can_review_network", "permissions", "email")
    if any(before[key] != after[key] for key in access_fields):
        revoke_sessions(db, target)
        revoke_links(db, target)
    if before != after:
        event(db, actor, "account", target.id, before, after)
    return after


def assign(db, actor, target, body):
    if body.permissions is not None:
        validate_permissions(body.role, body.permissions)
    if body.can_award and body.role != "resident":
        raise HTTPException(422, "La autorización de adjudicaciones se configura para residentes")
    for site_id in body.site_ids:
        require_site(db, actor, site_id)
    existing = set(db.scalars(
        select(NetworkMembership.site_id).where(NetworkMembership.user_id == target.id)
    ))
    desired = set(body.site_ids)
    added, removed = desired - existing, existing - desired
    if removed:
        db.execute(delete(NetworkMembership).where(
            NetworkMembership.user_id == target.id,
            NetworkMembership.site_id.in_(removed),
        ))
    db.add_all([
        NetworkMembership(user_id=target.id, site_id=site_id, assigned_by=actor.id)
        for site_id in added
    ])
    member = member_for(db, target)
    member.name, member.title, member.can_award = (
        body.name, body.title, body.can_award if body.role == "resident" else False
    )
    if body.role != "resident":
        member.can_review_network = False
    elif body.can_review_network is not None:
        member.can_review_network = body.can_review_network
    if body.permissions is not None:
        member.permissions = sorted(body.permissions)
    elif target.role != body.role and member.permissions is not None:
        member.permissions = effective_permissions(body.role, member)
    preferences = db.get(UserPreferences, target.id)
    if preferences is None:
        preferences = UserPreferences(user_id=target.id, values={})
        db.add(preferences)
    preferences.values = {**(preferences.values or {}), "name": body.name}
    target.role, target.enabled = body.role, body.enabled


@router.get("/network/profile")
def profile(user: User = Depends(authorized_user), db: Session = Depends(get_db)):
    pref = db.get(UserPreferences, user.id)
    return {
        **account_view(db, user),
        "notifications": (pref.values or {}).get("notifications", True)
        if pref
        else True,
    }


@router.put("/network/profile")
def edit_profile(
    body: NetworkProfile,
    user: User = Depends(authorized_user),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    member = member_for(db, user)
    before = {"name": member.name, "title": member.title}
    member.name, member.title = body.name, body.title
    pref = db.get(UserPreferences, user.id)
    if pref is None:
        pref = UserPreferences(user_id=user.id, values={})
        db.add(pref)
    pref.values = {
        **(pref.values or {}),
        "name": body.name,
        "notifications": body.notifications,
    }
    event(db, user, "profile", user.id, before, body.model_dump())
    db.commit()
    return profile(user, db)


@router.get("/network/users/options")
def account_options(user: User = Depends(administrator), db: Session = Depends(get_db)):
    sites = db.scalars(select(Worksite).where(Worksite.org_id == user.org_id).order_by(Worksite.name))
    return {
        "sites": [{"id": site.id, "name": site.name} for site in sites],
        "permissions": {
            role: [{"id": key, "label": label, "description": description}
                   for key, (label, description) in permissions.items()]
            for role, permissions in ROLE_PERMISSIONS.items()
        },
    }


@router.get("/network/users")
def accounts(user: User = Depends(administrator), db: Session = Depends(get_db)):
    return [
        account_view(db, row)
        for row in db.scalars(
            select(User).where(User.org_id == user.org_id).order_by(User.email)
        )
    ]


@router.post("/network/users", status_code=201)
def invite(
    body: AccountInput,
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    if db.scalar(
        select(User.id).where(func.lower(User.email) == str(body.email).lower())
    ):
        raise HTTPException(409, "Ya existe una cuenta con ese correo")
    target = User(
        org_id=user.org_id,
        email=str(body.email),
        role=body.role,
        password_hash=hash_password(secrets.token_urlsafe(48)),
        enabled=body.enabled,
    )
    db.add(target)
    try:
        db.flush()
        assign(db, user, target, body)
        link = issue_token(db, target, "invite")
        event(db, user, "account", target.id, None, account_view(db, target))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ya existe una cuenta con ese correo") from None
    delivered = deliver_link(target.email, link["activation_path"])
    return {"user": account_view(db, target), **link, "email_delivered": delivered}


@router.patch("/network/users/{target_id}")
def edit_account(
    target_id: str,
    body: AccountEdit,
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    target = managed_account(db, user, target_id)
    before = account_view(db, target)
    check_revision(before, body.expected_revision)
    protect_admin(db, user, target, body.role, body.enabled)
    email = str(body.email).lower() if body.email is not None else target.email
    if email != target.email:
        if target.id == user.id:
            raise HTTPException(409, "Otro administrador debe cambiar tu correo")
        if db.scalar(select(User.id).where(func.lower(User.email) == email, User.id != target.id)):
            raise HTTPException(409, "Ya existe una cuenta con ese correo")
        target.email = email
        target.password_hash = hash_password(secrets.token_urlsafe(48))
    try:
        assign(db, user, target, body)
        after = finish_account_edit(db, user, target, before)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ya existe una cuenta con ese correo") from None
    return after


@router.patch("/network/users/{target_id}/status")
def change_account_status(
    target_id: str,
    body: AccountStatus,
    user: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    lock_org(db, user)
    target = managed_account(db, user, target_id)
    before = account_view(db, target)
    check_revision(before, body.expected_revision)
    protect_admin(db, user, target, target.role, body.enabled)
    if body.enabled and not target.enabled:
        if target.role not in ROLE_PERMISSIONS:
            raise HTTPException(422, "Edita la cuenta y selecciona un rol vigente antes de reactivarla")
        if target.role in OPERATIONAL_ROLES and not before["site_ids"]:
            raise HTTPException(422, "Asigna al menos una obra antes de reactivar la cuenta")
    target.enabled = body.enabled
    after = finish_account_edit(db, user, target, before)
    db.commit()
    return after


@router.post("/network/users/{target_id}/access-link")
def access_link(
    target_id: str, user: User = Depends(administrator), db: Session = Depends(get_db)
):
    lock_org(db, user)
    target = db.scalar(
        select(User).where(User.id == target_id, User.org_id == user.org_id)
    )
    if target is None or not target.enabled or target.role not in ROLE_PERMISSIONS:
        raise HTTPException(404, "Cuenta activa con rol vigente no encontrada")
    link = issue_token(db, target, "reset")
    event(db, user, "account_access", target.id, None, {"reset_link_issued": True})
    db.commit()
    return {
        **link,
        "email_delivered": deliver_link(target.email, link["activation_path"]),
    }


@router.post("/auth/forgot-password")
def forgot(body: ForgotPassword, request: Request, db: Session = Depends(get_db)):
    throttle(request, "forgot", db, str(body.email).lower())
    target = db.scalar(
        select(User).where(
            User.email == str(body.email).lower(), User.enabled.is_(True)
        )
    )
    cfg = settings()
    if target and cfg.smtp_host and cfg.public_url and cfg.smtp_from:
        lock_org(db, target)
        db.refresh(target)
        if target.enabled and target.email == str(body.email).lower():
            link = issue_token(db, target, "reset")
            db.commit()
            deliver_link(target.email, link["activation_path"])
    return {
        "message": "Si la cuenta existe y el correo está configurado, recibirás un enlace. También puedes pedirlo a tu administrador."
    }


@router.post("/auth/network-password")
def set_password(body: SetPassword, request: Request, db: Session = Depends(get_db)):
    throttle(request, "password", db)
    digest = hashlib.sha256(body.token.encode()).hexdigest()
    token = db.scalar(select(NetworkToken).where(NetworkToken.digest == digest))
    if token is None:
        raise HTTPException(400, "Enlace inválido o caducado")
    target = db.get(User, token.user_id)
    lock_org(db, target)
    db.refresh(token, with_for_update=True)
    db.refresh(target)
    expiry = (
        token.expires_at.replace(tzinfo=utcnow().tzinfo)
        if token.expires_at.tzinfo is None
        else token.expires_at
    )
    if token.used_at or expiry < utcnow() or not target.enabled:
        raise HTTPException(400, "Enlace inválido o caducado")
    target.password_hash = hash_password(body.password)
    token.used_at = utcnow()
    revoke_sessions(db, target)
    event(db, target, "password", target.id, None, {"password_established": True})
    db.commit()
    return {"ok": True}
