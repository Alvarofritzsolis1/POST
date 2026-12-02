"""Master contract: mocked model/Meta integration tests, not real model evaluation."""
from datetime import timedelta
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import utcnow
from app.facebook_crm_models import FacebookChatMessage, FacebookLead
from app import facebook_chat_worker as worker
from app import galancito_contextual as contextual
from test_facebook_crm import network, enable_messaging, incoming, no_real_meta_sender_actions


def configure(n, monkeypatch, *, authorized=True):
    org_id = enable_messaging(n, monkeypatch)
    for key, value in {
        "FACEBOOK_AI_ENABLED": "true",
        "FACEBOOK_AI_PROVIDER": "ollama",
        "GALANCITO_LOCAL_AI_ENABLED": "true",
        "GALANCITO_CONTEXTUAL_MESSENGER_ENABLED": "true",
        "FACEBOOK_QWEN_MASTER_ENABLED": "true",
        "FACEBOOK_LOCAL_PROCESSING_AUTHORIZED": str(authorized).lower(),
    }.items():
        monkeypatch.setenv(key, value)
    settings.cache_clear()
    return org_id


def ready_job(n):
    with n["Session"].begin() as db:
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.state == "ai_pending"))
        assert job is not None
        assert job.ai_generated
        job.updated_at = utcnow() - timedelta(seconds=2)
        return job.id


@pytest.mark.parametrize("mode", ["valid", "failed", "missing_telemetry", "wrong_model", "attribution_only"])
def test_master_webhook_and_delivery_gate(network, monkeypatch, mode):
    n = network
    configure(n, monkeypatch)
    sent, calls = [], []
    monkeypatch.setattr(worker, "graph_send", lambda *a: sent.append(a[2]) or "synthetic-master-response")
    def synthetic_model(*args, **kwargs):
        calls.append(kwargs["fragments"])
        if mode == "failed":
            return (None, [], None), "fallback", {}, "synthetic_failure"
        reply = "Hola, gracias por escribirnos."
        decision = contextual.Turn(d=[], i="greeting", q="none", r=reply)
        timings = {"local_model_calls": 1, "output_tokens": 12,
                   "draft_model": "qwen3.5:2b-q4_K_M" if mode == "valid" else "other",
                   "draft_local_model_calls": 1, "draft_output_tokens": 12} if mode in {"valid", "wrong_model"} else (
                   {"local_model_calls": 1, "output_tokens": 12} if mode == "attribution_only" else {})
        return (decision, [], reply), "ai", timings, None
    monkeypatch.setattr(worker, "_contextual_reply", synthetic_model)
    assert incoming(n, "Hola", "master-hello").status_code == 200
    ident = ready_job(n)
    assert worker.process_chat_next(n["Session"])
    assert len(calls) == 1
    with n["Session"]() as db:
        job = db.get(FacebookChatMessage, ident)
        if mode == "valid":
            assert job.state == "sent"
            assert len(sent) == 1 and "gracias" in sent[0].lower()
        else:
            assert job.state == "cancelled"
            assert not sent
            assert db.get(FacebookLead, job.lead_id).needs_support


def test_master_never_grants_local_authorization(network, monkeypatch):
    n = network
    configure(n, monkeypatch, authorized=False)
    assert incoming(n, "Hola", "master-no-authorization").status_code == 200
    with n["Session"]() as db:
        lead = db.scalar(select(FacebookLead))
        assert not lead.ai_consent
        assert lead.needs_support and lead.ai_paused
        assert not db.scalar(select(FacebookChatMessage.id).where(
            FacebookChatMessage.direction == "outbound"))


def test_master_blocks_legacy_pending_template(network, monkeypatch):
    n = network
    configure(n, monkeypatch)
    assert incoming(n, "Hola", "master-legacy").status_code == 200
    ident = ready_job(n)
    with n["Session"].begin() as db:
        job = db.get(FacebookChatMessage, ident)
        job.state = "pending"
        job.body = "¿Qué trabajo era el aviso?"
        job.ai_generated = False
    monkeypatch.setattr(worker, "graph_send", lambda *a: pytest.fail("Canned message escaped"))
    assert worker.process_chat_next(n["Session"])
    with n["Session"]() as db:
        assert db.get(FacebookChatMessage, ident).state == "cancelled"


