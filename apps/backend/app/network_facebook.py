"""Cola de difusión a una página de Facebook. No admite grupos ni expone tokens."""
from __future__ import annotations

import json
import logging
import re
import signal
import time
import threading
from datetime import date, timedelta
from uuid import uuid4
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import utcnow
from .network_models import NetworkFacebookPost, NetworkFacebookManual, NetworkRequirement
from .network_posters import verified_poster_path

log = logging.getLogger("galant.facebook")
stopping = False


OPEN_STATES = ("pending", "sending", "uncertain")


def requirement_posts(req: NetworkRequirement):
    return select(NetworkFacebookPost).where(
        NetworkFacebookPost.org_id == req.org_id,
        NetworkFacebookPost.requirement_id == req.id,
    )


def has_open_post(db: Session, req: NetworkRequirement) -> bool:
    return db.scalar(requirement_posts(req).where(
        NetworkFacebookPost.state.in_(OPEN_STATES),
    ).order_by(NetworkFacebookPost.id).limit(1).with_for_update()) is not None


def registration_eligible(req: NetworkRequirement, post: NetworkFacebookPost | None, cfg) -> bool:
    if req.state != "published" or not re.fullmatch(r"[0-9]{5,30}", cfg.facebook_page_id or ""):
        return False
    if cfg.facebook_org_id and cfg.facebook_org_id != req.org_id:
        return False
    return post is None or (
        post.state in ("failed", "uncertain") and post.action == "publish"
        and not post.post_id and post.page_id == cfg.facebook_page_id
    )


def registration_post_id(url: str, page_id: str) -> str | None:
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.netloc.lower() not in {"www.facebook.com", "facebook.com", "m.facebook.com"}:
        return None
    path = parsed.path.rstrip("/")
    match = re.fullmatch(r"/([0-9]+)(?:_|/posts/)([0-9]{5,30})", path)
    if match and match[1] == page_id:
        return f"{page_id}_{match[2]}"
    if path in {"/permalink.php", "/story.php"}:
        query = parse_qs(parsed.query)
        posts = query.get("story_fbid", [])
        if query.get("id") == [page_id] and len(posts) == 1 and re.fullmatch(r"[0-9]{5,30}", posts[0]):
            return f"{page_id}_{posts[0]}"
    return None


def confirmed_post_page(db: Session, req: NetworkRequirement) -> str | None:
    return db.scalar(requirement_posts(req).with_only_columns(NetworkFacebookPost.page_id).where(
        NetworkFacebookPost.post_id.is_not(None),
        NetworkFacebookPost.state != "registered",
    ).order_by(NetworkFacebookPost.updated_at.desc(), NetworkFacebookPost.id).limit(1))


def enqueue(db: Session, req: NetworkRequirement, *, force=False, text_only=False) -> NetworkFacebookPost | None:
    """Anexa trabajo a la misma transacción del requerimiento; sin publicar aún."""
    cfg = settings()
    if not cfg.facebook_autopublish_enabled or not re.fullmatch(r"[0-9]{5,30}", cfg.facebook_page_id or ""):
        return None
    row = db.scalar(requirement_posts(req).where(
        NetworkFacebookPost.page_id == cfg.facebook_page_id,
    ).with_for_update())
    if row is None:
        if req.state != "published" or not req.publish_to_facebook:
            return None
        # La configuración puede cambiar de página. Conserva el único aviso ya iniciado.
        if db.scalar(requirement_posts(req).where(
            (NetworkFacebookPost.post_id.is_not(None)) | NetworkFacebookPost.state.in_(OPEN_STATES),
        ).limit(1).with_for_update()):
            return None
        row = NetworkFacebookPost(
            org_id=req.org_id, requirement_id=req.id, page_id=cfg.facebook_page_id,
            target_version=req.version, action="publish", state="pending",
        )
        db.add(row)
        return row
    if row.state in ("uncertain", "registered") or (force and row.state in ("pending", "sending", "published")):
        return row
    if row.target_version == req.version and not force:
        return row
    if not force or row.state != "failed":
        row.target_version = req.version
        should_publish = req.state == "published" and req.publish_to_facebook
        if should_publish:
            row.action = ("update_text" if text_only else "update") if row.post_id else "publish"
        else:
            row.action = "delete" if row.post_id else "cancel"
    if row.state != "sending":
        row.state = "pending" if row.action != "cancel" else "cancelled"
    row.last_error = None
    row.updated_at = utcnow()
    return row


