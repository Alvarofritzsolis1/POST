from app.config import Settings
from app.facebook_ai import messenger_ai_source, messenger_external_fallback_selected, qwen_only_messenger
from app.galancito_qwen_only import verified_qwen_reply
from app.galancito_model_config import QWEN_2B

def test_strict_disables_external_even_if_configured():
    cfg = Settings(facebook_qwen_only=True, facebook_ai_enabled=True,
                   facebook_ai_provider="openai", facebook_ai_api_key="test")
    assert qwen_only_messenger(cfg)
    assert messenger_ai_source(None, "org", cfg) == "disabled"
    assert not messenger_external_fallback_selected(None, "org", cfg)
    cfg = cfg.model_copy(update={"facebook_ai_provider": "ollama", "galancito_local_ai_enabled": True})
    assert messenger_ai_source(None, "org", cfg) == "ollama"

def test_final_reply_requires_real_qwen_stop_and_tokens():
    timings = {"response_model": QWEN_2B, "local_model_calls": 1, "output_tokens": 12, "done_reason": "stop"}
    text = "Hola, gracias por escribir."
    assert verified_qwen_reply(text, "Hola", timings, {})
    for patch in ({"response_model": "other"}, {"output_tokens": 0}, {"done_reason": "length"}, {"external_model_calls": 1}):
        assert not verified_qwen_reply(text, "Hola", {**timings, **patch}, {})
    assert not verified_qwen_reply("Ya estás contratado.", "Hola", timings, {})
    assert not verified_qwen_reply("El pago es 300000 pesos.", "Hola", timings, {})

def test_hyper_activates_strict_messenger():
    assert qwen_only_messenger(Settings(galancito_hyper_power=True))

# End-to-end worker contract with synthetic Meta and Ollama. No real messages.
import json
from datetime import timedelta
from app.models import utcnow
from sqlalchemy import select
from app.config import settings
from app.facebook_crm_models import FacebookChatMessage, FacebookLead
from app.facebook_chat_worker import process_chat_next
from app import galancito_local
from test_facebook_crm import enable_messaging, incoming
from test_network import network
import pytest

