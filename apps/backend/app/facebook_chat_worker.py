"""Private Messenger sender run by the existing Facebook worker.

The API/webhook never receives the Page token. A completed/uncertain send is not retried
automatically; an ambiguous network outcome must be checked in Meta first.
"""
from datetime import timedelta, timezone
import json
import re
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from sqlalchemy import and_, or_, select

from .config import settings
from .db import SessionLocal
from .facebook_availability_reply import availability_reply
from .facebook_worksite_reply import application_reply, worksite_reply
from .facebook_ai import (LOCAL_REPLY_INSTRUCTIONS, REPLY_INSTRUCTIONS, generate_text,
                          messenger_contact_ai_source, local_first_messenger, messenger_external_fallback_enabled, qwen_only_messenger)
from .galancito_hybrid import needs_external_help, select_response
from .ai_gateway import AIServiceError, orchestrated_text
from .galancito_flow import wants_human, safe_ai_reply, consented_for, messenger_model_authorized, grounded_reply, retired_permission_prompt
from .facebook_crm_models import FacebookLead, FacebookChatMessage, FacebookTradeGuide, FacebookLeadTrade
from .models import utcnow
from .network_service import key
from .galancito_triage import (
    payment_guidance, plain, analyze, quick_reply, private_data, application_ai_candidate,
    application_role, application_role_question, worksite_details_question, contextual_payment_question,
)
from .galancito_phone import confirmed_phone_reply
from . import galancito_contextual as contextual
from .facebook_lead_insights import trace_unique_requirement
from .network_service import today
from .galancito_semantic import PROTOCOL, decode_local_reply, remember_confirmation, has_semantic_opportunity, CORRECTION
from .galancito_intake import (
    CONTACT_RECEIVED_CONTEXT, GALILEA_QUESTION, acceptable_intake_draft, clarification_reply,
    compose_contact_followup, contact_followup_reply, contact_pending_questions, identity_reply,
    intake_question_fields, model_contact_question, model_intake_candidate, natural_messenger_reply,
    needs_deeper_response, next_intake_reply, semantic_reasoning_needed, small_talk_reply,
)
from .galancito_memory import aware, note_profile_sources, prior_delivered_prompt, profile_facts, reply_focus, messenger_context, messenger_prompt_text
from .galancito_knowledge import retrieve, exact_answer
from .galancito_runtime import infer, record_run
from .galancito_local import generate_local_text, last_timings, MAX_CONTEXT_CHARS
from .galancito_escalation import flag_for_human
from .galancito_continuity import continuity_reply
from .ai_defect_learning import approved_coaching
from .galancito_qwen_only import verified_qwen_reply, qwen_reply_rejections
from .galancito_reasoning_policy import can_repair
from .galancito_historical_recall import recall_older

DRAFT_LEASE = timedelta(seconds=150)
QWEN_BUSY = "qwen_temporarily_busy"
QWEN_REPAIR = "qwen_repair_once"
QWEN_BUSY_AFTER_REPAIR = "qwen_busy_after_repair"
QWEN_DEFERRED = (QWEN_BUSY, QWEN_REPAIR, QWEN_BUSY_AFTER_REPAIR)
QWEN_QUEUE_LIMIT = timedelta(seconds=180)
QWEN_RETRY_DELAY = timedelta(seconds=3)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("La API de Meta redirigió el envío")

_opener = build_opener(NoRedirect)
_RETIRED_REVIEW_PREFIXES = (
    "Aún no puedo confirmar ese dato. Dejé tu consulta para que la revise el equipo.",
    "Ahora no puedo resolver esa consulta por aquí. La dejé para que la revise el equipo.",
)