def status_view(db: Session, req: NetworkRequirement) -> dict:
    cfg = settings()
    posts = requirement_posts(req)
    if cfg.facebook_page_id:
        posts = posts.order_by((NetworkFacebookPost.page_id == cfg.facebook_page_id).desc())
    row = db.scalar(posts.order_by(NetworkFacebookPost.updated_at.desc(), NetworkFacebookPost.id).limit(1))
    return {
        "enabled": cfg.facebook_autopublish_enabled,
        "selected": req.publish_to_facebook,
        "can_prepare": req.state == "published" and not req.publish_to_facebook and not req.search_outcome and row is None,
        "can_register": registration_eligible(req, row, cfg),
        "state": row.state if row else ("disabled" if not cfg.facebook_autopublish_enabled else ("not_selected" if not req.publish_to_facebook else "not_queued")),
        "post_url": "https://www.facebook.com/" + row.post_id if row and row.post_id and re.fullmatch(r"[0-9]+_[0-9]+", row.post_id) else None,
        "error": row.last_error if row else None,
    }


def public_caption(specialty: str, location: str, summary: str, start: date | None) -> str:
    lines = [
        "¡Buscamos contratistas de " + specialty.strip().lower() + "!",
        "",
        summary.strip(),
        "",
        "📍 Sector: " + location,
        "📅 Inicio estimado: " + start.strftime("%d/%m/%Y") if start else "",
        "",
        "¿Realizas estos trabajos? Escríbenos por mensaje privado.",
        "Convocatoria sujeta a evaluación y adjudicación.",
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:3900]


def public_message(db: Session, req: NetworkRequirement) -> str:
    return public_caption(req.specialty, req.public_location, req.public_summary,
                          None if req.start_date_pending else req.start_date)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("Meta intentó redirigir una petición autenticada")


_NO_REDIRECT = build_opener(_NoRedirect)