def test_master_busy_retries_are_bounded_without_sending_or_pausing(network, monkeypatch):
    n = network
    configure(n, monkeypatch)
    assert incoming(n, "Hola", "master-busy").status_code == 200
    ident = ready_job(n)
    calls = []
    def busy(*args, **kwargs):
        calls.append(1)
        return (None, [], None), "fallback", {"busy": True}, "RuntimeError"
    monkeypatch.setattr(worker, "_contextual_reply", busy)
    monkeypatch.setattr(worker, "graph_send", lambda *a: pytest.fail("No draft may be sent"))
    for marker in worker.MASTER_BUSY_RETRIES:
        assert worker.process_chat_next(n["Session"])
        with n["Session"]() as db:
            job = db.get(FacebookChatMessage, ident)
            assert job.state == "ai_pending" and job.error == marker
            assert not db.get(FacebookLead, job.lead_id).ai_paused
        assert not worker.process_chat_next(n["Session"])
        with n["Session"].begin() as db:
            db.get(FacebookChatMessage, ident).updated_at = utcnow() - timedelta(seconds=6)
    assert worker.process_chat_next(n["Session"])
    assert len(calls) == 3
    with n["Session"]() as db:
        job = db.get(FacebookChatMessage, ident)
        assert job.state == "cancelled"
        assert db.get(FacebookLead, job.lead_id).needs_support


@pytest.mark.parametrize("answer, expected", [
    ("El monto y la forma de pago se acuerdan con quien contrata.", True),
    ("Consulta el monto y la modalidad de pago con el equipo encargado.", True),
    ("Pagamos por avance, confirma el monto y la forma de pago.", False),
    ("El monto es 500 y la forma de pago se acuerda.", False),
    ("¿Qué oficio haces?", False),
])
def test_master_payment_reply_must_be_grounded(answer, expected):
    assert contextual.safe_payment_reply(answer) is expected


def test_master_repair_names_rejected_tentative_constraint():
    assert "pendiente de confirmar" in contextual.master_repair_instruction("draft_tentative_claim")


@pytest.mark.parametrize("message, trade", [
    ("Buenas, les hablo por la publicación de gasfitería", "gasfitería"),
    ("Buenas corazón, les hablo por el aviso de contratista de pintura", "pintura"),
])
def test_notice_trade_cannot_be_saved_as_personal_trade(message, trade):
    part = contextual.Fragment("notice", utcnow(), message)
    declaration = contextual.Declaration(f="trade", v=trade, e=trade)
    assert contextual.supported_declarations([declaration], (part,)) == []


def test_payment_confirmation_question_is_not_a_confirmed_term():
    assert contextual.safe_payment_reply("Consulta el monto y la forma de pago; confirma si se paga por avance.")
    assert not contextual.safe_payment_reply("La obra es por jornada; consulta el monto y la forma de pago.")


def test_advert_role_clarification_is_not_an_unanswered_question():
    part = contextual.Fragment("advert", utcnow(), "Buenas, les hablo por el aviso de contratista de pintura")
    facts = {"declared_context": {"notice_trade": "Pintura"}, "interest_type": "unknown"}
    draft = contextual.Turn(d=[], i="clarification", q="role",
        r="Gracias por escribir por el aviso de pintura. ¿Ofreces servicios de pintura como contratista?")
    assert contextual.validated_reply(draft, facts, [], part.text, (part,), master=True)
    # A direct question still has to be answered, not redirected into intake.
    question = contextual.Fragment("question", utcnow(), "¿Cuánto pagan por metro?")
    bad = contextual.Turn(d=[], i="intake", q="role", r="¿Ofreces servicios de pintura como contratista?")
    assert contextual.validated_reply(bad, facts, [], part.text, (question,), master=True) is None


def test_master_general_payment_depends_question_has_guidance():
    from app.galancito_triage import payment_guidance
    assert "monto y la forma de pago" in payment_guidance("¿De qué depende el pago?")


@pytest.mark.parametrize("reply", [
    "Ser contratista significa que puedes ofrecer tus servicios y cobras por tu",
    "Paga primero una comisión.",
    "Soy Galancito, asistente virtual de GALANT. Hola.",
    "¿Cuál obra viste? ¿En qué comuna puedes trabajar?",
])
def test_master_never_rewrites_or_delivers_incomplete_model_text(reply):
    part = contextual.Fragment("question", utcnow(), "¿Qué significa ser contratista?")
    draft = contextual.Turn(d=[], i="question", q="none", r=reply)
    assert contextual.validated_reply(draft, {}, [], part.text, (part,), master=True) is None


def test_master_contact_ack_cannot_contradict_saved_contact():
    goal = ("Confirmar recepción", ["contact"], ["none"], "whatsapp")
    bad = contextual.Turn(d=[], i="contact", q="none",
        r="Gracias por dejar tu WhatsApp. No necesito el número, pero dime qué aviso viste.")
    good = contextual.Turn(d=[], i="contact", q="none",
        r="Gracias por dejar tu WhatsApp. Podemos orientarte sobre el aviso.")
    assert contextual.master_response_issue(bad, {}, goal) == "response_goal"
    assert contextual.master_response_issue(good, {}, goal) is None