@pytest.mark.parametrize("model_ok", [True, False])
def test_greeting_is_never_delivered_as_python_template(network, monkeypatch, model_ok):
    enable_messaging(network, monkeypatch)
    for key, value in {
        "FACEBOOK_AI_ENABLED": "true", "FACEBOOK_AI_PROVIDER": "ollama",
        "FACEBOOK_LOCAL_PROCESSING_AUTHORIZED": "true", "GALANCITO_LOCAL_AI_ENABLED": "true",
        "FACEBOOK_QWEN_ONLY": "true", "GALANCITO_CONTEXTUAL_MESSENGER_ENABLED": "false",
    }.items():
        monkeypatch.setenv(key, value)
    settings.cache_clear()
    text = "Hola, un gusto saludarte."
    calls, sends = [], []
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n):
            return json.dumps({"model": QWEN_2B, "done_reason": "stop",
                "eval_count": 32, "prompt_eval_count": 20, "message": {"content": json.dumps({"d": {}, "i": "greeting", "q": "none", "r": text})}}).encode()
    def open_mock(req, timeout):
        calls.append(json.loads(req.data))
        if not model_ok:
            raise OSError("synthetic unavailable")
        return Reply()
    monkeypatch.setattr(galancito_local._opener, "open", open_mock)
    monkeypatch.setattr(galancito_local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr("app.facebook_chat_worker.graph_sender_action", lambda *a, **kw: None)
    monkeypatch.setattr("app.facebook_chat_worker.graph_send",
                        lambda page, psid, body, token, **kw: sends.append(body) or "test-qwen-mid")
    assert incoming(network, text="Hola", mid="qwen-only-greeting").status_code == 200
    with network["Session"].begin() as db:
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        assert job.state == "ai_pending"
        job.updated_at = utcnow() - timedelta(seconds=4)
    assert process_chat_next(network["Session"])
    assert calls
    assert all(call["model"] == QWEN_2B for call in calls)
    assert sends == ([text] if model_ok else [])
    with network["Session"]() as db:
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        assert job.state == ("sent" if model_ok else "cancelled")
    settings.cache_clear()


def test_model_led_profile_is_written_only_after_qwen(network, monkeypatch):
    enable_messaging(network, monkeypatch)
    for key, value in {
        "FACEBOOK_AI_ENABLED": "true", "FACEBOOK_AI_PROVIDER": "ollama",
        "FACEBOOK_LOCAL_PROCESSING_AUTHORIZED": "true", "GALANCITO_LOCAL_AI_ENABLED": "true",
        "FACEBOOK_QWEN_ONLY": "true",
    }.items():
        monkeypatch.setenv(key, value)
    settings.cache_clear()
    text = "Gracias maestro. ¿En qué comuna puedes trabajar?"
    output = {"d": {"trade": ["gasfiter"], "experience": "12 años"}, "i": "intake", "q": "area", "r": text}
    calls, sends = [], []
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n):
            return json.dumps({"model": QWEN_2B, "done_reason": "stop",
                "eval_count": 90, "prompt_eval_count": 200, "message": {"content": json.dumps(output)}}).encode()
    def open_mock(req, timeout):
        calls.append(json.loads(req.data))
        return Reply()
    monkeypatch.setattr(galancito_local._opener, "open", open_mock)
    monkeypatch.setattr(galancito_local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr("app.facebook_chat_worker.graph_sender_action", lambda *a, **kw: None)
    monkeypatch.setattr("app.facebook_chat_worker.graph_send",
                        lambda page, psid, body, token, **kw: sends.append(body) or "test-qwen-profile-mid")
    assert incoming(network, text="Soy gasfiter, llevo 12 años trabajando", mid="qwen-only-profile").status_code == 200
    with network["Session"].begin() as db:
        lead = db.scalar(select(FacebookLead))
        assert not lead.specialty
        assert not lead.experience
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        job.updated_at = utcnow() - timedelta(seconds=4)
    assert process_chat_next(network["Session"])
    assert len(calls) == 1
    assert sends == [text]
    with network["Session"]() as db:
        lead = db.scalar(select(FacebookLead))
        assert lead.specialty
        assert lead.experience == "12 años"
        assert lead.profile_sources["experience"]["message_id"] == "qwen-only-profile"
    settings.cache_clear()


def test_busy_qwen_defers_without_sending_or_pausing(network, monkeypatch):
    enable_messaging(network, monkeypatch)
    for key, value in {
        "FACEBOOK_AI_ENABLED": "true", "FACEBOOK_AI_PROVIDER": "ollama",
        "FACEBOOK_LOCAL_PROCESSING_AUTHORIZED": "true", "GALANCITO_LOCAL_AI_ENABLED": "true",
        "FACEBOOK_QWEN_ONLY": "true",
    }.items():
        monkeypatch.setenv(key, value)
    settings.cache_clear()
    sends = []
    def busy(*a, **kw):
        galancito_local.last_timings.set({"busy": True})
        raise RuntimeError("Galancito está ocupado")
    monkeypatch.setattr("app.facebook_chat_worker.infer", busy)
    monkeypatch.setattr("app.facebook_chat_worker.graph_sender_action", lambda *a, **kw: None)
    monkeypatch.setattr("app.facebook_chat_worker.graph_send", lambda *a, **kw: sends.append(a))
    assert incoming(network, text="Hola", mid="qwen-busy").status_code == 200
    with network["Session"].begin() as db:
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        job.updated_at = utcnow() - timedelta(seconds=4)
    assert process_chat_next(network["Session"])
    with network["Session"]() as db:
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        lead = db.scalar(select(FacebookLead))
        assert job.state == "ai_pending"
        assert job.error == "qwen_temporarily_busy"
        assert not lead.ai_paused and not lead.needs_support
    assert not process_chat_next(network["Session"])
    assert not sends
    settings.cache_clear()


# RC2: spelling aids cannot become a second semantic author or fabricate quotes.
from app.galancito_chilean import evidence_cues
from app.galancito_contextual import Declaration, Fragment, supported_declarations

@pytest.mark.parametrize("message, field, value, expected", [
    ("soi gasfiter", "trade", "gasfiter", True),
    ("no soi gasfiter", "trade", "gasfiter", False),
    ("mi ermano es gasfiter", "trade", "gasfiter", False),
    ("qizas ago pintura", "trade", "pintura", False),
    ("nose si ago pintura", "trade", "pintura", False),
    ("travajo en Temuco", "area", "Temuco", True),
    ("bibo en Temuco", "area", "Temuco", False),
    ("bibo en Temuco", "origin", "Temuco", True),
])
def test_rc2_literal_spelling_and_attribution(message, field, value, expected):
    fragment = Fragment("synthetic", utcnow(), message)
    proposal = Declaration(f=field, v=value, e=value)
    assert bool(supported_declarations([proposal], (fragment,), model_led=True)) is expected

def test_rc2_normalization_preserves_negation_numbers_and_unknown_words():
    assert evidence_cues("no soi 12 en Zzz") == "no soy 12 en zzz"
    assert evidence_cues("conosco 5 maestros") == "conozco 5 maestros"

def test_rc2_no_persistence_from_truncated_batch_or_invented_quote():
    complete = Fragment("a", utcnow(), "soi gasfiter")
    partial = Fragment("b", utcnow(), "travajo en Temuco", complete=False)
    proposal = Declaration(f="trade", v="gasfiter", e="gasfiter")
    assert not supported_declarations([proposal], (complete, partial), model_led=True)
    assert not supported_declarations([Declaration(f="trade", v="gasfiter", e="soy gasfiter")],
                                      (complete,), model_led=True)


def test_exclusive_omitted_messages_mark_whole_batch_incomplete():
    from types import SimpleNamespace
    from app.galancito_contextual import current_fragments
    rows = [SimpleNamespace(direction="inbound", consent_decision=None,
                            remote_id=str(i), body="Soy gasfiter", created_at=utcnow())
            for i in range(14)]
    fragments = current_fragments(rows, model_led=True)
    assert len(fragments) == 12
    assert any(not part.complete for part in fragments)
    assert not supported_declarations([Declaration(f="trade", v="gasfiter", e="gasfiter")],
                                      fragments, model_led=True)


@pytest.mark.parametrize("finish", ["stop", "length"])
def test_qwen_truncation_retries_once_without_partial_delivery(network, monkeypatch, finish):
    enable_messaging(network, monkeypatch)
    for key, value in {
        "FACEBOOK_AI_ENABLED": "true", "FACEBOOK_AI_PROVIDER": "ollama",
        "FACEBOOK_LOCAL_PROCESSING_AUTHORIZED": "true", "GALANCITO_LOCAL_AI_ENABLED": "true",
        "FACEBOOK_QWEN_ONLY": "true",
    }.items():
        monkeypatch.setenv(key, value)
    settings.cache_clear()
    calls, sends = [], []
    text = "Gracias maestro. ¿En qué comuna puedes trabajar?"
    class Reply:
        def __init__(self, result): self.result = result
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n): return json.dumps(self.result).encode()
    def open_mock(req, timeout):
        payload = json.loads(req.data)
        calls.append(payload["options"]["num_predict"])
        complete = len(calls) == 2 and finish == "stop"
        ids = []
        if complete:
            options = payload["messages"][1]["content"].split("Citas candidatas [ID,mensaje,campo,valor,cita]; no son hechos guardados: ", 1)[1].split("\n", 1)[0]
            ids = [row[0] for row in json.loads(options) if row[2] in {"trade", "experience"}]
            assert len(ids) == 2
        output = json.dumps({"d": ids, "i": "intake", "q": "area", "r": text}) if complete else '{"d":'
        return Reply({"model": QWEN_2B, "done_reason": "stop" if complete else "length",
                      "eval_count": 90, "prompt_eval_count": 200, "message": {"content": output}})
    monkeypatch.setattr(galancito_local._opener, "open", open_mock)
    monkeypatch.setattr(galancito_local, "available_memory_mb", lambda: 8192)
    monkeypatch.setattr("app.facebook_chat_worker.graph_sender_action", lambda *a, **kw: None)
    monkeypatch.setattr("app.facebook_chat_worker.graph_send",
                        lambda page, psid, body, token, **kw: sends.append(body) or "test-qwen-repair-mid")
    assert incoming(network, text="Soy gasfiter, llevo 12 años trabajando", mid="qwen-repair").status_code == 200
    def age_job():
        with network["Session"].begin() as db:
            job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
            job.updated_at = utcnow() - timedelta(seconds=4)
    age_job()
    assert process_chat_next(network["Session"])
    assert calls == [512] and not sends
    with network["Session"]() as db:
        lead = db.scalar(select(FacebookLead))
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        assert not lead.specialty and not lead.experience
        assert job.state == "ai_pending" and job.error == "qwen_repair_once"
        assert not lead.ai_paused
    age_job()
    assert process_chat_next(network["Session"])
    assert calls == [512, 1024]
    assert sends == ([text] if finish == "stop" else [])
    with network["Session"]() as db:
        lead = db.scalar(select(FacebookLead))
        job = db.scalar(select(FacebookChatMessage).where(FacebookChatMessage.direction == "outbound"))
        assert job.state == ("sent" if finish == "stop" else "cancelled")
        assert (lead.experience == "12 años") is (finish == "stop")
    assert not process_chat_next(network["Session"])
    settings.cache_clear()


