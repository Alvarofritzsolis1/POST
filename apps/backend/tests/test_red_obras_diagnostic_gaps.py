"""Regression cases from the Red de Obras audit, using synthetic records only."""
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app.facebook_crm_models import FacebookChatMessage, FacebookLead
from app.facebook_publication_models import FacebookPostJob
from app.facebook_refresh_policy import automatic_refresh_allowed, refresh_retry_allowed
from app.galancito_knowledge_models import AssistantRun
from app.models import User, utcnow
from app.network_models import NetworkFacebookPost, NetworkItem, NetworkRequirement
from app.network_service import today
from test_facebook_publications import created, PAGE
from test_network import ROOT, award_body, capacity, network, requirement


@pytest.mark.parametrize("status", [401, 403])
def test_http_auth_failure_without_meta_code_requires_manual_repair(status):
    now = utcnow()
    error = f"Meta rechazó la solicitud (HTTP {status})."
    assert not refresh_retry_allowed("failed", error, now - timedelta(days=10), now)
    assert refresh_retry_allowed("done", "", now, now)


@pytest.mark.parametrize("status", [429, 500, 502, 503])
def test_transient_http_errors_remain_retryable_after_cooldown(status):
    now = utcnow()
    error = f"Meta rechazó la solicitud (HTTP {status})."
    assert not refresh_retry_allowed("failed", error, now - timedelta(seconds=25), now)
    assert refresh_retry_allowed("failed", error, now - timedelta(minutes=15), now)


def test_durable_auth_block_is_reset_by_successful_manual_refresh(network, monkeypatch):
    n, record, _ = created(network, monkeypatch)
    now = utcnow()
    with n["Session"].begin() as db:
        post = db.get(NetworkFacebookPost, record)
        creator = db.scalar(select(User.id).where(User.org_id == post.org_id))
        db.add(FacebookPostJob(org_id=post.org_id, page_id=PAGE,
                              post_record_id=record, created_by=creator,
                              action="refresh", state="failed",
                              last_error="Meta rechazó la solicitud (HTTP 401).",
                              updated_at=now - timedelta(days=1)))
        db.flush()
        assert not automatic_refresh_allowed(db, record, post.org_id, PAGE, now)
        db.add(FacebookPostJob(org_id=post.org_id, page_id=PAGE,
                              post_record_id=record, created_by=creator,
                              action="refresh", state="done", updated_at=now))
        db.flush()
        assert automatic_refresh_allowed(db, record, post.org_id, PAGE, now)


def test_export_reports_operational_failures_and_messenger_coverage(network, monkeypatch):
    n, record, _ = created(network, monkeypatch)
    with n["Session"].begin() as db:
        post = db.get(NetworkFacebookPost, record)
        creator = db.scalar(select(User.id).where(User.org_id == post.org_id))
        lead = FacebookLead(org_id=post.org_id, page_id=PAGE,
                            psid="diagnostic-synthetic", ai_paused=True, needs_support=True)
        db.add(lead)
        db.flush()
        ids = {}
        for label, direction, state in [("in", "inbound", "received"),
                                         ("sent", "outbound", "sent"),
                                         ("failed", "outbound", "failed")]:
            message = FacebookChatMessage(org_id=post.org_id, page_id=PAGE,
                                          lead_id=lead.id, direction=direction,
                                          state=state, body="Synthetic audit")
            db.add(message)
            db.flush()
            ids[label] = message.id
        now = utcnow()
        for action, state, age, error in [
            ("refresh", "done", 40, ""),
            ("refresh", "failed", 3, "HTTP 400, código Meta 10"),
            ("edit", "failed", 1, ""),
        ]:
            stamp = now - timedelta(days=age)
            db.add(FacebookPostJob(org_id=post.org_id, page_id=PAGE,
                                  post_record_id=record, created_by=creator,
                                  action=action, state=state, created_at=stamp,
                                  updated_at=stamp, last_error=error))
        # Four links: delivered, failed, wrong direction, and outside the export.
        for label, ident in [*ids.items(), ("unavailable", str(uuid4()))]:
            db.add(AssistantRun(org_id=post.org_id, channel="messenger",
                                source="fallback", elapsed_ms=10,
                                timings={"trace_version": 2, "outbound_message_id": ident}))
        db.add(AssistantRun(org_id=post.org_id, channel="messenger", source="local",
                            elapsed_ms=10, timings={}))
        db.add(AssistantRun(org_id=post.org_id, channel="red_obras", source="fallback",
                            elapsed_ms=10, timings={"trace_version": 2}))
    response = n["admin"].get("/api/v1/admin/ai/red-obras/feedback-export?days=7")
    assert response.status_code == 200, response.text
    report = response.json()
    coverage = report["coverage"]
    assert coverage["messenger_runs"] == 5
    assert coverage["runs_with_trace_v2"] == 4
    assert coverage["runs_linked_to_exported_message"] == 2
    assert coverage["runs_linked_to_sent_message"] == 1
    findings = report["findings"]
    assert findings["failed_outbound_messages"] == 1
    assert findings["failed_publication_jobs"] == 2
    assert findings["failed_publication_refreshes"] == 1
    assert findings["publications_with_failed_refreshes"] == 1
    refresh, = report["publication_refresh_health"]
    assert refresh["post_record_id"] == record
    assert refresh["last_attempt_state"] == "failed"
    assert refresh["last_failure_codes"] == {"http": 400, "meta": 10}
    assert refresh["last_success_at"][:10] == (now - timedelta(days=40)).date().isoformat()
    assert report["red_obras_fallback_reasons"] == {"unrecorded": 1}
    assert findings["leads_ai_paused"] == findings["leads_needing_support"] == 1
    assert findings["messenger_runs_with_fallback"] == 4
    assert findings["red_obras_runs_with_fallback"] == 1
    assert findings["runs_without_message_link"] == 1
    assert findings["runs_with_unavailable_message_link"] == 2
    assert "galancito_ai_model" in report["runtime_configuration"]