def graph_send(page_id: str, psid: str, message: str, token: str, *, human_agent: bool = False) -> str:
    if not (re.fullmatch(r"[0-9]{5,30}", page_id) and
            re.fullmatch(r"[0-9]{5,90}", psid)):
        raise ValueError("Identificador de Meta no válido")
    payload = json.dumps({
        "recipient": {"id": psid},
        "messaging_type": "MESSAGE_TAG" if human_agent else "RESPONSE",
        **({"tag": "HUMAN_AGENT"} if human_agent else {}),
        "message": {"text": message[:1800]},
    }).encode("utf-8")
    request = Request(
        "https://graph.facebook.com/v27.0/" + page_id + "/messages",
        data=payload, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with _opener.open(request, timeout=15) as response:
        obj = json.loads(response.read(16384).decode("utf-8"))
    mid = obj.get("message_id")
    if not isinstance(mid, str) or not mid:
        raise RuntimeError("Meta no confirmó un identificador de mensaje")
    return mid[:180]


def graph_sender_action(page_id: str, psid: str, action: str, token: str) -> None:
    """Show real Messenger read/typing indicators when the sender begins work.

    These Meta actions are best-effort and never replace a confirmed message.
    No token or page-scoped user identifier is logged.
    """
    if (action not in {"mark_seen", "typing_on", "typing_off"} or
            not re.fullmatch(r"[0-9]{5,30}", page_id) or
            not re.fullmatch(r"[0-9]{5,90}", psid)):
        raise ValueError("Acción o identificador de Meta no válido")
    payload = json.dumps({
        "recipient": {"id": psid},
        "sender_action": action,
    }).encode("utf-8")
    request = Request(
        "https://graph.facebook.com/v27.0/" + page_id + "/messages",
        data=payload, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with _opener.open(request, timeout=1.0) as response:
        response.read(2048)


def meta_messenger_error(exc: HTTPError) -> str:
    """Conservar solo códigos estructurados; jamás el texto libre o credenciales de Meta.

    La respuesta puede contener URLs, PSID, tokens y parámetros privados.
    El código, subcódigo y fbtrace_id seguro bastan para diagnóstico.
    """
    code, subcode, trace = None, None, None
    try:
        response = json.loads(exc.read(8192).decode("utf-8"))
        details = response.get("error") if isinstance(response, dict) else None
        if isinstance(details, dict):
            raw_code = details.get("code")
            raw_subcode = details.get("error_subcode")
            if type(raw_code) is int and 0 < raw_code < 1000000:
                code = raw_code
            if type(raw_subcode) is int and 0 < raw_subcode < 10000000:
                subcode = raw_subcode
            raw_trace = details.get("fbtrace_id")
            if isinstance(raw_trace, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", raw_trace):
                trace = raw_trace
    except (OSError, UnicodeError, ValueError, TypeError):
        pass
    status = exc.code if type(exc.code) is int and 100 <= exc.code <= 599 else 0
    markers = [f"HTTP {status}"]
    if code is not None:
        markers.append(f"código Meta {code}")
    if subcode is not None:
        markers.append(f"subcódigo {subcode}")
    if trace:
        markers.append("referencia " + trace)
    if code in {190, 102}:
        hint = "Token rechazado. Renueva el token de página en el VPS y reinicia facebook-publisher."
    elif code in {10, 200, 230, 283}:
        hint = ("Permiso de Messenger denegado. Revisa pages_messaging, el acceso MESSAGING "
                "a la página, los roles de prueba y App Review de Meta.")
    elif code in {551, 613}:
        hint = ("Meta no permite entregar este mensaje. Revisa la disponibilidad del destinatario "
                "y las restricciones de mensajería de la página.")
    elif status == 401:
        hint = ("Meta rechazó la autorización de envío. Comprueba pages_messaging, "
                "rol MESSAGING del token, destinatario y estado de la aplicación.")
    else:
        hint = ("Meta rechazó el envío. Comprueba los permisos de Messenger, "
                "la suscripción de página y la ventana de respuesta.")
    return "Meta rechazó el mensaje (" + " · ".join(markers) + "). " + hint


def messenger_profile_name(psid: str, token: str) -> str | None:
    """Obtener el nombre permitido por el perfil PSID, sin exponer token o URL.

    Meta puede denegar datos del perfil incluso con pages_messaging. En ese caso
    el administrador puede confirmar el nombre declarado en el chat.
    """
    if not re.fullmatch(r"[0-9]{5,90}", psid):
        return None
    request = Request(
        "https://graph.facebook.com/v27.0/" + psid +
        "?fields=id%2Cname%2Cfirst_name%2Clast_name",
        headers={"Authorization": "Bearer " + token}, method="GET",
    )
    with _opener.open(request, timeout=5) as response:
        payload = json.loads(response.read(8192).decode("utf-8"))
    if not isinstance(payload, dict) or str(payload.get("id")) != psid:
        return None
    first, last = payload.get("first_name"), payload.get("last_name")
    full = payload.get("name")
    value = (full if isinstance(full, str) else
             (str(first or "") + " " + str(last or "")).strip())
    value = " ".join(value.split())[:155]
    if len(value) < 2 or not all(char.isprintable() for char in value):
        return None
    return value


# Cada instancia del worker intenta un perfil por contacto, no en cada sondeo.
# No hay credenciales ni nombres privados en logs o el frontend hasta que
# el servicio de Meta responde y se valida el ID de página.
_profile_attempted: set[str] = set()
_profile_auth_denied = False


def process_profile_next(session_factory=SessionLocal) -> bool:
    """Mejor esfuerzo, aislado de la cola de mensajes y sin migrar tablas."""
    global _profile_auth_denied
    cfg = settings()
    if _profile_auth_denied or not (cfg.facebook_messaging_enabled and
            cfg.facebook_page_token and cfg.facebook_page_id and cfg.facebook_org_id):
        return False
    with session_factory() as db:
        candidates = list(db.scalars(select(FacebookLead).where(
            FacebookLead.org_id == cfg.facebook_org_id,
            FacebookLead.page_id == cfg.facebook_page_id,
            FacebookLead.display_name == "Interesado de Facebook",
            FacebookLead.name_opt_out.is_(False),
            FacebookLead.last_inbound_at.is_not(None),
        ).order_by(FacebookLead.last_inbound_at.desc()).limit(300)))
        lead = next((x for x in candidates if x.id not in _profile_attempted), None)
        if lead is None:
            return False
        lead_id, psid = lead.id, lead.psid
    _profile_attempted.add(lead_id)
    try:
        name = messenger_profile_name(psid, cfg.facebook_page_token)
    except HTTPError as exc:
        if exc.code in (401, 403):
            _profile_auth_denied = True
        return True
    except (URLError, TimeoutError, OSError, ValueError, TypeError):
        return True
    if name:
        with session_factory.begin() as db:
            lead = db.get(FacebookLead, lead_id, with_for_update=True)
            if (lead and lead.org_id == cfg.facebook_org_id and
                    lead.page_id == cfg.facebook_page_id and
                    lead.display_name == "Interesado de Facebook" and not lead.name_opt_out):
                lead.display_name = name
                note_profile_sources(lead, ["display_name"], source="meta", at=utcnow())
                lead.updated_at = utcnow()
    return True


def _within_24h(lead: FacebookLead) -> bool:
    incoming = lead.last_inbound_at
    if incoming and incoming.tzinfo is None:
        incoming = incoming.replace(tzinfo=timezone.utc)
    return bool(incoming and timedelta(0) <= utcnow() - incoming < timedelta(hours=24))


def _within_human_window(lead: FacebookLead) -> bool:
    incoming = lead.last_inbound_at
    if incoming and incoming.tzinfo is None:
        incoming = incoming.replace(tzinfo=timezone.utc)
    return bool(incoming and timedelta(0) <= utcnow() - incoming < timedelta(days=7))


def process_chat_next(session_factory=SessionLocal, *, simulation_config=None, notices=None) -> bool:
    started = perf_counter()
    simulated = simulation_config is not None
    if simulated and session_factory is SessionLocal:
        raise ValueError("La simulación requiere almacenamiento aislado")
    cfg = simulation_config if simulated else settings()
    if not (cfg.facebook_messaging_enabled and cfg.facebook_page_token and
            cfg.facebook_page_id and cfg.facebook_org_id):
        return False
    now = utcnow()
    with session_factory.begin() as db:
        pickable = FacebookChatMessage.state.in_(["pending", "pending_human", "ai_pending"])
        if (contextual.enabled(cfg) or qwen_only_messenger(cfg)) and not simulated:
            pickable = or_(
                FacebookChatMessage.state.in_(["pending", "pending_human"]),
                and_(FacebookChatMessage.state == "ai_pending", or_(
                    FacebookChatMessage.updated_at <= now - timedelta(milliseconds=700),
                    FacebookChatMessage.created_at <= now - timedelta(seconds=3),
                )),
                and_(FacebookChatMessage.state == "drafting", FacebookChatMessage.ai_generated.is_(True),
                     FacebookChatMessage.updated_at < now - DRAFT_LEASE),
            )
        if qwen_only_messenger(cfg):
            # An older deferred turn must not spin or starve other contacts.
            pickable = and_(pickable, or_(FacebookChatMessage.state != "ai_pending",
                FacebookChatMessage.error.is_(None), FacebookChatMessage.error.notin_(QWEN_DEFERRED),
                FacebookChatMessage.updated_at <= now - QWEN_RETRY_DELAY))
        job = db.scalar(select(FacebookChatMessage).where(
            FacebookChatMessage.org_id == cfg.facebook_org_id,
            FacebookChatMessage.page_id == cfg.facebook_page_id,
            FacebookChatMessage.direction == "outbound",
            pickable,
        ).order_by(FacebookChatMessage.created_at, FacebookChatMessage.id)
          .with_for_update(skip_locked=True))
        if job is None:
            return False
        if job.state == "drafting":
            job.state = "ai_pending"  # Draft leases can recover, sends with unknown outcomes cannot.
        lead = db.get(FacebookLead, job.lead_id)
        if (lead is None or lead.org_id != cfg.facebook_org_id or
                lead.page_id != cfg.facebook_page_id):
            job.state, job.error = "failed", "Contacto no disponible"
            return True
        human_agent = job.state == "pending_human" and job.operator_id is not None and not job.ai_generated
        if job.state == "pending_human" and not human_agent:
            job.state, job.error = "failed", "La etiqueta de agente humano requiere una respuesta manual"
            return True
        if not (_within_human_window(lead) if human_agent else _within_24h(lead)):
            job.state, job.error = "failed", ("Fuera de la ventana humana de 7 días" if human_agent else "Fuera de la ventana estándar de 24 horas")
            job.updated_at = utcnow()
            return True
        strict = qwen_only_messenger(cfg) and job.operator_id is None
        # Never deliver an old autogenerated question asking for an occupation
        # that this same contact has already declared. Keep operator messages
        # untouched and do not pause a chat simply because a stale job existed.
        if (not strict and job.state == "pending" and job.operator_id is None and lead.specialty
                and "specialty" in intake_question_fields(job.body)):
            job.state, job.error = "cancelled", "Oficio ya registrado; se evitó repreguntarlo"
            return True
        if not strict and job.state == "pending" and job.operator_id is None and job.body.startswith(_RETIRED_REVIEW_PREFIXES):
            if not lead.needs_support:
                flag_for_human(db, lead, "Consulta pendiente de atención humana")
            job.body, job.state, job.error = "", "cancelled", "Derivada a atención humana"
            return True
        if not strict and job.state == "pending" and job.operator_id is None and retired_permission_prompt(job.body):
            reply = None
            if not (lead.ai_paused or lead.needs_support):
                latest = db.scalar(select(FacebookChatMessage.body).where(
                    FacebookChatMessage.lead_id == lead.id,
                    FacebookChatMessage.direction == "inbound",
                    FacebookChatMessage.consent_decision.is_(None),
                ).order_by(FacebookChatMessage.created_at.desc(), FacebookChatMessage.id.desc()).limit(1))
                reply = worksite_reply(db, lead, latest, notices=notices) if latest else None
            if not reply:
                if not (lead.ai_paused or lead.needs_support):
                    flag_for_human(db, lead, "Consulta pendiente tras retirar el aviso de autorización")
                job.body, job.state, job.error = "", "cancelled", "Aviso de autorización retirado"
                return True
            job.body = reply
        previous_retry = job.error if strict else None
        queued_at = aware(job.created_at)
        if strict:
            # Refusal/handoff/privacy take precedence. No scripted acknowledgement
            # is sent and no refused contact is processed by the model.
            if not (local_first_messenger(cfg) and messenger_model_authorized(cfg, lead, "ollama")):
                if not (lead.ai_paused or lead.needs_support or lead.ai_consent_state == "declined"):
                    flag_for_human(db, lead, "Qwen exclusivo no autorizado o no disponible")
                job.state, job.error = "cancelled", "Sin respuesta automática: Qwen exclusivo no autorizado"
                return True
            # Includes scripted pending jobs created by webhook, inbox sync and old versions.
            job.state, job.ai_generated = "ai_pending", True
        ai_source = messenger_contact_ai_source(db, lead, cfg) if job.state == "ai_pending" else "disabled"
        if job.state == "ai_pending" and lead.needs_support:
            job.state, job.error = "cancelled", "El contacto pidió apoyo: revisión humana prioritaria"
            return True
        if job.state == "ai_pending" and (lead.ai_paused or lead.ai_consent_state == "declined"):
            job.state, job.error = "cancelled", "Galancito pausado para este contacto"
            return True
        if job.state == "ai_pending" and not messenger_model_authorized(cfg, lead, ai_source):
            job.state, job.error = "cancelled", "El contacto no autorizó ese proveedor"
            return True
        job_id, lead_id, org_id, psid, state, body = job.id, lead.id, lead.org_id, lead.psid, job.state, job.body
        automated_reply = job.operator_id is None
        # Only the one fixed handoff acknowledgement can be delivered after
        # handoff has atomically paused all other automatic replies.
        handoff_ack = (state == "pending" and (
            body.startswith("Ya avisé al equipo para que te atienda una persona.")
            or body.startswith("Entendido, no usaré IA con tus mensajes.")
            or body.startswith("Entendido. No usaré IA con tus mensajes.")
            or body.startswith("Dejé tu consulta para que la revise una persona del equipo.")))
        inbound_at = lead.last_inbound_at
        outbound_queue_ms = max(0, round((utcnow() - aware(job.created_at)).total_seconds() * 1000))
        fast, intent, fast_source, model_needed, context = None, "unknown", "local", False, ""
        semantic_proposal = None
        structured_fragments = ()
        declarations = []
        decision = None
        requested_handoff = False
        requires_verified_details = False
        trace = {"trace_version": 2, "outbound_message_id": job_id, "lead_id": lead_id, "context_turns": 0, "known_fields": 0,
                 "knowledge_count": 0, "model_requested": False, "context_truncated": False}
        if state == "ai_pending":
            turns = list(db.scalars(select(FacebookChatMessage).where(
                FacebookChatMessage.org_id == lead.org_id,
                FacebookChatMessage.lead_id == lead.id,
                FacebookChatMessage.state.in_(["received", "sent"]),
            ).order_by(FacebookChatMessage.updated_at.desc(), FacebookChatMessage.id.desc()).limit(180 if strict else 60)))
            if strict:
                # All unanswered text goes through one structured Qwen decision.
                # No local FAQ, next-intake question or regex extraction is used.
                structured_fragments = contextual.current_fragments(turns[:60], model_led=True, window_limited=len(turns) >= 60)
                focus = next((item for item in turns if item.direction == "inbound"
                              and item.consent_decision is None), None)
                facts = profile_facts(lead)
                # Dates are declaration provenance, not current availability guarantees.
                sources = lead.profile_sources or {}
                facts["declaration_dates"] = {field: str(sources[field]["at"])[:10]
                    for field in ("availability", "experience", "workers", "work_communes")
                    if isinstance(sources.get(field), dict) and sources[field].get("at")}
                facts["trades"] = list(db.scalars(select(FacebookLeadTrade.trade).where(
                    FacebookLeadTrade.org_id == lead.org_id,
                    FacebookLeadTrade.lead_id == lead.id, FacebookLeadTrade.active.is_(True))))
                prior_question = prior_delivered_prompt(db, lead, at=focus.created_at) if focus else ""
                latest = structured_fragments[-1].text if structured_fragments else ""
                retrieval_text = " ".join(part.text for part in structured_fragments)
                if len(plain(latest).split()) <= 5 and prior_question:
                    retrieval_text += " " + messenger_prompt_text(prior_question)[:160]
                evidence = retrieve(db, lead.org_id, retrieval_text, "messenger") if latest else []
                guide = next((g for g in db.scalars(select(FacebookTradeGuide).where(
                    FacebookTradeGuide.org_id == lead.org_id, FacebookTradeGuide.approved.is_(True)))
                    if key(g.trade) in {key(t) for t in facts["trades"]}), None)
                older_recall = recall_older(db, lead, turns, structured_fragments)
                previous_exchange = (contextual.adjacent_exchange(turns)
                                     if contextual.uses_thread_context(structured_fragments) else [])
                previous_reply = previous_exchange[-1][1] if previous_exchange else ""
                context, count = contextual.memory_text(facts, turns, structured_fragments,
                    prior_question, evidence, guide, model_led=True, older_recall=older_recall,
                    previous_exchange=previous_exchange)
                # Only public, tenant-scoped references already permitted by the
                # worksite service; never send arbitrary DB records to Qwen.
                if focus and worksite_details_question(latest):
                    reference = exact_answer(evidence) or worksite_reply(db, lead, latest, prior_question, notices=notices)
                    if reference:
                        context = (context + "\nReferencia pública: " + messenger_prompt_text(reference)[:300])[:2100]
                    else:
                        context += "\nNo hay detalles verificados de esta obra; no confirmes condiciones."
                model_needed = bool(structured_fragments)
                trace.update(model_requested=model_needed, contextual_turn=model_needed,
                    fragment_count=len(structured_fragments), context_turns=count,
                    semantic_owner="qwen", knowledge_count=len(evidence),
                    history_rows_examined=len(turns), older_recall_candidates=len(older_recall),
                    context_truncated=any(not part.complete for part in structured_fragments),
                    inbound_message_id=focus.id if focus else None)
            else:
                focus = reply_focus(turns)
                trace["inbound_message_id"] = focus.id if focus else None
                latest = focus.body if focus else ""
                requires_verified_details = worksite_details_question(latest)
                facts = profile_facts(lead, changed=bool(focus and lead.profile_sources and
                    any(origin.get("message_id") == focus.remote_id for origin in lead.profile_sources.values())))
                trace["profile_fields_before"] = sorted(key for key, value in facts.items() if value is not None and value != "" and value != [] and key != "turn_changed")
                prior_question = (prior_delivered_prompt(db, lead, at=focus.created_at)
                                  if focus else "")
                phone_ack = confirmed_phone_reply(lead, latest, prior_question)
                contact_turn = bool(phone_ack)
                help_answer = clarification_reply(latest, prior_question)
                location = None if help_answer else worksite_reply(db, lead, latest, prior_question, notices=notices)
                follow_up = availability_reply(db, lead, latest, prior_question, focus.created_at) if focus and not help_answer else None
                apply = None if help_answer or location or follow_up else application_reply(db, lead, latest, prior_question, notices=notices)
                intake = help_answer or location or follow_up or apply or small_talk_reply(latest, prior_question) or next_intake_reply(latest, facts, prior_question)
                intent = "worksite_location" if location else "apply" if apply else analyze(latest).intent
                fast = intake or quick_reply(latest, known=facts)
                evidence = []
                application_model = bool(apply and local_first_messenger(cfg) and
                                         application_ai_candidate(latest, prior_question))
                rewrite_intake = (not (location or follow_up) and (not apply or application_model) and
                                  model_intake_candidate(latest, facts, prior_question, intake))
                if (not intake or rewrite_intake) and not private_data(latest) and intent not in {"human", "restricted"}:
                    evidence = retrieve(db, lead.org_id, latest, "messenger")
                    if not evidence and len(plain(latest).split()) <= 3 and prior_question and not private_data(prior_question):
                        evidence = retrieve(db, lead.org_id, latest + " " + prior_question, "messenger")
                    if not rewrite_intake and (learned := exact_answer(evidence)):
                        fast = learned
                        if not local_first_messenger(cfg) or not needs_deeper_response(latest):
                            fast_source = "knowledge"
                model_needed = (bool(latest) and not (location or follow_up) and (not apply or application_model) and not private_data(latest) and not identity_reply(latest)
                                and intent not in {"human", "restricted"} and fast_source != "knowledge"
                                and (not fast or needs_deeper_response(latest) or rewrite_intake))
                if contact_turn:
                    fast = contact_followup_reply(phone_ack, facts, prior_question)
                    model_needed = bool(local_first_messenger(cfg) and contact_pending_questions(facts, prior_question))
                    rewrite_intake = False
                    intent = "contact_followup"
                    latest = (CONTACT_RECEIVED_CONTEXT + " Campos aplicables: " +
                              ", ".join(contact_pending_questions(facts, prior_question)))  # No phone digits.
                semantic_reasoning = bool(model_needed and local_first_messenger(cfg) and not contact_turn and (
                    (application_role_question(prior_question) and application_role(latest, prior_question) is None)
                    or semantic_reasoning_needed(latest, prior_question, facts)))
                semantic_protocol = bool(semantic_reasoning and ai_source == "ollama" and
                    (has_semantic_opportunity(facts) or CORRECTION.search(plain(latest))))
                if (contextual.authorized(cfg, lead) and not contact_turn and intake != GALILEA_QUESTION
                        and not (location or follow_up or (apply and not application_model))
                        and contextual.conversational_message(focus.body if focus else "")):
                    structured_fragments = contextual.current_fragments(turns)
                    if structured_fragments:
                        model_needed = True
                        semantic_protocol = False
                        semantic_reasoning = False
                        topic = next((part.text for part in structured_fragments if part.message_id == focus.remote_id),
                                     structured_fragments[-1].text)
                        evidence = evidence or retrieve(db, lead.org_id, topic, "messenger")
                        if not evidence and prior_question and len(plain(topic).split()) <= 5:
                            evidence = retrieve(db, lead.org_id, topic + " " + prior_question, "messenger")
                trace["semantic_reasoning_requested"] = semantic_reasoning
                trace["contextual_turn"] = bool(structured_fragments)
                trace["fragment_count"] = len(structured_fragments)
                model_options = {"thinking": True} if semantic_reasoning else {}
                trace["contact_followup"] = contact_turn
                trace["model_requested"] = bool(model_needed)
                trace["knowledge_count"] = len(evidence)
                if model_needed:
                    facts["trades"] = list(db.scalars(select(FacebookLeadTrade.trade).where(
                        FacebookLeadTrade.lead_id == lead.id, FacebookLeadTrade.active.is_(True))))
                    guides = db.scalars(select(FacebookTradeGuide).where(
                        FacebookTradeGuide.org_id == lead.org_id, FacebookTradeGuide.approved.is_(True)))
                    terms = {key(t) for t in [lead.specialty, *facts["trades"]] if t}
                    guide = next((g for g in guides if terms.intersection(
                        {key(g.trade), *(key(a) for a in (g.aliases or []))})), None)
                    if structured_fragments:
                        context, count = contextual.memory_text(facts, turns, structured_fragments, prior_question, evidence, guide)
                        if help_answer:
                            context = "Orientación disponible para esta duda: " + help_answer + "\n" + context
                    else:
                        context, count = messenger_context(latest, facts, prior_question, turns, evidence, guide,
                            limit=MAX_CONTEXT_CHARS - (len(PROTOCOL) + 1 if semantic_protocol else 0))
                    if semantic_protocol:
                        context = PROTOCOL + "\n" + context
                    trace["candidate_history_ids"] = [turn.id for turn in turns]
                    trace["context_turns"] = count
                    trace["known_fields"] = sum(bool(value) for key, value in facts.items()
                                                if key not in {"field_states", "turn_changed", "manual_fields"})
        db_ms = (perf_counter() - started) * 1000
        # A separate persisted drafting state lets the UI show real stages.
        # Do not claim to be sending before the AI has generated its reply.
        job.state, job.updated_at = ("drafting" if automated_reply else "sending"), utcnow()
        claimed_at = job.updated_at

    uncertain = False
    result_id, problem = None, None
    outcome_at = None
    source, timings, failed_ai = fast_source, {}, False
    typing_started = False
    graph_calls = 0
    selected_draft = None
    selected_provider = None
    strict_verified = False
    try:
        if state == "ai_pending" and model_needed and not simulated:
            # The worker is actively handling this contact now. Do not claim
            # "seen" when a webhook merely stores a message or the bot is paused.
            try:
                graph_calls += 1
                graph_sender_action(cfg.facebook_page_id, psid, "mark_seen", cfg.facebook_page_token)
                graph_calls += 1
                graph_sender_action(cfg.facebook_page_id, psid, "typing_on", cfg.facebook_page_token)
                typing_started = True
            except (HTTPError, URLError, TimeoutError, OSError, RuntimeError, ValueError):
                # Indicators are cosmetic; never block the actual reply.
                pass
        if strict:
            failed_ai = True
            if structured_fragments:
                grounding = context + "\n" + "\n".join(item.text for item in structured_fragments)
                if not private_data(grounding):
                    try:
                        with session_factory.begin() as db:
                            current = db.get(FacebookLead, lead_id)
                            current_job = db.get(FacebookChatMessage, job_id)
                            if (current is None or current_job is None or current_job.state != "drafting"
                                    or aware(current_job.updated_at) != aware(claimed_at)
                                    or current.last_inbound_at != inbound_at
                                    or not messenger_model_authorized(cfg, current, "ollama")):
                                raise ValueError("La conversación cambió")
                            policy = messenger_prompt_text(approved_coaching(db, org_id, "messenger"))
                            repair = ("La salida anterior no superó la validación. Responde al objetivo actual, "
                                      "no inventes datos, conserva únicamente declaraciones explícitas y no repitas preguntas.") if previous_retry in (QWEN_REPAIR, QWEN_BUSY_AFTER_REPAIR) else ""
                            decision = infer(db, lambda: contextual.request_turn(context, structured_fragments,
                                policy=policy, facts=facts, model_led=True, revision=repair,
                                expanded_budget=previous_retry in (QWEN_REPAIR, QWEN_BUSY_AFTER_REPAIR),
                                prior=prior_question, previous_reply=previous_reply))
                            timings = last_timings.get()
                        intent = decision.i
                        supported = contextual.supported_declarations(decision.d, structured_fragments, prior=prior_question, model_led=True)
                        proposed = contextual.reconcile_declarations(supported)
                        rejection_codes = []
                        candidate = contextual.validated_reply(decision, facts, proposed, grounding,
                            structured_fragments, prior=prior_question, model_led=True, rejections=rejection_codes)
                        if len(supported) != len(decision.d):
                            rejection_codes.append("unsupported_declaration")
                            # Field names only, never user text. Identify which
                            # proposal failed independently for the next audit.
                            for item in decision.d:
                                if not contextual.supported_declarations([item], structured_fragments,
                                        prior=prior_question, model_led=True):
                                    rejection_codes.append("unsupported_" + item.f)
                        rejection_codes = list(dict.fromkeys(rejection_codes))
                        if candidate != decision.r and not rejection_codes:
                            rejection_codes.append("reply_not_identical")
                        if candidate == decision.r and not rejection_codes and decision.i != "human":
                            rejection_codes.extend(qwen_reply_rejections(candidate, grounding, timings, facts))
                        if (not rejection_codes and candidate == decision.r and decision.i != "human"):
                            # The diagnostic gate above is the same gate used by verified_qwen_reply.
                            declarations = proposed
                            body, source, selected_draft, selected_provider = candidate, "ai", candidate, "local_model"
                            strict_verified, failed_ai = True, False
                        trace.update(question_field=decision.q, semantic_fields=sorted({f for f, _, _ in declarations}),
                                     semantic_proposed=len(decision.d), semantic_supported=len(proposed),
                                     validation_rejected=not strict_verified and decision.i != "human",
                                     validation_codes=rejection_codes)
                    except (RuntimeError, ValueError, OSError) as exc:
                        timings = last_timings.get()
                        trace["validation_codes"] = ["model_output_length" if timings.get("done_reason") == "length" else
                                                     "model_schema_or_context" if isinstance(exc, ValueError) else
                                                     "model_unavailable"]
                        if (isinstance(exc, ValueError) and timings.get("done_reason") == "stop"
                                and timings.get("response_model") == cfg.galancito_local_model
                                and timings.get("local_model_calls")):
                            code = exc.code if isinstance(exc, contextual.TurnContractError) else "invalid_schema"
                            trace.update(validation_rejected=True, validation_codes=[code])
            trace["qwen_only_verified"] = strict_verified
        elif structured_fragments:
            grounding = context + "\n" + "\n".join(item.text for item in structured_fragments)
            generated, source, timings, failure = _contextual_reply(
                session_factory, cfg, lead_id=lead_id, job_id=job_id, inbound_at=inbound_at,
                claimed_at=claimed_at, org_id=org_id, ai_source=ai_source, simulated=simulated,
                context=context, grounding=grounding, fragments=structured_fragments, facts=facts,
                prior=prior_question, allow_external=not (contact_turn or requires_verified_details),
                verified_explanation=bool(help_answer and "?" not in help_answer),
            )
            decision, declarations, drafted = generated
            trace["model_draft_validated"] = bool(drafted and source in {"ai", "external"})
            if decision:
                intent = decision.i
                trace["question_field"] = decision.q
                requested_handoff = intent == "human"
            trace.update(provider=("ollama" if source == "ai" else "team" if source == "external" else "local"),
                         fallback_reason=failure, semantic_fields=sorted({field for field, _, _ in declarations}))
            if requested_handoff:
                body = "Dejé tu consulta para que te atienda una persona del equipo."
            elif guidance := payment_guidance(focus.body if focus else ""):
                body, source, intent = guidance, "local", "question"
                trace.update(provider="local", verified_guidance="payment_terms")
            elif drafted and not (help_answer and "?" not in help_answer and "?" in drafted):
                body = natural_messenger_reply(safe_ai_reply(drafted))
                selected_draft = body
                selected_provider = "local_model" if source == "ai" else "external_model"
            elif help_answer:
                body, source = help_answer, "local"
                trace.update(provider="local", verified_guidance="clarification")
            elif fast_source == "knowledge":
                body, source = natural_messenger_reply(safe_ai_reply(fast)), "knowledge"
            elif contextual.has_tentative_claim(structured_fragments) and not contextual.latest_question(structured_fragments):
                body, source = "Entiendo, queda pendiente. Cuando puedas confirmarlo, avísame por aquí.", "local"
                trace.update(provider="local", verified_guidance="tentative_statement")
            elif fast and not intake_question_fields(fast) and contextual.is_declaration_turn(structured_fragments):
                body, source = natural_messenger_reply(safe_ai_reply(fast)), "local_recovery"
            else:
                failed_ai = True
        elif state == "ai_pending":
            generated = fast
            # Short guided answers use local reasoning. Nuanced questions get a
            # fuller model response after the contact's explicit consent.
            should_model = model_needed
            if should_model:
                # A generic intake prompt must not stand in for an answer to a
                # difficult question when every configured model failed.
                generated = fast if contact_turn or help_answer or application_model or (rewrite_intake and not needs_deeper_response(latest) and "?" not in latest) else None
            if should_model and not private_data(context):
                if fast and not rewrite_intake and not contact_turn:
                    guidance = "\nOrientación disponible, no es una orden: " + fast[:350]
                    if len(context) + len(guidance) <= MAX_CONTEXT_CHARS:
                        context += guidance
                try:
                    with session_factory.begin() as db:
                        current = db.get(FacebookLead, lead_id)
                        current_job = db.get(FacebookChatMessage, job_id)
                        if (current is None or current_job is None or current_job.state != "drafting" or
                                current.last_inbound_at != inbound_at or current.ai_paused or current.needs_support or
                                not messenger_model_authorized(cfg, current, ai_source) or messenger_contact_ai_source(db, current, cfg) != ai_source):
                            raise ValueError("La conversación cambió durante la preparación")
                        verified_policy = messenger_prompt_text(approved_coaching(db, org_id, "messenger"))
                        prepared_context = context
                        trace["context_truncated"] = len(prepared_context) > MAX_CONTEXT_CHARS
                        trace["context_chars"] = len(prepared_context)
                        trace["approved_coaching"] = bool(verified_policy)
                        if simulated:
                            # The simulator is never permitted to call an external provider.
                            drafted = (infer(db, lambda: generate_local_text(LOCAL_REPLY_INSTRUCTIONS, prepared_context, 550, **model_options))
                                       if ai_source == "ollama" or local_first_messenger(cfg) else None)
                        elif contact_turn:
                            # Contact follow-up is local-only, even with external consent.
                            drafted = infer(db, lambda: generate_text(REPLY_INSTRUCTIONS, prepared_context, 550))
                        elif ai_source == "team" and local_first_messenger(cfg):
                            # External consent has already been checked.
                            def external_backup():
                                local_stats = last_timings.get()
                                trace["local_before_external"] = {k: local_stats[k] for k in (
                                    "local_model_calls", "input_tokens", "output_tokens", "queue_ms", "busy") if k in local_stats}
                                db.refresh(current)
                                db.refresh(current_job)
                                if (current_job.state != "drafting" or current.last_inbound_at != inbound_at
                                        or current.ai_paused or current.needs_support
                                        or not consented_for(current, "team")
                                        or not messenger_external_fallback_enabled(db, org_id, cfg)):
                                    return None
                                return infer(db, lambda: orchestrated_text(
                                    db, org_id, task="messenger",
                                    instructions=(REPLY_INSTRUCTIONS + "\nUsa las referencias como evidencia; "
                                                  "no inventes hechos de obras ni datos faltantes." +
                                                  ("\nGuía aprobada:\n" + verified_policy if verified_policy else "")),
                                    prompt=prepared_context, max_output_tokens=230), org_id=org_id)

                            drafted, route = select_response(
                                lambda: infer(db, lambda: generate_text(
                                    REPLY_INSTRUCTIONS, prepared_context, 550, approved_policy=verified_policy, **model_options)),
                                external_backup, prepared_context,
                                allow_external=consented_for(current, "team"),
                                prefer_external=semantic_reasoning or needs_deeper_response(latest),
                                local_fallback=fast if rewrite_intake and intake_question_fields(fast or "")
                                and not semantic_reasoning and not needs_deeper_response(latest) and "?" not in latest else None,
                                validator=(lambda value: acceptable_intake_draft(value, facts, intake or "", message=latest))
                                if rewrite_intake else None,
                            )
                            trace["ai_route"] = route
                            trace["local_first_attempted"] = True
                        else:
                            drafted = infer(db, lambda: (
                                orchestrated_text(db, org_id, task="messenger",
                                                  instructions=(REPLY_INSTRUCTIONS +
                                                                ("\nGuía aprobada:\n" + verified_policy if verified_policy else "")),
                                                  prompt=prepared_context, max_output_tokens=230)
                                if ai_source == "team" else
                                (generate_text(REPLY_INSTRUCTIONS, prepared_context, 550,
                                               approved_policy=verified_policy, **model_options) if verified_policy else
                                 generate_text(REPLY_INSTRUCTIONS, prepared_context, 550, **model_options))),
                                org_id=org_id if ai_source == "team" else None)
                        timings = last_timings.get()
                    if semantic_protocol and drafted:
                        drafted, semantic_proposal = decode_local_reply(drafted, latest, facts)
                    grounding = context + ("\nPropuesta para confirmar: " + semantic_proposal["question"] if semantic_proposal else "")
                    if drafted:
                        drafted = grounded_reply(drafted, grounding)
                    if needs_external_help(drafted):
                        drafted = None
                    validation_facts = facts
                    if semantic_proposal and semantic_proposal.get("correction"):
                        validation_facts = {**facts, semantic_proposal["field"]: None}
                        if semantic_proposal["field"] == "work_communes":
                            validation_facts["work_area"] = ""
                    if drafted and rewrite_intake and not acceptable_intake_draft(drafted, validation_facts, intake or "", message=latest):
                        drafted = None
                    if contact_turn and drafted:
                        question = model_contact_question(drafted, facts, prior_question)
                        drafted = compose_contact_followup(question) if question else None
                    if drafted:
                        generated, source = drafted, ("fallback" if trace.get("ai_route") == "guided_fallback" else "ai")
                    else:
                        semantic_proposal = None
                        source = "fallback"
                except (RuntimeError, ValueError):
                    source = "fallback"
                    timings = last_timings.get()
            if generated:
                body = natural_messenger_reply(safe_ai_reply(generated))
                if source == "ai" and should_model and drafted and generated == drafted:
                    if trace.get("ai_route") == "external_fallback" or (ai_source != "ollama" and not simulated and not trace.get("local_first_attempted")):
                        selected_provider = "external_model"
                    elif timings.get("output_tokens", 0) and timings.get("local_model_calls", 0):
                        selected_provider = "local_model"
                    if selected_provider:
                        selected_draft = body
            elif not model_needed:
                # Never treat an empty permission-acceptance turn as a model
                # outage or tell a greeting-only contact that humans were paged.
                body = "Te leo. Cuéntame qué necesitas y seguimos por aquí."
                source = "local_recovery"
            else:
                failed_ai = True
        if not strict and requires_verified_details and not requested_handoff:
            if confirmed_details := exact_answer(evidence):
                body, source, intent, failed_ai = confirmed_details, "knowledge", "question", False
                trace["verified_guidance"] = "worksite_details"
            elif state == "ai_pending" and focus and contextual_payment_question(focus.body):
                # Qwen interprets the goal, but cannot confirm a specific
                # payment method without a verified project record.
                body = payment_guidance(focus.body) or "Todavía no tengo confirmada la modalidad de pago de esa obra."
                source, intent, failed_ai = "local", "question", False
                trace["verified_guidance"] = "unverified_payment_terms"
            else:
                recovery = continuity_reply(focus.body, facts, prior_question) if focus else None
                if recovery:
                    trace["model_error"] = bool(failed_ai or trace.get("model_error"))
                    body, source, failed_ai = recovery, "local_recovery", False
                else:
                    failed_ai = True
                trace["verified_guidance"] = "unverified_worksite_details"
                trace["fallback_reason"] = "unverified_worksite_details"
        if automated_reply and retired_permission_prompt(body):
            failed_ai, source = True, "fallback"
        # Re-check after slow inference: a human may have taken over or the
        # contact may have revoked permission/sent a newer question meanwhile.
        with session_factory.begin() as db:
            current = db.get(FacebookLead, lead_id, with_for_update=True)
            current_job = db.get(FacebookChatMessage, job_id, with_for_update=True)
            if (current is None or not (_within_human_window(current) if human_agent else _within_24h(current)) or
                    current_job is None or current_job.state != (
                        "drafting" if automated_reply else "sending") or
                    (automated_reply and aware(current_job.updated_at) != aware(claimed_at)) or
                    (automated_reply and ((current.ai_paused and not handoff_ack)
                                          or current.last_inbound_at != inbound_at)) or
                    (state == "ai_pending" and (current.needs_support or not messenger_model_authorized(cfg, current, ai_source)
                     or messenger_contact_ai_source(db, current, cfg) != ai_source))):
                if current_job and current_job.state == "drafting" and aware(current_job.updated_at) == aware(claimed_at):
                    current_job.state, current_job.error = "cancelled", "La conversación cambió antes del envío"
                if (not automated_reply and current_job and current_job.state == "sending"
                        and aware(current_job.updated_at) == aware(claimed_at)):
                    # No network send was attempted, so this is a confirmed failure.
                    current_job.state, current_job.error = "failed", "La ventana de Messenger finalizó antes del envío o el contacto no está disponible"
                    current_job.updated_at = utcnow()
                if automated_reply:
                    record_run(db, org_id=org_id, channel="messenger", source="cancelled",
                               intent=intent, started=started, db_ms=db_ms,
                               timings={**timings, **trace, "graph_calls": graph_calls + int(typing_started),
                                        "cancelled": True})
                return True
            # A busy model is not a failed conversation. Persist a bounded retry
            # before any profile write or Meta send, and release the DB lock.
            if strict and failed_ai and utcnow() - queued_at < QWEN_QUEUE_LIMIT:
                retry_state = None
                if timings.get("busy"):
                    retry_state = QWEN_BUSY_AFTER_REPAIR if previous_retry in (QWEN_REPAIR, QWEN_BUSY_AFTER_REPAIR) else QWEN_BUSY
                elif can_repair(previous_retry, repair_states=(QWEN_REPAIR, QWEN_BUSY_AFTER_REPAIR),
                                validation_rejected=trace.get("validation_rejected"), timings=timings,
                                model=cfg.galancito_local_model):
                    retry_state = QWEN_REPAIR
                if retry_state:
                    current_job.state, current_job.error, current_job.updated_at = "ai_pending", retry_state, utcnow()
                    record_run(db, org_id=org_id, channel="messenger", source="deferred",
                               intent=intent, started=started, db_ms=db_ms,
                               timings={**timings, **trace, "deferred": True, "graph_calls": graph_calls + int(typing_started)})
                    return True
            if structured_fragments:
                trace["semantic_updates"] = contextual.apply_declarations(db, current, declarations, model_led=strict)
                if trace["semantic_updates"]:
                    trace_unique_requirement(db, current, today=today(), remote_id=structured_fragments[-1].message_id)
                if not strict and failed_ai and decision and not requires_verified_details:
                    saved_facts = profile_facts(current, changed=facts["turn_changed"])
                    followup = (contextual.verified_followup(decision, saved_facts, structured_fragments)
                                if declarations else None)
                    if followup:
                        body, failed_ai = followup, False
                        trace["guided_followup"] = decision.q
                    elif (focus and saved_facts["turn_changed"] and decision.i == "intake" and decision.q == "none"
                          and contextual.is_declaration_turn(structured_fragments)):
                        followup = next_intake_reply(focus.body, saved_facts, prior_question)
                        if followup and acceptable_intake_draft(followup, saved_facts):
                            body, source, failed_ai = followup, "local", False
                            trace["verified_guidance"] = "saved_intake"
                if (not strict and failed_ai and not requested_handoff and not requires_verified_details
                        and focus and contextual.is_declaration_turn(structured_fragments)):
                    # New trades were already persisted independently of Qwen. A
                    # rejected draft should not pause a person merely because
                    # they added "Y eif" to an earlier occupational list.
                    # Confirm only facts linked to this exact inbound message.
                    new_trades = list(db.scalars(select(FacebookLeadTrade.trade).where(
                        FacebookLeadTrade.lead_id == current.id,
                        FacebookLeadTrade.source_remote_id == focus.remote_id,
                        FacebookLeadTrade.active.is_(True),
                    ).order_by(FacebookLeadTrade.trade).limit(5)))
                    if new_trades:
                        body = ("Perfecto, también anoté " + ", ".join(new_trades)
                                + " entre tus trabajos.")
                        source, failed_ai = "local_recovery", False
                        trace["verified_guidance"] = "saved_trade_confirmation"
                        trace["model_error"] = True
                    elif (current.team_available is True and
                          (current.profile_sources or {}).get("team_available", {}).get("message_id") == focus.remote_id):
                        # This exact inbound message confirms a team, not its size.
                        # Avoid human handoff when Qwen's draft fails, using only
                        # evidence recorded before the generation attempt.
                        if not current.work_communes:
                            body = ("Perfecto, anoté que cuentas con un equipo de trabajo. "
                                    "¿En qué comuna pueden trabajar?")
                        elif current.workers is None and not (current.profile_sources or {}).get(
                                "_declared_context", {}).get("crew_size", {}).get("value"):
                            body = ("Anoté que cuentas con un equipo de trabajo. "
                                    "¿Cuántas personas podrían trabajar contigo?")
                        else:
                            body = "Perfecto, quedó registrada la información sobre tu equipo de trabajo."
                        source, failed_ai = "local_recovery", False
                        trace["verified_guidance"] = "saved_team_confirmation"
                        trace["model_error"] = True
                if requested_handoff:
                    flag_for_human(db, current, "Solicitó atención humana")
            if (not strict and state == "ai_pending" and failed_ai and not requested_handoff and not requires_verified_details
                    and focus and not current.needs_support):
                recovery = continuity_reply(focus.body, profile_facts(current), prior_question)
                if recovery:
                    body, source, failed_ai = recovery, "local_recovery", False
                    trace["model_error"] = True
                    trace["verified_guidance"] = "conversation_clarification"
            if strict and (not strict_verified or body != selected_draft):
                # Last gate AFTER all intake/recovery branches, before any network send.
                failed_ai = True
                trace["qwen_only_verified"] = False
            trace["profile_fields_after"] = sorted(key for key, value in profile_facts(current).items() if value is not None and value != "" and value != [] and key != "turn_changed")
            if failed_ai:
                flag_for_human(db, current, "Galancito no obtuvo una respuesta confirmada; revisión pendiente")
                current_job.state, current_job.error = "cancelled", "Derivada a atención humana"
                record_run(db, org_id=org_id, channel="messenger", source="fallback",
                           intent=intent, started=started, db_ms=db_ms,
                           timings={**timings, **trace, "graph_calls": graph_calls + int(typing_started),
                                    "model_error": True, "human_review": True})
                return True
            if automated_reply:
                current_job.state, current_job.updated_at = "sending", utcnow()
        # Attribute the final text, not merely an earlier model invocation.
        # Verified guidance, handoff or recovery may replace a valid model draft.
        trace["model_draft_selected"] = bool(selected_provider and selected_draft == body)
        if trace["model_draft_selected"]:
            trace["reply_origin"] = selected_provider
        elif requested_handoff or handoff_ack:
            trace["reply_origin"] = "human_handoff"
        elif source == "knowledge" or trace.get("verified_guidance"):
            trace["reply_origin"] = "verified_guidance"
        elif source in {"fallback", "local_recovery"}:
            trace["reply_origin"] = "recovery"
        else:
            trace["reply_origin"] = "local_policy" if automated_reply else "manual"
        if simulated:
            result_id = "simulated-" + uuid4().hex
        else:
            graph_calls += 1
            if human_agent:
                result_id = graph_send(cfg.facebook_page_id, psid, body, cfg.facebook_page_token, human_agent=True)
            else:
                result_id = graph_send(cfg.facebook_page_id, psid, body, cfg.facebook_page_token)
    except HTTPError as exc:
        problem = meta_messenger_error(exc)
    except (URLError, TimeoutError, OSError, RuntimeError, ValueError) as exc:
        problem = "No se confirmó el envío (" + type(exc).__name__ + "). Verifica Messenger."
        uncertain = isinstance(exc, (URLError, TimeoutError, OSError))
    finally:
        outcome_at = utcnow()
        if typing_started:
            try:
                graph_calls += 1
                graph_sender_action(cfg.facebook_page_id, psid, "typing_off", cfg.facebook_page_token)
            except (HTTPError, URLError, TimeoutError, OSError, RuntimeError, ValueError):
                pass
    with session_factory.begin() as db:
        contact = db.get(FacebookLead, lead_id, with_for_update=True)
        row = db.get(FacebookChatMessage, job_id, with_for_update=True)
        if row is None:
            return True
        row.body = body[:1800]
        row.remote_id = result_id
        row.state = "sent" if result_id else ("uncertain" if uncertain else "failed")
        row.error, row.updated_at = problem, utcnow()
        if result_id and automated_reply and semantic_proposal and source == "ai":
            if contact is not None and contact.last_inbound_at == inbound_at and not contact.ai_paused:
                remember_confirmation(contact, semantic_proposal, body, result_id)
        if result_id and automated_reply and intake_question_fields(body) & {"contact_phone", "contact_email"}:
            if contact is not None and not contact.phone_requested_at:
                contact.phone_requested_at = utcnow()
        if automated_reply:
            record_run(db, org_id=org_id, channel="messenger", source=source,
                       intent=intent, started=started, db_ms=db_ms,
                       timings={**timings, **trace, "graph_calls": graph_calls, "outbound_queue_ms": outbound_queue_ms,
                                "conversation_ms": max(0, round((outcome_at - aware(inbound_at)).total_seconds() * 1000)),
                                "delivery_error": not bool(result_id), "model_error": bool(failed_ai or trace.get("model_error")),
                                "outbound_message_id": row.id})
        if automated_reply and not result_id:
            if contact:
                flag_for_human(db, contact,
                               "No se confirmó la entrega en Messenger; revisar antes de reintentar")
    return True


def _contextual_reply(session_factory, cfg, *, lead_id, job_id, inbound_at, claimed_at, org_id,
                      ai_source, simulated, context, grounding, fragments, facts, prior, allow_external,
                      verified_explanation=False):
    """Use the same inference and validation for real and simulated Messenger."""
    decision, declarations, timings = None, [], {}
    failure = "invalid_reply"
    def is_current(db):
        lead = db.get(FacebookLead, lead_id, populate_existing=True)
        job = db.get(FacebookChatMessage, job_id, populate_existing=True)
        return (lead and job and job.state == "drafting" and aware(job.updated_at) == aware(claimed_at)
                and lead.last_inbound_at == inbound_at and not (lead.ai_paused or lead.needs_support)
                and contextual.authorized(cfg, lead) and messenger_contact_ai_source(db, lead, cfg) == ai_source)

    if private_data(grounding):
        return (decision, declarations, None), "fallback", timings, "private_context"

    declarations = contextual.explicit_channel_declarations(fragments)
    hints = contextual.evidence_options(fragments)
    tentative_only = contextual.has_tentative_claim(fragments) and not contextual.latest_question(fragments)
    phases = ("attribution", "draft", "repair") if hints else ("draft", "repair")
    for phase in phases:
        # A third request must fit within the draft lease even at the maximum Ollama timeout.
        if phase == "repair" and (verified_explanation or (tentative_only and not declarations)
                                  or utcnow() - aware(claimed_at) >= DRAFT_LEASE - timedelta(seconds=75)):
            break
        revision = ("El primer borrador no fue utilizable. Retoma la última consulta. Si no puedes resolverla, "
                    "pregunta por un dato concreto del mismo tema. Evita repetir la pregunta anterior."
                    if phase == "repair" else "")
        repairing_intake = (phase == "repair" and decision and declarations
                            and decision.i in {"intake", "contact"} and contextual.is_declaration_turn(fragments))
        if repairing_intake:
            revision = ("La persona presentó sus datos y no hizo una consulta. "
                        "Pregunta por un solo dato profesional pendiente o reconoce lo que dijo "
                        "si no queda un tema aplicable. Conserva la intención de registro.")
        with session_factory.begin() as db:
            if not is_current(db):
                return (None, [], None), "fallback", timings, "superseded"
            try:
                if phase == "attribution":
                    selected = infer(db, lambda: contextual.request_attribution(fragments, hints))
                    candidate = None
                else:
                    policy = messenger_prompt_text(approved_coaching(db, org_id, "messenger"))
                    candidate = infer(db, lambda: contextual.request_turn(
                        context, fragments, revision=revision, policy=policy,
                        accepted=contextual.reconcile_declarations(declarations), facts=facts))
            except (RuntimeError, ValueError) as exc:
                failure = type(exc).__name__
                candidate, selected = None, []
            step = last_timings.get()
            totals = {metric: timings.get(metric, 0) + step.get(metric, 0)
                      for metric in ("local_model_calls", "input_tokens", "output_tokens")}
            timings = {**timings, **step, **totals}
        if failure == "RuntimeError":
            break
        if phase == "attribution":
            declarations = list(dict.fromkeys([
                *declarations, *contextual.supported_declarations(selected, fragments, prior=prior),
            ]))
            continue
        if candidate is None:
            continue
        if repairing_intake and candidate.i not in {"intake", "contact"}:
            continue
        proposed = contextual.supported_declarations(candidate.d, fragments, prior=prior)
        declarations = list(dict.fromkeys([*declarations, *proposed]))
        if decision is None:
            decision = candidate
        confirmed = contextual.reconcile_declarations(declarations)
        rejected = []
        answer = contextual.validated_reply(candidate, facts, confirmed, grounding, fragments, prior=prior, rejections=rejected)
        if rejected:
            failure = "draft_" + rejected[0]
        if candidate.i == "human":
            if any(wants_human(part.text) for part in fragments):
                return (candidate, confirmed, answer), "ai", timings, None
            decision = None
            continue
        if answer and (not needs_external_help(answer) or (candidate.i == "clarification" and candidate.q == "other"
                                                            and "?" in answer)):
            return (candidate, confirmed, answer), "ai", timings, None

    confirmed = contextual.reconcile_declarations(declarations)
    if allow_external and not (simulated or verified_explanation or tentative_only) and ai_source == "team":
        with session_factory.begin() as db:
            if is_current(db) and messenger_external_fallback_enabled(db, org_id, cfg):
                try:
                    answer = infer(db, lambda: orchestrated_text(
                        db, org_id, task="messenger", instructions=REPLY_INSTRUCTIONS + "\n" + contextual.CONVERSATION_GUIDANCE,
                        prompt=grounding, max_output_tokens=160), org_id=org_id)
                except (AIServiceError, RuntimeError, ValueError):
                    answer = None
                timings["external_model_calls"] = last_timings.get().get("external_model_calls", 0)
                if answer and 0 < len(answer.strip()) <= 240:
                    draft = contextual.Turn(d=[], i="question", q="other" if "?" in answer else "none", r=answer)
                    answer = contextual.validated_reply(draft, facts, confirmed, grounding, fragments, prior=prior)
                    if not needs_external_help(answer):
                        return (decision, confirmed, answer), "external", timings, failure
    return (decision, confirmed, None), "fallback", timings, failure