@pytest.mark.parametrize("message,accepted", [
    ("ya no hago pintura", True),
    ("no soi pintor", True),
    ("dejé de hacer pintura", True),
    ("mi ermano ya no hace pintura", False),
    ("quizás deje de hacer pintura", False),
    ("¿ya no hago pintura?", False),
    ("soy pintor", False),
])
def test_exclusive_trade_retraction_requires_explicit_own_statement(message, accepted):
    from app.galancito_contextual import Fragment, Declaration, supported_declarations
    value = "pintor" if "pintor" in message else "pintura"
    fragment = Fragment("test", utcnow(), message)
    declaration = Declaration(f="trade_remove", v=value, e=value)
    assert bool(supported_declarations([declaration], (fragment,), model_led=True)) is accepted


def test_exclusive_trade_retraction_preserves_manual_trade_and_clears_primary(network, monkeypatch):
    from app.galancito_contextual import Fragment, apply_declarations
    from app.galancito_links import record_manual_trade
    from app.facebook_crm_models import FacebookLeadTrade
    enable_messaging(network, monkeypatch)
    assert incoming(network, text="Hola", mid="rc22-memory").status_code == 200
    now = utcnow()
    with network["Session"].begin() as db:
        lead = db.scalar(select(FacebookLead))
        lead.specialty = ""
        apply_declarations(db, lead, [("trade", "pintura", Fragment("a", now, "hago pintura"))], model_led=True)
        db.flush()
        assert lead.specialty_source == "message"
        assert lead.specialty
        record_manual_trade(db, lead, "carpintería", None)
        db.flush()
        later = now + timedelta(seconds=2)
        assert apply_declarations(db, lead, [("trade_remove", "pintura",
            Fragment("b", later, "ya no hago pintura"))], model_led=True)
        db.flush()
        active = list(db.scalars(select(FacebookLeadTrade).where(
            FacebookLeadTrade.lead_id == lead.id, FacebookLeadTrade.active.is_(True))))
        assert len(active) == 1 and active[0].source == "manual"
        assert lead.specialty == active[0].trade
        assert not apply_declarations(db, lead, [("trade_remove", "carpintería",
            Fragment("c", later + timedelta(seconds=2), "ya no hago carpintería"))], model_led=True)


@pytest.mark.parametrize("reply,facts,topic,expected", [
    ("Entendido. ¿Sigues trabajando en la misma comuna?", {}, "area", "unknown_reference_area"),
    ("¿Sigues trabajando en la misma comuna?", {"work_communes":["Temuco"]}, "area", None),
    ("¿Sigues trabajando en la misma comuna?", {"declared_context":{"declared_origin":"Temuco"}}, "area", "unknown_reference_area"),
    ("¿En qué comuna estás buscando trabajo?", {}, "area", "unconfirmed_employment"),
    ("¿En qué comuna estás buscando trabajo?", {"interest_type":"employment"}, "area", None),
    ("¿En qué comuna puedes trabajar?", {}, "area", None),
    ("Gracias por avisarme, maestro.", {}, "none", None),
    ("Ya actualicé tu ficha.", {}, "none", "premature_write_claim"),
    ("¿Sigues con tu cuadrilla?", {}, "team", "unknown_reference_team"),
    ("¿Cuál es tu nombre?", {"name_opt_out":True}, "name", "protected_question_name"),
])
def test_master_no_assumptions(reply, facts, topic, expected):
    from app.galancito_profile_state import presupposition_codes
    codes = presupposition_codes(reply, facts, [], question_field=topic)
    if expected:
        assert expected in codes
    else:
        assert codes == []

def test_master_distinguishes_unknown_false_and_stale():
    from datetime import date
    from app.galancito_profile_state import profile_state
    facts = {"team_available":False, "availability":"mañana",
             "declaration_dates":{"availability":"2026-12-01"},
             "field_states":{"experience":"ambiguo"}, "manual_fields":["work_communes"],
             "work_communes":["Temuco"], "contact_declined":True}
    result = profile_state(facts, today=date(2026,12,9))
    assert result["team"] == "known"
    assert result["availability"] == "stale"
    assert result["experience"] == "uncertain"
    assert result["area"] == "protected"
    assert result["origin"] == "unknown"
    assert result["contact"] == "declined"

def test_master_rejects_invented_baseline_even_for_clarification():
    from app.galancito_contextual import Turn, Fragment, validated_reply
    fragment = Fragment("m", utcnow(), "Maestro ya no hago pintura ahora me dedico a carpinteria")
    decision = Turn(d=[], i="clarification", q="area", r="¿Sigues trabajando en la misma comuna?")
    reasons = []
    assert validated_reply(decision, {}, [], fragment.text, (fragment,), model_led=True,
                           rejections=reasons) is None
    assert "unknown_reference_area" in reasons


def test_historical_recall_never_includes_current_or_assistant_messages():
    from types import SimpleNamespace
    from app.galancito_historical_recall import relevant_history
    def msg(direction, body):
        return SimpleNamespace(direction=direction, body=body, consent_decision=None)
    rows = [msg("inbound", "Pintura exterior presupuesto actual"),
            msg("outbound", "Respuesta anterior")]
    rows += [msg("inbound", "Otro asunto")] * 5
    rows += [msg("outbound", "Pintura exterior presupuesto inventado"),
             msg("inbound", "Pintura exterior requiere andamios"),
             msg("inbound", "Mi nombre pintura exterior")]
    fragments = (Fragment("m", utcnow(), rows[0].body),)
    assert relevant_history(rows, fragments) == ["Pintura exterior requiere andamios"]