def test_expired_requirement_disappears_from_matches_but_stays_in_history(network):
    n = network
    req = requirement(n)
    capacity(n)
    matches = n["a"].get(ROOT + "/matches").json()["rows"]
    assert len(matches) == 1
    past = today() - timedelta(days=1)
    with n["Session"].begin() as db:
        db.execute(update(NetworkRequirement).where(NetworkRequirement.id == req["id"]).values(
            start_date=past, end_date=past, deadline=past))
    assert n["a"].get(ROOT + "/matches").json()["total"] == 0
    assert n["a"].get(ROOT + "/requirements/" + req["id"]).status_code == 200
    r = n["send"](n["a"], "/coordinations", {"match_id": matches[0]["id"]})
    assert r.status_code == 409, r.text


def test_awards_check_the_peak_of_overlapping_reservations(network):
    n = network
    req = requirement(n)
    cap = capacity(n, workers=6, availability="confirmed")
    with n["Session"].begin() as db:
        start = db.get(NetworkItem, req["items"][0]["id"]).start_date
    def add_award(quantity, workers, first, last):
        return n["send"](n["admin"], "/awards", award_body(
            n, req, quantity, capacity_id=cap["id"], workers=workers,
            start_date=str(start + timedelta(days=first)), end_date=str(start + timedelta(days=last)),
        ))

    for first, last in ((0, 2), (4, 6)):
        response = add_award(10, 4, first, last)
        assert response.status_code == 201, response.text
    spanning = add_award(10, 2, 0, 6)
    assert spanning.status_code == 201, spanning.text
    # The first and last day of each reservation are inclusive.
    conflict = add_award(10, 1, 2, 2)
    assert conflict.status_code == 409

    row = spanning.json()
    revised = n["send"](n["admin"], "/awards/" + row["id"] + "/revise", {
        "quantity": 11, "start_date": row["start_date"], "end_date": row["end_date"],
        "version": row["version"], "reason": "Ajuste de cantidad dentro del saldo",
    })
    assert revised.status_code == 200, revised.text


@pytest.mark.parametrize(("draft", "error", "reason"), [
    ("", None, "empty_output"),
    ("Te confirmo el cupo.", None, "grounding_commercial_claim"),
    ("", TimeoutError, "timeout"),
])
def test_red_obras_records_a_content_free_fallback_reason(network, monkeypatch, draft, error, reason):
    from app.config import settings

    n = network
    monkeypatch.setenv("GALANCITO_AI_ENABLED", "true")
    monkeypatch.setenv("GALANCITO_AI_PROVIDER", "ollama")
    monkeypatch.setenv("GALANCITO_LOCAL_AI_ENABLED", "true")
    settings.cache_clear()

    def generate(*args):
        if error:
            raise error("detalle privado de prueba")
        return draft

    monkeypatch.setattr("app.galancito_api.generate_internal_text", generate)
    response = n["send"](n["admin"], "/galancito/chat", {
        "message": "¿Cómo comparo dos escenarios de planificación?",
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["source"] == "fallback"
    with n["Session"]() as db:
        timings = db.get(AssistantRun, result["run_id"]).timings
    assert timings["fallback_reason"] == reason
    assert timings["ai_route"] == "ollama"
    assert timings["inference_ms"] >= 0
    assert timings["validation_ms"] >= 0
    assert "detalle privado" not in str(timings)