def graph_request(method: str, path: str, token: str, message: str | None = None) -> dict:
    if not re.fullmatch(r"/[0-9_]+(?:/feed)?", path):
        raise ValueError("Ruta de Graph API no permitida")
    if method not in {"POST", "GET", "DELETE"}:
        raise ValueError("Método no permitido")
    # Campos de verificación acotados; no permite URLs externas o arbitrarias.
    endpoint = path + ("?fields=id,name" if method == "GET" else "")
    req = Request(
        "https://graph.facebook.com/v27.0" + endpoint,
        method=method,
        data=urlencode({"message": message}).encode() if message is not None else None,
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "application/x-www-form-urlencoded"},
    )
    with _NO_REDIRECT.open(req, timeout=15) as response:
        value = json.loads(response.read(16384).decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Respuesta inesperada de Meta")
    return value


def graph_photo_post(page_id: str, token: str, message: str, path: str, org_id: str) -> dict:
    """Post the exact reviewed JPEG, never just an HTML mockup.

    Graph API /photos supports binary source. A transport timeout is uncertain:
    the queue must NOT retry and accidentally duplicate the photo.
    """
    if not re.fullmatch(r"[0-9]{5,30}", page_id):
        raise ValueError("Página de Facebook inválida")
    source = verified_poster_path(path, org_id).read_bytes()
    boundary = "galant-" + uuid4().hex
    prefix = (
        "--" + boundary + "\r\n"
        'Content-Disposition: form-data; name="caption"\r\n\r\n'
        + message + "\r\n"
        "--" + boundary + "\r\n"
        'Content-Disposition: form-data; name="source"; filename="convocatoria.jpg"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode("utf-8")
    payload = prefix + source + ("\r\n--" + boundary + "--\r\n").encode()
    request = Request(
        "https://graph.facebook.com/v27.0/" + page_id + "/photos",
        method="POST",
        data=payload,
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "multipart/form-data; boundary=" + boundary},
    )
    with _NO_REDIRECT.open(request, timeout=30) as response:
        result = json.loads(response.read(16384).decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Respuesta inesperada de Meta")
    return result


def meta_http_error(exc: HTTPError) -> str:
    """Explain Meta failures using only structured, non-secret diagnostic codes.

    Never persist Meta's raw error.message: it can include request parameters.
    The Graph API's numeric code/subcode and sanitized trace are sufficient
    for an administrator to identify the next corrective step.
    """
    hints = {
        4: "Meta está limitando solicitudes; revisa cuotas antes de reintentar.",
        10: "La aplicación no tiene autorización para esta acción.",
        17: "Meta está limitando solicitudes; inténtalo más tarde.",
        32: "Meta está limitando solicitudes; inténtalo más tarde.",
        100: "Revisa el ID de página y los campos del anuncio.",
        102: "Token inválido o vencido. Genera un token de página nuevo.",
        190: "Token inválido o vencido. Genera un token de página nuevo.",
        200: "Faltan permisos para publicar. Revisa pages_manage_posts, pages_read_engagement, pages_show_list y CREATE_CONTENT.",
        283: "Faltan permisos de la aplicación o de la página.",
        368: "Meta restringió temporalmente esta acción en la página.",
        492: "La cuenta vinculada no tiene el rol necesario en la página.",
        506: "Meta detectó una publicación duplicada. Comprueba primero el muro de Facebook.",
        613: "Se alcanzó un límite de solicitudes de Meta.",
    }
    error_code = None
    error_subcode = None
    trace = None
    try:
        payload = json.loads(exc.read(8192).decode("utf-8"))
        details = payload.get("error", {}) if isinstance(payload, dict) else {}
        if isinstance(details, dict):
            if type(details.get("code")) is int and 0 < details["code"] < 1000000:
                error_code = details["code"]
            if type(details.get("error_subcode")) is int and 0 < details["error_subcode"] < 1000000:
                error_subcode = details["error_subcode"]
            identifier = details.get("fbtrace_id")
            if isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", identifier):
                trace = identifier
    except (OSError, UnicodeError, ValueError, TypeError):
        pass
    code_part = (" · código Meta " + str(error_code)) if error_code is not None else ""
    if error_subcode is not None:
        code_part += " / subcódigo " + str(error_subcode)
    hint = hints.get(error_code, "Comprueba el ID de página, la autorización y los permisos en Meta.")
    if trace:
        code_part += " · referencia " + trace
    return "Meta rechazó la solicitud (HTTP " + str(exc.code) + code_part + "). " + hint


def process_next(session_factory=SessionLocal) -> bool:
    cfg = settings()
    if not (cfg.facebook_autopublish_enabled and cfg.facebook_page_id and cfg.facebook_page_token):
        return False
    with session_factory.begin() as db:
        # Un proceso puede terminar después de enviar a Meta y antes de guardar su respuesta.
        now = utcnow()
        db.execute(update(NetworkFacebookPost).where(
            NetworkFacebookPost.page_id == cfg.facebook_page_id,
            NetworkFacebookPost.state == "sending",
            NetworkFacebookPost.updated_at < now - timedelta(minutes=5),
        ).values(state="uncertain", updated_at=now,
                 last_error="El envío quedó interrumpido. Revisa Facebook antes de volver a publicar."))
        row = db.scalar(select(NetworkFacebookPost).where(
            NetworkFacebookPost.page_id == cfg.facebook_page_id,
            NetworkFacebookPost.state == "pending",
        ).order_by(NetworkFacebookPost.created_at, NetworkFacebookPost.id).with_for_update(skip_locked=True))
        if row is None:
            return False
        req = db.get(NetworkRequirement, row.requirement_id)
        if req is None:
            row.state = "failed"
            row.last_error = "El requerimiento ya no existe."
            return True
        if req.state != "published" or not req.publish_to_facebook:
            row.action = "delete" if row.post_id else "cancel"
        if row.action == "cancel":
            row.state = "cancelled"
            return True
        if row.action == "publish" and (not req.poster_path or not req.public_location):
            row.state = "failed"
            row.last_error = "Falta imagen aprobada o sector aproximado; no se publicó nada."
            return True
        if row.action == "publish":
            try:
                verified_poster_path(req.poster_path, req.org_id)
            except (FileNotFoundError, ValueError):
                row.state = "failed"
                row.last_error = "La imagen aprobada ya no está disponible. Revisa el aviso."
                return True
        if row.action == "update" and req.poster_path:
            row.state = "failed"
            row.last_error = "La foto publicada no se reemplaza automáticamente. Revisar y volver a publicar con autorización."
            return True
        action, post_id, job_id, revision = row.action, row.post_id, row.id, row.target_version
        poster_path, poster_org = req.poster_path, req.org_id
        if action in ("update", "update_text", "delete") and not post_id:
            row.state = "uncertain"
            row.last_error = "Falta el ID remoto; revisión manual requerida."
            return True
        message = public_message(db, req) if action != "delete" else None
        row.state = "sending"
        row.attempts += 1
        row.updated_at = utcnow()

    outcome_id, error, uncertain = None, None, False
    # Solo texto determinístico aprobado: la IA no debe inventar marcas, fechas,
    # beneficios, ubicaciones exactas ni reutilizar el título interno de la obra.
    try:
        if action == "publish":
            response = graph_photo_post(cfg.facebook_page_id, cfg.facebook_page_token,
                                        message, poster_path, poster_org)
            remote_id = response.get("post_id")
            if isinstance(remote_id, str) and re.fullmatch(r"[0-9]+_[0-9]+", remote_id):
                outcome_id = remote_id
            else:
                error, uncertain = "Meta no confirmó el ID del post con foto; revisar antes de reintentar.", True
        elif action in ("update", "update_text"):
            result = graph_request("POST", "/" + post_id, cfg.facebook_page_token, message)
            if result.get("success") is not True:
                error, uncertain = "Meta no confirmó la edición; revisar la publicación.", True
        elif action == "delete":
            result = graph_request("DELETE", "/" + post_id, cfg.facebook_page_token)
            if result.get("success") is not True:
                error, uncertain = "Meta no confirmó la eliminación; revisar en Facebook.", True
        else:
            error = "Acción de publicación desconocida."
    except HTTPError as exc:
        uncertain = exc.code == 408 or 500 <= exc.code < 600
        error = (f"Meta no confirmó el resultado (HTTP {exc.code}). Revisa Facebook antes de reintentar."
                 if uncertain else meta_http_error(exc))
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        error, uncertain = "No se confirmó el envío (" + type(exc).__name__ + "); revisar Facebook.", True

    with session_factory.begin() as db:
        row = db.get(NetworkFacebookPost, job_id, with_for_update=True)
        if row is None or row.state == "registered":
            return True
        if outcome_id:
            row.post_id = outcome_id
        if action == "delete" and not error:
            row.post_id = None
        if uncertain:
            row.state = "uncertain"  # no reintentar automáticamente
        elif error:
            row.state = "failed"
        elif row.target_version != revision:
            current = db.get(NetworkRequirement, row.requirement_id)
            row.action = ("update" if row.post_id else "publish") if current and current.state == "published" and current.publish_to_facebook else ("delete" if row.post_id else "cancel")
            row.state = "pending" if row.action != "cancel" else "cancelled"
        else:
            row.state = "deleted" if action == "delete" else "published"
        row.last_error, row.updated_at = error, utcnow()
    return True


def process_manual_next(session_factory=SessionLocal) -> bool:
    """Ejecuta SOLO acciones manuales confirmadas y registradas por administrador."""
    cfg = settings()
    # La verificación de conexión es lectura segura aunque el modo de pruebas
    # esté apagado; publicar/eliminar manualmente sigue requiriendo permiso explícito.
    if not ((cfg.facebook_manual_testing_enabled or cfg.facebook_autopublish_enabled or cfg.facebook_messaging_enabled) and
            re.fullmatch(r"[0-9]{5,30}", cfg.facebook_page_id or "")):
        return False
    if not cfg.facebook_page_token:
        # La API no conoce este secreto: comunicar al administrador el motivo
        # sin revelar credenciales ni dejar comprobaciones en cola indefinidamente.
        with session_factory.begin() as db:
            missing = db.scalar(select(NetworkFacebookManual).where(
                NetworkFacebookManual.page_id == cfg.facebook_page_id,
                NetworkFacebookManual.action.in_(["verify", "sync_inbox"]),
                NetworkFacebookManual.state == "pending",
            ).order_by(NetworkFacebookManual.created_at).with_for_update(skip_locked=True))
            if missing is not None:
                missing.state = "failed"
                missing.last_error = "Falta FACEBOOK_PAGE_TOKEN en el contenedor facebook-publisher."
                missing.updated_at = utcnow()
                return True
        return False
    with session_factory.begin() as db:
        conditions = [
            NetworkFacebookManual.page_id == cfg.facebook_page_id,
            NetworkFacebookManual.state == "pending",
        ]
        if not cfg.facebook_manual_testing_enabled:
            conditions.append(NetworkFacebookManual.action.in_(["verify", "sync_inbox"]))
        row = db.scalar(select(NetworkFacebookManual).where(*conditions)
            .order_by(NetworkFacebookManual.created_at, NetworkFacebookManual.id)
            .with_for_update(skip_locked=True))
        if not row:
            return False
        action, row_id, post_id, message = row.action, row.id, row.post_id, row.message
        if action in ("publish", "delete") and action == "delete" and not post_id:
            row.state, row.last_error = "failed", "No hay ID de Facebook para retirar la prueba"
            return True
        if action == "publish" and not message.startswith("🧪 PUBLICACIÓN DE PRUEBA"):
            row.state, row.last_error = "failed", "Contenido sin marca de prueba; envío bloqueado"
            return True
        row.state = "sending"
        row.attempts += 1
        row.updated_at = utcnow()

    confirmed_id, page_name, error, uncertain = None, None, None, False
    summary = None
    try:
        if action == "verify":
            result = graph_request("GET", "/" + cfg.facebook_page_id, cfg.facebook_page_token)
            if str(result.get("id")) != cfg.facebook_page_id:
                error = "El token no identifica la página configurada."
            else:
                page_name = str(result.get("name") or "Página de Facebook")[:180]
        elif action == "sync_inbox":
            from .facebook_inbox_sync import sync_page_inbox
            counts = sync_page_inbox(
                page_id=cfg.facebook_page_id, page_token=cfg.facebook_page_token,
                org_id=cfg.facebook_org_id, session_factory=session_factory)
            summary = ("Revisadas " + str(counts["conversations_checked"]) +
                       " conversaciones; importados " + str(counts["messages_imported"]) +
                       " mensajes y " + str(counts["new_contacts"]) + " contactos nuevos.")
        elif action == "publish":
            result = graph_request("POST", "/" + cfg.facebook_page_id + "/feed", cfg.facebook_page_token, message)
            confirmed_id = result.get("id")
            if not isinstance(confirmed_id, str) or not re.fullmatch(r"[0-9]+_[0-9]+", confirmed_id):
                error, uncertain = "Meta no devolvió un ID válido; comprueba el muro antes de repetir.", True
            elif not confirmed_id.startswith(cfg.facebook_page_id + "_"):
                error, uncertain = "El ID recibido corresponde a otra página; revisión manual.", True
        elif action == "delete":
            result = graph_request("DELETE", "/" + post_id, cfg.facebook_page_token)
            if result.get("success") is not True:
                error, uncertain = "Meta no confirmó el retiro. Revisa la página.", True
        else:
            error = "Acción no permitida"
    except HTTPError as exc:
        error = meta_http_error(exc)
    except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        error = "No se confirmó la respuesta (" + type(exc).__name__ + "); revisa Facebook."
        uncertain = action in ("publish", "delete")

    with session_factory.begin() as db:
        row = db.get(NetworkFacebookManual, row_id, with_for_update=True)
        if row is None:
            return True
        if confirmed_id:
            row.post_id = confirmed_id
        if page_name:
            row.page_name = page_name
        if summary is not None:
            row.message = summary
        if uncertain:
            row.state = "uncertain"  # No reintentar automáticamente.
        elif error:
            row.state = "failed"
        else:
            row.state = {"verify": "verified", "sync_inbox": "synced", "publish": "published", "delete": "deleted"}[action]
        row.last_error, row.updated_at = error, utcnow()
    return True


def stop(*_):
    global stopping
    stopping = True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("Worker de Facebook iniciado; sin publicación retroactiva.")
    from .facebook_chat_worker import process_chat_next, process_profile_next
    from .facebook_inbox_sync import periodic_recovery
    from .facebook_publication_worker import process_publication_next, recover_interrupted_publications, queue_periodic_comment_refresh
    recovery_stop = threading.Event()
    recovery_thread = threading.Thread(
        target=periodic_recovery, args=(recovery_stop,),
        name="facebook-inbox-recovery", daemon=True)
    recovery_thread.start()
    # Comentarios se sincronizan fuera del bucle de Messenger para no volver
    # lentas las respuestas automáticas al consultar publicaciones grandes.
    publication_stop = threading.Event()
    def publication_loop():
        try:
            recover_interrupted_publications()
        except Exception:
            log.exception("No se pudo reconciliar la cola de publicaciones")
        while not publication_stop.is_set():
            try:
                if process_publication_next():
                    continue
                if queue_periodic_comment_refresh():
                    continue
            except Exception:
                log.exception("Fallo aislado administrando comentarios de Facebook")
            publication_stop.wait(1.5)
    publication_thread = threading.Thread(
        target=publication_loop, name="facebook-publications", daemon=True)
    publication_thread.start()
    while not stopping:
        try:
            if process_chat_next():
                continue
            if process_manual_next():
                continue
            if process_next():
                continue
            if process_profile_next():
                continue
        except Exception:
            log.exception("Fallo de worker Facebook; credenciales no registradas.")
        # A 20s idle sleep delayed greetings even without model inference.
        for _ in range(10):
            if stopping:
                break
            time.sleep(settings().facebook_worker_poll_seconds / 10)
    publication_stop.set()
    publication_thread.join(timeout=2)
    recovery_stop.set()
    recovery_thread.join(timeout=2)


if __name__ == "__main__":
    main()