@pytest.mark.parametrize("message,topic,evidence,accepted", [
    ("Ya no estoy disponible", "availability", "Ya no estoy disponible", True),
    ("Mi hermano ya no está disponible", "availability", "ya no estoy disponible", False),
    ("¿Ya no estoy disponible?", "availability", "Ya no estoy disponible", False),
    ("Quizás ya no estoy disponible", "availability", "ya no estoy disponible", False),
    ("Ya no sé cuántos somos", "crew", "Ya no sé cuántos somos", True),
    ("Retiro mis comunas de trabajo", "area", "Retiro mis comunas de trabajo", True),
    ("Retiro mi preferencia de contacto", "channel", "Retiro mi preferencia de contacto", True),
    ("Ya no estoy disponible", "crew", "Ya no estoy disponible", False),
])
def test_hyper_explicit_withdrawal_evidence(message, topic, evidence, accepted):
    proposal = Declaration(f="withdraw", v=topic, e=evidence)
    assert bool(supported_declarations([proposal], (Fragment("withdraw", utcnow(), message),),
                                      model_led=True)) is accepted

def test_hyper_withdrawal_respects_manual_and_newer_data(network, monkeypatch):
    from app.galancito_contextual import apply_declarations
    from app.galancito_memory import note_profile_sources
    enable_messaging(network, monkeypatch)
    assert incoming(network, text="Hola", mid="withdraw-test").status_code == 200
    now = utcnow()
    with network["Session"].begin() as db:
        lead = db.scalar(select(FacebookLead))
        lead.availability = "lunes"
        note_profile_sources(lead, ["availability"], source="manual", at=now)
        fragment = Fragment("w", now + timedelta(seconds=2), "Ya no estoy disponible")
        assert apply_declarations(db, lead, [("withdraw", "availability", fragment)], model_led=True) == 0
        assert lead.availability == "lunes"
        note_profile_sources(lead, ["availability"], source="message", at=now + timedelta(seconds=3))
        assert apply_declarations(db, lead, [("withdraw", "availability", fragment)], model_led=True) == 0
        note_profile_sources(lead, ["availability"], source="message", at=now)
        assert apply_declarations(db, lead, [("withdraw", "availability", fragment)], model_led=True) == 1
        assert lead.availability == ""
        assert lead.profile_sources["availability"]["state"] == "retirado_por_usuario"


def test_strict_learning_diagnostics_are_not_quality_grades():
    from types import SimpleNamespace
    from app.galancito_supervised_diagnostics import summarize_strict_runs
    runs = [SimpleNamespace(timings={"semantic_owner":"qwen", "deferred":True, "validation_codes":["unknown_reference_area"]}),
            SimpleNamespace(timings={"semantic_owner":"qwen", "qwen_only_verified":True, "delivery_error":False}),
            SimpleNamespace(timings={"semantic_owner":"qwen", "human_review":True, "validation_codes":["unknown_reference_area"]}),
            SimpleNamespace(timings={"semantic_owner":"legacy", "delivery_error":False})]
    result = summarize_strict_runs(runs)
    assert result["observed_runs"] == 3
    assert result["verified_deliveries"] == 1
    assert result["validation_rejections"] == {"unknown_reference_area":2}
    assert result["quality_grade"] is None


def test_hyper_unpunctuated_trade_correction_keeps_two_literal_declarations():
    fragment = Fragment("change", utcnow(), "Maestro ya no hago pintura ahora me dedico a carpinteria")
    proposals = [Declaration(f="trade_remove", v="pintura", e="pintura"),
                 Declaration(f="trade", v="carpinteria", e="carpinteria")]
    supported = supported_declarations(proposals, (fragment,), model_led=True)
    assert {(field, value) for field, value, _ in supported} == {
        ("trade_remove", "pintura"), ("trade", "carpinteria")}
    assert not supported_declarations([Declaration(f="trade", v="pintura", e="pintura")],
                                      (fragment,), model_led=True)


def test_older_recall_does_not_query_without_boundary_or_specific_terms():
    from types import SimpleNamespace
    from app.galancito_historical_recall import recall_older
    class NoDB:
        def scalars(self, *args): raise AssertionError("No debe consultar")
    fragment = Fragment("x", utcnow(), "hola maestro")
    assert recall_older(NoDB(), None, [], (fragment,)) == []
    inbound = SimpleNamespace(direction="inbound", body="hola")
    assert recall_older(NoDB(), None, [inbound]*180, (fragment,)) == []
    outbound = SimpleNamespace(direction="outbound", body="¿En qué comuna puedes trabajar?")
    assert recall_older(NoDB(), None, [outbound]+[inbound]*179, (fragment,)) == []


def test_recall_trigrams_are_only_for_context_not_profile_values():
    from app.galancito_historical_recall import recall_score
    assert recall_score({"pintura", "exterior"}, "Pintúra exterior") == 4
    assert recall_score({"pintura", "exterior"}, "Pinturra exterior") == 3
    assert recall_score({"pintura", "exterior"}, "Pinturra interior") == 0
    assert recall_score({"pintura", "exterior"}, "Pintura") == 0
    assert recall_score({"pintura", "100"}, "Pintura 100") == 0
    assert recall_score({"pintura", "gasfiter"}, "Pinturra gasfitter") == 0


def test_recall_never_rewrites_text_or_includes_contact():
    from types import SimpleNamespace
    from app.galancito_historical_recall import relevant_history
    def row(direction, body):
        return SimpleNamespace(direction=direction, body=body, consent_decision=None)
    rows = [row("inbound","Pintura exterior"), row("outbound","¿Qué necesitas?")]
    rows += [row("inbound", "Otro asunto")] * 5
    rows += [row("inbound", "Pinturra exterior"), row("inbound", "Pintura exterior 912345678")]
    fragments = (Fragment("m", utcnow(), "Pintura exterior"),)
    assert relevant_history(rows, fragments) == ["Pinturra exterior"]


def test_strict_rejection_telemetry_does_not_relax_final_gate():
    from app.galancito_qwen_only import qwen_reply_rejections
    stats = {"response_model":QWEN_2B,"local_model_calls":1,"output_tokens":12,"done_reason":"stop"}
    assert qwen_reply_rejections("Hola, gracias por escribir.", "Hola", stats, {}) == []
    assert "incomplete_model_output" in qwen_reply_rejections("Hola, gracias por escribir.", "Hola",
                                                             {**stats,"done_reason":"length"}, {})
    assert "final_grounding" in qwen_reply_rejections("El pago es 300000 pesos.", "Hola", stats, {})
    assert "external_model_used" in qwen_reply_rejections("Hola, gracias por escribir.", "Hola",
                                                          {**stats,"external_model_calls":1}, {})