def test_master_location_does_not_accept_unrelated_questions():
    goal = ("Identificar obra", ["clarification"], ["other"], "location")
    bad = contextual.Turn(d=[], i="clarification", q="other", r="¿En qué comuna puedes trabajar?")
    good = contextual.Turn(d=[], i="clarification", q="other", r="¿Cuál obra viste en el aviso?")
    assert contextual.master_response_issue(bad, {}, goal) == "response_goal"
    assert contextual.master_response_issue(good, {}, goal) is None


def test_master_advert_uses_current_notice_not_stale_profile():
    goal = ("Identificar el aviso", ["clarification"], ["role"], "advert", "gasfitería")
    draft = contextual.Turn(d=[], i="clarification", q="role",
        r="Gracias por el aviso de gasfitería. ¿Ofreces servicios de gasfitería como contratista?")
    stale = {"declared_context": {"notice_trade": "Pintura"}}
    assert contextual.master_response_issue(draft, {}, goal) is None
    assert contextual.master_response_issue(draft, stale, goal) is None
    wrong = draft.model_copy(update={"r": "Gracias por el aviso de pintura. ¿Buscas empleo?"})
    assert contextual.master_response_issue(wrong, stale, goal) == "response_goal"


def test_master_repair_preserves_objective_and_rejection_in_model_instructions(monkeypatch):
    import json
    captured = {}
    def model(instructions, prompt, limit, **kwargs):
        captured.update(instructions=instructions, schema=kwargs["response_format"])
        return json.dumps({"d": {}, "i": "question", "q": "none", "r": "Puedes seguir por este chat."})
    monkeypatch.setattr(contextual, "generate_local_text", model)
    goal = ("Explica el canal disponible.", ["question"], ["none"], "chat")
    revision = contextual.master_repair_instruction("draft_unlabeled_question", response_goal=goal)
    part = contextual.Fragment("channel", utcnow(), "¿Cuál es su correo?")
    result = contextual.request_turn("Contexto verificado", (part,), revision=revision,
                                     master=True, response_goal=goal)
    assert result.r == "Puedes seguir por este chat."
    assert revision in captured["instructions"]
    assert captured["schema"]["properties"]["q"]["enum"] == ["none"]
    assert "sin preguntas" in revision
    assert "segunda persona" in contextual.master_repair_instruction("draft_wrong_speaker")


def test_master_explanation_does_not_inject_unrelated_channel():
    from app.galancito_intake import clarification_reply
    reference = clarification_reply("¿Qué significa ser contratista independiente?")
    goal = contextual.master_explanation_goal(reference)
    assert goal[3] == "explanation"
    assert "correo" not in goal[0] and "chat" not in goal[0]
    channel = contextual.master_explanation_goal(clarification_reply("No uso correo"))
    assert channel[3] == "chat" and "chat" in channel[0]


@pytest.mark.parametrize("message, channel, reply", [
    ("Me sirve más el guasap", "whatsapp", "Entiendo, prefieres WhatsApp para coordinar."),
    ("Me sirve el correo", "email", "Entiendo, prefieres el correo para coordinar."),
])
def test_master_channel_preference_is_not_a_new_intake_question(message, channel, reply):
    part = contextual.Fragment("preference", utcnow(), message)
    goal = contextual.master_channel_goal((part,))
    assert goal[2] == ["none"] and goal[4] == channel
    draft = contextual.Turn(d=[], i="contact", q="none", r=reply)
    assert contextual.master_response_issue(draft, {}, goal) is None
    bad = contextual.Turn(d=[], i="contact", q="area", r="¿En qué comuna puedes trabajar?")
    assert contextual.master_response_issue(bad, {}, goal) == "response_goal"
    question = contextual.Fragment("question", utcnow(), "¿Cuál es el correo?")
    assert contextual.master_channel_goal((question,)) is None
    assert contextual.master_channel_goal((question, part)) is None


def test_master_generic_repair_does_not_force_pending_intake(monkeypatch):
    import json
    captured = {}
    part = contextual.Fragment("work", utcnow(), "Trabajo como pintor.")
    accepted = [("trade", "Pintura", part)]
    facts = {"specialty": "Pintura", "interest_type": "service_offer", "workers": 1}
    def model(instructions, prompt, limit, **kwargs):
        captured.update(instructions=instructions, schema=kwargs["response_format"])
        return json.dumps({"d": {}, "i": "intake", "q": "none",
                           "r": "Entiendo, ofreces servicios de pintura."})
    monkeypatch.setattr(contextual, "generate_local_text", model)
    revision = contextual.master_repair_instruction("draft_wrong_speaker")
    result = contextual.request_turn("Contexto profesional", (part,), revision=revision,
                                     accepted=accepted, facts=facts, master=True)
    assert result.q == "none"
    assert "none" in captured["schema"]["properties"]["q"]["enum"]
    assert revision in captured["instructions"]