def test_repair_contract_offers_only_supported_literals():
    from app.galancito_contextual import repair_contract
    from app.galancito_triage import plain
    cases = [
        ("Soy gasfiter, llevo 12 años trabajando", {("trade","gasfiter"),("experience","12 anos")}),
        ("Maestro ya no hago pintura ahora me dedico a carpinteria", {("trade_remove","pintura"),("trade","carpinteria")}),
        ("mi ermano es gasfiter. yo soi carpintero", {("trade","carpintero")}),
        ("qizas ago pintura si consigo pega", set()),
        ("buscan electricistas o pintores?", set()),
        ("Ya no estoy disponible", {("withdraw","availability")}),
    ]
    for text, expected in cases:
        choices, rows, schema = repair_contract((Fragment("x", utcnow(), text),), "")
        assert {(item.f, plain(item.v)) for item in choices.values()} == expected
        assert {row[0] for row in rows} == set(choices)
        if choices:
            assert schema["properties"]["d"]["items"]["enum"] == list(choices)
        else:
            assert schema["properties"]["d"] == {"const":[]}


def test_qwen_repair_ids_are_not_automatic_profile_updates(monkeypatch):
    from app import galancito_contextual as ctx
    def fake_generate(*args, **kwargs):
        return '{"d":[],"i":"intake","q":"none","r":"Gracias por contarme, maestro."}'
    monkeypatch.setattr(ctx, "generate_local_text", fake_generate)
    fragments = (Fragment("x", utcnow(), "Soy gasfiter"),)
    turn = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert not turn.d
    monkeypatch.setattr(ctx, "generate_local_text",
        lambda *a, **kw: '{"d":["999"],"i":"intake","q":"none","r":"Gracias por contarme."}')
    with pytest.raises(ValueError):
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)


def test_generic_greeting_without_explicit_question_metadata_keeps_original_text():
    from app.galancito_contextual import Turn, validated_reply
    text = "Hola maestro, ¿en qué te puedo ayudar?"
    decision = Turn(d=[], i="greeting", q="none", r=text)
    fragment = Fragment("hello", utcnow(), "Hola maestro")
    assert validated_reply(decision, {}, [], fragment.text, (fragment,), model_led=True) == text


def test_repair_preserves_original_accented_evidence():
    from app.galancito_contextual import repair_contract
    choices, _, _ = repair_contract((Fragment("x", utcnow(), "Llevo 12 años trabajando."),), "")
    assert any(item.f == "experience" and item.v == "12 años" and item.e == "12 años"
               for item in choices.values())


@pytest.mark.parametrize("message,expected", [
    ("y cuanto pagan x m2?", "information"),
    ("buscan electricistas o pintores?", "information"),
    ("¿Cuál es la tarifa?", "information"),
    ("qizas ago pintura si consigo pega", "uncertain"),
    ("Soy gasfiter, llevo 12 años trabajando", None),
    ("Mejor por wasap", None),
])
def test_repair_focus_does_not_confuse_information_with_profile(message, expected):
    from app.galancito_contextual import Fragment, repair_goal, repair_contract
    fragments = (Fragment("m", utcnow(), message),)
    assert repair_goal(fragments) == expected
    _, _, schema = repair_contract(fragments, "")
    if expected in {"information", "uncertain"} or message == "Mejor por wasap":
        assert schema["properties"]["q"]["enum"] == ["none"]
    else:
        assert "area" in schema["properties"]["q"]["enum"]


def test_direct_query_repair_rejects_repeated_question_and_keeps_qwen_text(monkeypatch):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "y cuanto pagan x m2?"),)
    def generate(*args, **kwargs):
        assert "PRIORIDAD DEL REINTENTO" in args[0]
        assert kwargs["response_format"]["properties"]["q"]["enum"] == ["none"]
        return '{"d":[],"i":"question","q":"none","r":"Por ahora no tengo un valor confirmado."}'
    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert not turn.d and turn.r == "Por ahora no tengo un valor confirmado."
    monkeypatch.setattr(ctx, "generate_local_text",
        lambda *a, **kw: '{"d":[],"i":"question","q":"none","r":"¿Cuánto pagan?"}')
    with pytest.raises(ValueError):
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)


def test_tentative_misspelling_requires_explicit_uncertainty():
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "qizas ago pintura"),)
    assert ctx.has_tentative_claim(fragments, model_led=True)
    decision = ctx.Turn(d=[], i="other", q="none", r="Gracias, cuando tengas claro qué harás nos cuentas.")
    assert ctx.validated_reply(decision, {}, [], fragments[0].text, fragments, model_led=True) == decision.r
    bad = ctx.Turn(d=[], i="other", q="none", r="Perfecto, eres pintor.")
    assert ctx.validated_reply(bad, {}, [], fragments[0].text, fragments, model_led=True) is None


def test_uncertain_retry_requests_a_conditional_acknowledgment(monkeypatch):
    from app import galancito_contextual as ctx
    message = "qizas ago pintura si consigo pega"
    fragments = (ctx.Fragment("m", utcnow(), message),)
    reply = "Entiendo, lo de pintura queda pendiente de confirmar."

    def generate(instructions, *args, **kwargs):
        assert "señal explícita de incertidumbre" in instructions
        assert "por confirmar" in instructions
        return json.dumps({"d": [], "i": "other", "q": "none", "r": reply})

    monkeypatch.setattr(ctx, "generate_local_text", generate)
    decision = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert decision.d == []
    assert ctx.validated_reply(decision, {}, [], message, fragments, model_led=True) == reply


@pytest.mark.parametrize("reply,code", [
    ("Entiendo, cambio a carpintería, maestro.", None),
    ("Entiendo el cambio de oficio. Consulta el formulario.", "grounding_unsupported_topic"),
    ("Entiendo, elegiste el cambio número 1.", "grounding_unsupported_number"),
    ("Entiendo el cambio. Revisa https://example.com/.", "grounding_unsupported_url"),
])
def test_trade_change_reply_keeps_grounding_guards(reply, code):
    from app import galancito_contextual as ctx
    message = "Ya no hago pintura ahora me dedico a carpintería."
    fragments = (ctx.Fragment("m", utcnow(), message),)
    decision = ctx.Turn(d=[], i="intake", q="none", r=reply)
    rejected = []
    result = ctx.validated_reply(decision, {}, [], message, fragments, model_led=True, rejections=rejected)
    assert result == (None if code else reply)
    assert rejected == ([code] if code else [])


@pytest.mark.parametrize("message,focus,fields", [
    ("Somos 4 personas en la cuadrilla.", "exact_crew", {"crew"}),
    ("Mejor les respondo por guasap.", "channel", {"channel"}),
    ("Maestro ya no hago pintura ahora me dedico a carpinteria", "trade_change", {"trade_remove", "trade"}),
])
def test_repair_profile_focus_keeps_explicit_data_and_avoids_repetition(message, focus, fields):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), message),)
    choices, _, schema = ctx.repair_contract(fragments, "")
    assert {item.f for item in choices.values()} == fields
    assert ctx.repair_focus(fragments, choices) == focus
    assert schema["properties"]["q"]["enum"] == ["none"]


def test_strict_reply_cannot_silently_discard_withdrawal_of_a_known_date():
    from app import galancito_contextual as ctx
    text = "Ya no estoy disponible."
    fragment = ctx.Fragment("withdraw-date", utcnow(), text)
    decision = ctx.Turn(d=[], i="other", q="none", r="Gracias por avisar, maestro.")
    reasons = []
    assert ctx.validated_reply(decision, {"availability": "lunes"}, [], text,
                               (fragment,), model_led=True, rejections=reasons) is None
    assert "missing_withdrawal" in reasons
    declarations = [("withdraw", "availability", fragment)]
    assert ctx.validated_reply(decision, {"availability": "lunes"}, declarations, text,
                               (fragment,), model_led=True) == decision.r


@pytest.mark.parametrize("text", ["Mi hermano ya no está disponible.", "Quizás ya no estoy disponible."])
def test_withdrawal_guard_never_requires_clearing_a_third_party_or_tentative_date(text):
    from app import galancito_contextual as ctx
    fragment = ctx.Fragment("not-own-withdrawal", utcnow(), text)
    decision = ctx.Turn(d=[], i="other", q="none", r="Gracias por contarme, maestro.")
    reasons = []
    ctx.validated_reply(decision, {"availability": "lunes"}, [], text,
                        (fragment,), model_led=True, rejections=reasons)
    assert "missing_withdrawal" not in reasons


def test_repair_trade_change_does_not_choose_ids_for_the_model(monkeypatch):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "Maestro ya no hago pintura ahora me dedico a carpinteria"),)
    def generate(*args, **kwargs):
        assert "selecciona el ID conjunto 1" in args[0]
        assert "Los IDs son solo para d" in args[0]
        return '{"d":[],"i":"intake","q":"none","r":"Gracias por contarme."}'
    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert turn.d == []


def test_repair_rejects_partial_explicit_trade_change_without_selecting_for_qwen(monkeypatch):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "Ya no hago pintura ahora me dedico a carpintería"),)
    choices, groups, rows, schema = ctx.repair_wire_contract(fragments, "")
    assert len(choices) == 2 and list(groups) == ["1"]
    assert {row[0] for row in rows} == {"1"}
    assert schema["properties"]["d"]["items"]["enum"] == ["1"]
    def answer(selected):
        return json.dumps({"d":selected,"i":"intake","q":"none","r":"Entiendo el cambio de oficio, maestro."})
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw: answer(["2"]))
    with pytest.raises(ctx.TurnContractError) as error:
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert error.value.code == "repair_unknown_id"
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw: answer(["1","1"]))
    with pytest.raises(ctx.TurnContractError):
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw: answer(["1"]))
    result = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert {item.f for item in result.d} == {"trade_remove", "trade"}
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw: answer([]))
    assert not ctx.request_turn("", fragments, model_led=True, expanded_budget=True).d


def test_strict_declarative_reply_does_not_fail_only_for_unused_question_metadata():
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "Hola maestro"),)
    decision = ctx.Turn(d=[], i="greeting", q="trade", r="Hola, gracias por escribir.")
    assert ctx.validated_reply(decision, {}, [], fragments[0].text, fragments, model_led=True) == decision.r
    bad = ctx.Turn(d=[], i="greeting", q="none", r="Hola, ¿en qué te puedo ayudar")
    assert ctx.validated_reply(bad, {}, [], fragments[0].text, fragments, model_led=True) is None


@pytest.mark.parametrize("raw,code", [
    ('not json', "invalid_json"),
    ('{"d":[],"i":"intake","r":"Gracias."}', "repair_shape"),
    ('{"d":["999"],"i":"intake","q":"none","r":"Gracias."}', "repair_unknown_id"),
    ('{"d":[],"i":"question","q":"none","r":"¿Cuánto pagan?"}', "repair_question"),
    ('{"d":[],"i":"question","q":"none","r":42}', "repair_reply_type"),
])
def test_retry_contract_reports_only_allowlisted_error_codes(monkeypatch, raw, code):
    from app import galancito_contextual as ctx
    monkeypatch.setattr(ctx, "generate_local_text", lambda *args, **kwargs: raw)
    fragments = (ctx.Fragment("m", utcnow(), "¿Cuánto pagan?"),)
    with pytest.raises(ctx.TurnContractError) as error:
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert error.value.code == code
    assert str(error.value) == "Esquema de turno inválido"


def test_declarative_retry_normalizes_only_valid_question_metadata(monkeypatch):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), "¿Cuánto pagan?"),)
    reply = "No tengo un monto confirmado para darte."
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw:
        json.dumps({"d":[],"i":"question","q":"trade","r":reply}))
    result = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert result.q == "none" and result.r == reply and not result.d
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw:
        json.dumps({"d":[],"i":"question","q":"invented","r":reply}))
    with pytest.raises(ctx.TurnContractError) as error:
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert error.value.code == "repair_shape"


@pytest.mark.parametrize("message", [
    "¿Cuánto pagan?",
    "mejor por wasap",
    "Maestro ya no hago pintura ahora me dedico a carpinteria",
    "qizas ago pintura si consigo pega",
])
def test_declarative_retry_uses_json_string_grammar_and_checks_decoded_reply(monkeypatch, message):
    from app import galancito_contextual as ctx
    fragments = (ctx.Fragment("m", utcnow(), message),)
    def generate(instructions, prompt, *args, **kwargs):
        properties = kwargs["response_format"]["properties"]
        assert properties["r"]["type"] == "string"
        assert "pattern" not in properties["r"]
        assert properties["q"]["enum"] == ["none"]
        if message.startswith("qizas"):
            assert "No hagas preguntas" in instructions
        else:
            assert "escribe siempre \"none\"" in instructions
            assert "solicitudes de información" in instructions
        assert "una pregunta útil" not in instructions
        assert "pide aclaración" not in instructions
        assert "¿" not in instructions
        return '{"d":[],"i":"question","q":"none","r":"No tengo un monto confirmado."}'
    monkeypatch.setattr(ctx, "generate_local_text", generate)
    result = ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert result.r == "No tengo un monto confirmado."
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw:
        r'{"d":[],"i":"question","q":"none","r":"Cuánto pagan\u003f"}')
    with pytest.raises(ctx.TurnContractError) as error:
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert error.value.code == "repair_question"


def test_exclusive_accepts_twelve_short_fragments_and_keeps_own_location_evidence():
    from types import SimpleNamespace
    from app import galancito_contextual as ctx

    messages = ["ola", "buenas", "maestro", "soy gasfiter", "hace rato", "ya po",
                "travajo en", "Conce", "y ahora", "también en San Pedro de Conce", "eso", "gracias"]
    rows = [SimpleNamespace(direction="inbound", consent_decision=None, remote_id=str(i),
                            body=message, created_at=utcnow())
            for i, message in reversed(list(enumerate(messages)))]
    fragments = ctx.current_fragments(rows, model_led=True)
    assert len(fragments) == 12 and all(fragment.complete for fragment in fragments)
    options = ctx.repair_evidence_options(fragments)
    locations = [item for item in options.values() if item.f == "area"]
    assert [(item.v, item.message_index) for item in locations] == [
        ("Conce", 7), ("San Pedro de Conce", 9),
    ]
    assert ctx.find_communes(", ".join(item.v for item in locations)) == ["Concepción", "San Pedro de la Paz"]


@pytest.mark.parametrize(("message", "field", "accepted"), [
    ("soi de san pedro", "origin", False),
    ("travajo en san pedro", "area", False),
    ("mi hermano trabaja en San Pedro de Conce", "area", False),
    ("soi de San Pedro de Conce", "origin", True),
    ("travajo en San Pedro de la Paz", "area", True),
    ("trabajo en San Pedro de la RM", "area", True),
    ("me muebo por Chigua", "area", True),
])
def test_exclusive_resolves_qualified_colloquial_places(message, field, accepted):
    from app import galancito_contextual as ctx

    part = ctx.Fragment("message", utcnow(), message)
    options = ctx.repair_evidence_options((part,))
    assert any(item.f == field for item in options.values()) is accepted


def test_explicit_colloquial_area_correction_has_a_focused_first_draft(monkeypatch):
    from app import galancito_contextual as ctx

    part = ctx.Fragment("message", utcnow(), "me equiboke, travajo en Valdivia")

    def generate(instructions, prompt, _max_chars, **kwargs):
        assert "corrige explícitamente la comuna" in instructions
        assert '"Valdivia"' in prompt
        assert kwargs["response_format"]["properties"]["q"]["enum"] == ["none"]
        return '{"d":["1"],"i":"intake","q":"none","r":"Gracias por aclarar lo de Valdivia."}'

    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn("", (part,), model_led=True)
    assert ctx.supported_declarations(turn.d, (part,), model_led=True) == [("area", "Valdivia", part)]
    assert ctx.validated_reply(turn, {}, [("area", "Valdivia", part)], part.text, (part,), model_led=True) == turn.r


def test_follows_latest_question_without_repeating_information_from_thread(monkeypatch):
    from types import SimpleNamespace
    from app import galancito_contextual as ctx

    messages = ("soy gasfiter", "somos 4 personas", "trabajo en Conce",
                "¿Es para esta semana? y dónde veo las tareas?")
    fragments = tuple(ctx.Fragment(str(i), utcnow(), message) for i, message in enumerate(messages))
    history = [
        SimpleNamespace(direction="outbound", body="Te puedo orientar sobre el aviso de mantención.",
                        remote_id="last-reply", consent_decision=None),
        SimpleNamespace(direction="inbound", body="Me interesa el aviso de mantención.",
                        remote_id="last-question", consent_decision=None),
    ]
    facts = {"specialty": "Gasfitería", "workers": 4, "work_communes": ["Concepción"]}
    context, _ = ctx.memory_text(facts, history, fragments, "", [], None, model_led=True)
    assert "Último intercambio anterior" in context
    assert "aviso de mantención" in context
    assert "Concepción" in context

    reply = "Revisa las tareas detalladas en el aviso de mantención."

    def generate(instructions, prompt, *_args, **_kwargs):
        assert "Sigue el hilo" in instructions
        assert "si sigue pendiente" in prompt and "y dónde veo las tareas" in prompt
        assert "contrástalo con el último intercambio" in instructions
        return json.dumps({"d": {}, "i": "question", "q": "none", "r": reply})

    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn(context, fragments, facts=facts, model_led=True)
    assert ctx.validated_reply(turn, facts, [], context, fragments, model_led=True) == reply
    repeated = ctx.Turn(d=[], i="intake", q="area", r="¿En qué comuna trabajas?")
    assert ctx.validated_reply(repeated, facts, [], context, fragments, model_led=True) is None


def test_reference_in_short_followup_gets_previous_exchange():
    from types import SimpleNamespace
    from app import galancito_contextual as ctx

    fragment = ctx.Fragment("new", utcnow(), "no cacho eso")
    assert ctx.uses_thread_context((fragment,))
    history = [
        SimpleNamespace(direction="inbound", body=fragment.text, remote_id="new", consent_decision=None),
        SimpleNamespace(direction="outbound", body="La cuadrilla es el equipo que iría a la obra.",
                        remote_id="previous", consent_decision=None),
        SimpleNamespace(direction="inbound", body="¿Qué es una cuadrilla?",
                        remote_id="old", consent_decision=None),
    ]
    context, _ = ctx.memory_text({}, history, (fragment,), "", [], None, model_led=True)
    assert '["Persona", "¿Qué es una cuadrilla?"]' in context
    assert "equipo que iría a la obra" in context


def test_exclusive_explains_a_trade_term_before_returning_to_intake(monkeypatch):
    from app import galancito_contextual as ctx

    part = ctx.Fragment("message", utcnow(), "hola, qué significa cuadrilla?")

    def generate(instructions, prompt, *_args, **kwargs):
        assert "Explica el término" in instructions
        assert "qué significa cuadrilla?" in prompt
        assert kwargs["response_format"]["properties"]["q"]["enum"] == ["none"]
        return '{"d":[],"i":"question","q":"none","r":"Es el grupo de trabajadores que va junto a una obra."}'

    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn("", (part,), model_led=True)
    assert not turn.d and turn.q == "none"
    assert ctx.validated_reply(turn, {}, [], part.text, (part,), model_led=True) == turn.r


def test_exclusive_reexplains_the_previous_exchange_on_informal_followup(monkeypatch):
    from app import galancito_contextual as ctx

    part = ctx.Fragment("message", utcnow(), "no cacho eso, cómo así?")
    context = ('Último intercambio anterior (contexto, no hechos nuevos): '
               '[["Persona","Qué significa cuadrilla"],["GALANT","Es un equipo de trabajo."]]')

    def generate(instructions, prompt, *_args, **kwargs):
        assert "reformula tu explicación" in instructions
        assert "Es un equipo de trabajo" in prompt
        assert kwargs["response_format"]["properties"]["q"]["enum"] == ["none"]
        return '{"d":[],"i":"question","q":"none","r":"Es el grupo de personas que va a trabajar contigo."}'

    monkeypatch.setattr(ctx, "generate_local_text", generate)
    turn = ctx.request_turn(context, (part,), model_led=True, previous_reply="Es un equipo de trabajo.")
    assert not turn.d and turn.q == "none"
    assert ctx.validated_reply(turn, {}, [], context, (part,), model_led=True) == turn.r


def test_colloquial_location_burst_uses_focused_declarative_contract(monkeypatch):
    from app import galancito_contextual as ctx
    messages = ("ola", "buenas", "maestro", "ya po", "te cuento", "eso si", "travajo en", "Conce")
    fragments = tuple(ctx.Fragment(str(i), utcnow(), msg) for i, msg in enumerate(messages))
    choices, groups, _, schema = ctx.repair_wire_contract(fragments, "")
    assert ctx.repair_focus(fragments, choices) == "colloquial_location"
    assert list(schema["properties"]) == ["d", "i", "q", "r"]
    assert schema["properties"]["q"]["enum"] == ["none"]
    assert schema["properties"]["r"]["maxLength"] == 120
    assert "pattern" not in schema["properties"]["r"]
    assert len(groups) == 1
    key = next(iter(groups))
    original_reply = "Gracias por contarme dónde trabajas, maestro."
    def generate(instructions, prompt, *args, **kwargs):
        assert "No hagas ninguna pregunta" in instructions
        assert "NO continuar la entrevista" in instructions
        assert "¿En qué oficio trabajas?" not in prompt
        assert '"Conce"' in prompt and '"travajo en"' in prompt
        return json.dumps({"d":[key],"i":"intake","q":"none","r":original_reply})
    monkeypatch.setattr(ctx, "generate_local_text", generate)
    for retry in (False, True):
        turn = ctx.request_turn("GALANT: ¿En qué oficio trabajas?", fragments, model_led=True,
                                expanded_budget=retry, revision="repair_question" if retry else "")
        assert turn.r == original_reply and turn.q == "none"
        supported = ctx.supported_declarations(turn.d, fragments, model_led=True)
        assert supported == [("area", "Conce", fragments[-1])]
        assert ctx.find_communes(supported[0][1]) == ["Concepción"]
    # The validation guard must remain strict. No synthesized or edited model reply.
    monkeypatch.setattr(ctx, "generate_local_text", lambda *a, **kw:
        json.dumps({"d":[key],"i":"intake","q":"none","r":"Gracias. ¿Cuál es tu oficio?"}))
    with pytest.raises(ctx.TurnContractError) as error:
        ctx.request_turn("", fragments, model_led=True, expanded_budget=True)
    assert error.value.code == "repair_question"


def test_explicit_split_location_cannot_silently_omit_profile(monkeypatch):
    from app import galancito_contextual as ctx
    fragments=tuple(ctx.Fragment(str(i),utcnow(),msg) for i,msg in enumerate(
        ("ola","buenas","maestro","ya po","te cuento","eso si","travajo en","Conce")))
    choices,_,_,_=ctx.repair_wire_contract(fragments,"")
    key=ctx.explicit_split_location(fragments,choices)
    assert key is not None
    reply="Gracias por contarme dónde trabajas."
    monkeypatch.setattr(ctx,"generate_local_text",lambda *a,**kw:
        json.dumps({"d":[],"i":"intake","q":"none","r":reply}))
    with pytest.raises(ctx.TurnContractError) as exc:
        ctx.request_turn("",fragments,model_led=True)
    assert exc.value.code=="repair_missing_location"
    def selected(instructions,prompt,*args,**kw):
        assert f'd=["{key}"]' in instructions
        assert kw["response_format"]["properties"]["d"]["minItems"]==1
        return json.dumps({"d":[key],"i":"intake","q":"none","r":reply})
    monkeypatch.setattr(ctx,"generate_local_text",selected)
    turn=ctx.request_turn("",fragments,model_led=True,expanded_budget=True,revision="repair_missing_location")
    assert turn.r==reply
    assert ctx.supported_declarations(turn.d,fragments,model_led=True)==[("area","Conce",fragments[-1])]


@pytest.mark.parametrize("messages",[
    ("travajo en","San Pedro"),
    ("mi hermano trabaja en","Conce"),
    ("¿trabajas en","Conce?"),
    ("no trabajo en","Conce"),
    ("quizás trabaje en","Conce"),
    ("hola","Conce"),
])
def test_split_location_never_requires_unproven_data(messages):
    from app import galancito_contextual as ctx
    fragments=tuple(ctx.Fragment(str(i),utcnow(),msg) for i,msg in enumerate(messages))
    choices=ctx.repair_evidence_options(fragments)
    assert ctx.explicit_split_location(fragments,choices) is None
