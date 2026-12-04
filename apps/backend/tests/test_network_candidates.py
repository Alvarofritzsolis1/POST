"""Regression: per-requirement candidate search, access control and durable follow-up."""
from datetime import date, timedelta
from app.facebook_crm_models import FacebookLead, FacebookLeadTrade
from app.network_models import NetworkCandidateFollowUp
from app.ops_models import Worksite
from test_network import network, request_body, PASSWORD


def _lead(n, **overrides):
    with n["Session"].begin() as db:
        org_id = db.get(Worksite, n["sites"][0]).org_id
        props = {
            "org_id": org_id, "page_id": "test-page", "psid": "profile-1001",
            "display_name": "María Prueba", "specialty": "Carpintería",
            "specialty_source": "message", "workers": 4,
            "availability": str(date.today().replace(year=2099)),
            "interest_type": "service_offer", "work_area": "Coronel",
            "experience": "5 años declarados", "contact_email": "qa@example.cl",
        }
        props.update(overrides)
        lead = FacebookLead(**props)
        db.add(lead)
        db.flush()
        db.add(FacebookLeadTrade(org_id=org_id, lead_id=lead.id,
                                 trade="Carpintería", source="message"))
        return lead.id


EVALUATION = {
    "skill": "Mostró un montaje de tabiquería en la visita",
    "experience": "Se comprobó su participación en dos proyectos",
    "quality": "Se revisaron fotografías y una referencia",
    "coordination": "Confirmó el horario y el tamaño de la cuadrilla",
}


def _approve(n, requirement, lead_id):
    path = f"/requirements/{requirement['id']}/candidates/{lead_id}/decision"
    evaluated = n["send"](n["admin"], path, {
        "action": "evaluate", "version": 0, "evaluation": EVALUATION,
    }, method="PUT")
    assert evaluated.status_code == 200, evaluated.text
    approved = n["send"](n["admin"], path, {"action": "approve", "version": 1}, method="PUT")
    assert approved.status_code == 200, approved.text
    return approved.json()["version"]


def test_candidate_handoff_controls_direct_access_and_is_per_requirement(network):
    n = network
    first = n["send"](n["a"], "/requirements", request_body(n)).json()
    second = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    path = f"/requirements/{first['id']}/candidates"
    candidate = f"{path}/{lead_id}"
    decision = candidate + "/decision"
    admin, resident = n["admin"], n["a"]
    assert n["send"](resident, path, method="GET").json()["candidates"] == []
    assert n["send"](resident, candidate + "/chat", method="GET").status_code == 403
    assert n["send"](resident, candidate + "/chat", {"message": "Prueba"}, method="POST").status_code == 403
    assert n["send"](resident, candidate + "/follow-up", {"stage": "interested", "version": 0}, method="PUT").status_code == 403
    assert n["send"](admin, decision, {"action": "approve", "version": 0}, method="PUT").status_code == 409
    assert n["send"](admin, decision, {"action": "evaluate", "version": 0}, method="PUT").status_code == 422
    assert n["send"](resident, decision, {"action": "evaluate", "version": 0, "evaluation": EVALUATION}, method="PUT").status_code == 403

    assert _approve(n, first, lead_id) == 2
    received = n["send"](resident, path, method="GET").json()
    assert [row["id"] for row in received["candidates"]] == [lead_id]
    assert received["candidates"][0]["tracking"]["review"] is None
    assert received["review_counts"]["enabled"] == 1
    interest = n["send"](resident, candidate + "/interest", {"interested": True}, method="PUT")
    assert interest.status_code == 200, interest.text
    assert n["send"](resident, path, method="GET").json()["candidates"][0]["my_interest"]
    management_candidate = n["send"](admin, path, method="GET").json()["candidates"][0]
    assert not management_candidate["my_interest"]
    assert management_candidate["worksite_interest"][0]["name"] == "Residente A"
    assert n["send"](resident, path, method="GET").json()["candidates"][0]["worksite_interest"] == []
    assert n["send"](resident, candidate + "/chat", method="GET").status_code == 200
    assert n["send"](resident, f"/requirements/{second['id']}/candidates", method="GET").json()["candidates"] == []
    assert n["send"](resident, decision, {"action": "confirm", "version": 2}, method="PUT").status_code == 409
    selected = n["send"](resident, decision, {"action": "select", "version": 2}, method="PUT")
    assert selected.json()["review_stage"] == "selected", selected.text
    confirmed = n["send"](resident, decision, {"action": "confirm", "version": 3}, method="PUT")
    assert confirmed.json()["review_stage"] == "confirmed", confirmed.text
    assert n["send"](resident, decision, {"action": "confirm", "version": 3}, method="PUT").status_code == 409
    assert not any("Mostró un montaje" in str(row) for row in
                   n["send"](resident, f"/history/{first['id']}", method="GET").json()["rows"])


def test_confirmed_capacity_is_checked_across_works(network):
    n = network
    first = n["send"](n["a"], "/requirements", request_body(n)).json()
    second = n["send"](n["b"], "/requirements", {
        **request_body(n), "site_id": n["sites"][1],
    }).json()
    lead_id = _lead(n)
    def decision(req):
        return f"/requirements/{req['id']}/candidates/{lead_id}/decision"
    _approve(n, first, lead_id)
    _approve(n, second, lead_id)
    first_selected = n["send"](n["a"], decision(first), {"action": "select", "version": 2}, method="PUT")
    assert first_selected.status_code == 200
    second_selected = n["send"](n["b"], decision(second), {"action": "select", "version": 2}, method="PUT")
    assert second_selected.status_code == 200
    assert n["send"](n["a"], decision(first), {"action": "confirm", "version": 3}, method="PUT").status_code == 200
    denied = n["send"](n["b"], decision(second), {"action": "confirm", "version": 3}, method="PUT")
    assert denied.status_code == 409
    assert "otro compromiso confirmado" in denied.json()["detail"]
    assert first["site"] not in denied.json()["detail"]

    # Enough declared capacity accommodates both overlapping commitments.
    with n["Session"].begin() as db:
        db.get(FacebookLead, lead_id).workers = 6
    allowed = n["send"](n["b"], decision(second), {"action": "confirm", "version": 3}, method="PUT")
    assert allowed.status_code == 200, allowed.text


def test_commitment_outside_requested_dates_does_not_block(network):
    n = network
    first = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, workers=3)
    _approve(n, first, lead_id)
    decision = f"/requirements/{first['id']}/candidates/{lead_id}/decision"
    assert n["send"](n["a"], decision, {"action": "select", "version": 2}, method="PUT").status_code == 200
    assert n["send"](n["a"], decision, {"action": "confirm", "version": 3}, method="PUT").status_code == 200
    second = request_body(n)
    for record in [second, *second["items"]]:
        for field in ("start_date", "end_date", "deadline"):
            if field in record:
                record[field] = str(date.fromisoformat(record[field]) + timedelta(days=40))
    created = n["send"](n["a"], "/requirements", second).json()
    assert _approve(n, created, lead_id) == 2


def test_candidate_decision_rejects_changed_trade(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    version = _approve(n, req, lead_id)
    with n["Session"].begin() as db:
        db.get(FacebookLead, lead_id).specialty = "Electricidad"
        for trade in db.query(FacebookLeadTrade).filter_by(lead_id=lead_id):
            trade.active = False
    path = f"/requirements/{req['id']}/candidates/{lead_id}/decision"
    rejected = n["send"](n["a"], path, {"action": "select", "version": version}, method="PUT")
    assert rejected.status_code == 409, rejected.text
    assert "oficio" in rejected.json()["detail"].lower()


def test_closure_preserves_confirmed_result_and_archives_alternatives(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    alternative_id = _lead(n, psid="alternative", display_name="Otra alternativa")
    lead_id = _lead(n)
    _approve(n, req, alternative_id)
    version = _approve(n, req, lead_id)
    root = f"/requirements/{req['id']}"
    decision = f"{root}/candidates/{lead_id}/decision"
    selected = n["send"](n["a"], decision, {"action": "select", "version": version}, method="PUT")
    confirmed = n["send"](n["a"], decision, {
        "action": "confirm", "version": selected.json()["version"],
    }, method="PUT")
    assert confirmed.status_code == 200, confirmed.text

    closure = root + "/search-closure"
    result = {"outcome": "agreement", "confirmed_ids": [lead_id], "version": req["version"]}
    assert n["send"](n["b"], closure, result, method="PUT").status_code == 403
    assert n["send"](n["a"], closure, {**result, "confirmed_ids": []}, method="PUT").status_code == 409
    closed = n["send"](n["a"], closure, result, method="PUT")
    assert closed.status_code == 200, closed.text
    assert closed.json()["confirmed"] == [{"id": lead_id, "name": "María Prueba", "specialty": "Carpintería"}]
    assert n["send"](n["a"], closure, result, method="PUT").json() == closed.json()
    assert n["send"](n["a"], root, method="GET").json()["items"] == req["items"]
    resident_view = n["send"](n["a"], root + "/candidates", method="GET").json()
    assert resident_view["search_outcome"] == closed.json()
    assert [row["id"] for row in resident_view["candidates"]] == [lead_id]
    management = n["send"](n["admin"], root + "/candidates", method="GET").json()
    assert any(row["id"] == alternative_id and row["tracking"]["review_stage"] == "archived"
               for row in management["candidates"])
    assert n["send"](n["a"], f"{root}/candidates/{alternative_id}/chat", method="GET").status_code == 403
    chat = n["send"](n["a"], f"{root}/candidates/{lead_id}/chat", method="GET")
    assert chat.status_code == 200 and not chat.json()["can_write"]

    with n["Session"].begin() as db:
        alternative = db.query(NetworkCandidateFollowUp).filter_by(lead_id=alternative_id).one()
        assert alternative.review_stage == "archived"
        assert db.get(FacebookLead, alternative_id) is not None
        db.get(FacebookLead, lead_id).display_name = "Nombre actualizado"
    assert n["send"](n["a"], root, method="GET").json()["search_outcome"] == closed.json()


def test_closure_without_agreement_requires_reason(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    path = f"/requirements/{req['id']}/search-closure"
    result = {"outcome": "no_agreement", "version": req["version"]}
    assert n["send"](n["a"], path, result, method="PUT").status_code == 422
    closed = n["send"](n["a"], path, {**result, "reason": "No hubo disponibilidad"}, method="PUT")
    assert closed.status_code == 200, closed.text
    assert closed.json()["confirmed"] == []
    assert closed.json()["completed_stages"] == ["received", "management", "closed"]


def test_profile_correction_is_scoped_and_recalculates_affinity(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability="A convenir")
    candidates = f"/requirements/{req['id']}/candidates"
    old = n["send"](n["admin"], candidates, method="GET").json()["candidates"][0]
    path = f"{candidates}/{lead_id}/profile"
    correction = {"field": "availability", "value": req["start_date"],
                  "evidence": "Fecha confirmada por el contacto", "revision": old["profile_revision"]}
    assert n["send"](n["a"], path, correction, method="PATCH").status_code == 403
    corrected = n["send"](n["admin"], path, correction, method="PATCH")
    assert corrected.status_code == 200, corrected.text
    assert n["send"](n["admin"], path, correction, method="PATCH").status_code == 409
    new = n["send"](n["admin"], candidates, method="GET").json()["candidates"][0]
    assert new["fit"]["compatibility"] > old["fit"]["compatibility"]
    assert new["tracking"]["review_stage"] == "incomplete"


def test_project_analysis_reads_recorded_transitions_and_assigned_deadlines(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    _approve(n, req, lead_id)
    assert n["send"](n["a"], "/project-analysis", method="GET").status_code == 403
    response = n["send"](n["admin"], "/project-analysis", method="GET")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["active"] == 1
    assert data["durations"]["approve"]["count"] == 1
    assert data["durations"]["confirm"] == {"count": 0, "days": None}
    assert data["deadlines"][0]["action"] == "Revisar prospectos"
    assert data["deadlines"][0]["responsible"] == "Residente A"
    assert any(row["name"] == "Residente A" and row["pending"] == 1 for row in data["people"])
    export = n["send"](n["admin"], "/project-analysis?export=deadlines", method="GET")
    assert export.status_code == 200 and "text/csv" in export.headers["content-type"]
    assert "Residente A" in export.text and "Revisar prospectos" in export.text
    assert n["send"](n["a"], "/project-analysis?export=deadlines", method="GET").status_code == 403



def test_project_analysis_includes_returned_requests_but_not_unsent_drafts(network):
    n = network
    submitted = n["send"](n["a"], "/requirements", request_body(n))
    assert submitted.status_code == 201, submitted.text
    req = submitted.json()
    draft = n["send"](n["a"], "/requirements", request_body(n, draft=True))
    assert draft.status_code == 201, draft.text
    returned = n["send"](n["admin"], f"/requirements/{req['id']}/return", {
        "version": req["version"], "reason": "Completar antecedentes del aviso",
    })
    assert returned.status_code == 200, returned.text
    assert returned.json()["state"] == "draft"

    response = n["send"](n["admin"], "/project-analysis", method="GET")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["active"] == 1
    assert data["deadline_total"] == 1
    row = data["deadlines"][0]
    assert row["id"] == req["id"]
    assert row["action"] == "Corregir solicitud devuelta"
    assert row["responsible"] == "Residente A"
    assert any(person["name"] == "Residente A" and person["pending"] == 1
               for person in data["people"])
    export = n["send"](n["admin"], "/project-analysis?export=deadlines", method="GET")
    assert export.status_code == 200, export.text
    assert "Corregir solicitud devuelta" in export.text



def test_requirements_hub_counts_filters_and_scope(network):
    n = network
    first = n["send"](n["a"], "/requirements", request_body(n)).json()
    second = n["send"](n["a"], "/requirements", request_body(n)).json()
    draft = n["send"](n["a"], "/requirements", request_body(n, draft=True)).json()
    foreign = n["send"](n["b"], "/requirements", {
        **request_body(n), "site_id": n["sites"][1],
    }).json()
    lead_id = _lead(n, display_name="Prospecto único de prueba")
    url = "/requirements?hub=true&mine=true"
    before = n["send"](n["a"], url + "&limit=1", method="GET")
    assert before.status_code == 200, before.text
    assert before.json()["counts"] == {"all": 3, "action": 1, "wait": 2, "done": 0}
    assert before.json()["total"] == 3
    assert before.json()["rows"][0]["id"] == draft["id"]
    assert before.json()["rows"][0]["workflow_task"]["action"] == "submit"
    management = n["send"](n["admin"], "/requirements?hub=true&hub_group=action", method="GET").json()
    assert first["id"] in {row["id"] for row in management["rows"]}
    assert next(row for row in management["rows"] if row["id"] == first["id"])["workflow_task"]["owner_role"] == "supervisor"
    assert n["send"](n["a"], url + "&q=Prospecto", method="GET").json()["total"] == 0

    _approve(n, first, lead_id)
    after = n["send"](n["a"], url + "&hub_group=action&limit=1", method="GET")
    assert after.status_code == 200, after.text
    assert after.json()["counts"] == {"all": 3, "action": 2, "wait": 1, "done": 0}
    assert after.json()["total"] == 2
    assert after.json()["rows"][0]["hub_group"] == "action"
    next_page = n["send"](n["a"], url + "&hub_group=action&limit=1&offset=1", method="GET").json()
    assert {after.json()["rows"][0]["id"], next_page["rows"][0]["id"]} == {draft["id"], first["id"]}
    by_contact = n["send"](n["a"], url + "&q=Prospecto", method="GET").json()
    assert [row["id"] for row in by_contact["rows"]] == [first["id"]]
    assert by_contact["counts"]["all"] == 3
    assert by_contact["matched_counts"]["all"] == 1
    assert by_contact["rows"][0]["workflow_task"]["action"] == "review"
    assert by_contact["rows"][0]["workflow_task"]["owner_id"] == n["a_user"]["id"]
    by_site = n["send"](n["a"], url + "&q=Brisas", method="GET").json()
    assert by_site["total"] == 3
    assert foreign["id"] not in {row["id"] for row in by_site["rows"]}
    assert n["send"](n["b"], url + "&q=Prospecto", method="GET").json()["total"] == 0
    other_scope = n["send"](n["b"], "/requirements?hub=true&mine=false", method="GET").json()
    assert first["id"] in {row["id"] for row in other_scope["rows"]}
    assert draft["id"] not in {row["id"] for row in other_scope["rows"]}
    assert n["send"](n["b"], "/requirements?hub=true&q=Prospecto", method="GET").json()["total"] == 0

    closed = n["send"](n["a"], f"/requirements/{second['id']}/search-closure", {
        "outcome": "no_agreement", "version": second["version"], "reason": "Sin disponibilidad",
    }, method="PUT")
    assert closed.status_code == 200, closed.text
    result = n["send"](n["a"], url + "&hub_group=done", method="GET").json()
    assert result["counts"] == {"all": 3, "action": 2, "wait": 0, "done": 1}
    assert result["rows"][0]["search_result"] == "no_agreement"
    assert result["rows"][0]["workflow_task"]["action"] == "result"
    assert result["rows"][0]["id"] == second["id"]
    path = f"/requirements/{first['id']}/candidates/{lead_id}/decision"
    selected = n["send"](n["a"], path, {"action":"select","version":2}, method="PUT")
    assert selected.status_code == 200, selected.text
    own_row = next(r for r in n["send"](n["a"], url, method="GET").json()["rows"] if r["id"] == first["id"])
    assert own_row["hub_names"] == ["Prospecto único de prueba"]
    other_row = next(r for r in n["send"](n["b"], "/requirements?hub=true", method="GET").json()["rows"] if r["id"] == first["id"])
    assert other_row["hub_names"] == []


def test_supervisor_can_control_chat_without_granting_messenger_consent(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    invitation = n["send"](n["admin"], "/users", {
        "name": "Supervisor de prueba", "email": "supervisor@network.example.cl",
        "role": "resident", "site_ids": [req["site_id"]], "can_review_network": True,
    })
    assert invitation.status_code == 201, invitation.text
    assert invitation.json()["user"]["can_review_network"]
    activation = n["admin"].post("/api/v1/auth/network-password", json={
        "token": invitation.json()["activation_path"].split("=", 1)[1], "password": PASSWORD,
    })
    assert activation.status_code == 200, activation.text
    supervisor = n["login"]("supervisor@network.example.cl")
    assert n["send"](supervisor, f"/requirements/{req['id']}", method="GET").json()["can_review_candidates"]
    external = n["send"](n["b"], "/requirements", {**request_body(n), "site_id": n["sites"][1]}).json()
    assert n["send"](supervisor, f"/requirements/{external['id']}/candidates", method="GET").status_code == 403
    overview = n["send"](supervisor, "/requirements?hub=true", method="GET").json()
    assert overview["management_counts"]["active"] == 1
    assert [row["id"] for row in overview["rows"]] == [req["id"]]
    assert overview["management_counts"]["incomplete"] == 1
    assert overview["rows"][0]["management_review"]["best_affinity"] == 80
    filtered = n["send"](supervisor, "/requirements?hub=true&management_group=incomplete&limit=1", method="GET").json()
    assert filtered["total"] == 1
    assert filtered["rows"][0]["id"] == req["id"]
    queue = n["send"](supervisor, "/publication-queue?state=review", method="GET")
    assert queue.status_code == 200, queue.text
    assert queue.json()["counts"] == {"review": 1}
    assert [row["id"] for row in queue.json()["rows"]] == [req["id"]]
    assert n["send"](n["a"], "/publication-queue", method="GET").status_code == 403
    assert not n["send"](supervisor, f"/publication-queue?site_id={external['site_id']}", method="GET").json()["rows"]
    assert "management_counts" not in n["send"](n["a"], "/requirements?hub=true", method="GET").json()
    root = f"/requirements/{req['id']}/candidates/{lead_id}"
    evaluated = n["send"](supervisor, root + "/decision", {
        "action": "evaluate", "version": 0, "evaluation": EVALUATION,
    }, method="PUT")
    assert evaluated.status_code == 200, evaluated.text
    ready = n["send"](supervisor, "/requirements?hub=true&management_group=ready", method="GET").json()
    assert ready["management_counts"]["ready"] == 1
    assert [row["management_review"]["ready"] for row in ready["rows"]] == [1]
    assert ready["management_counts"]["incomplete"] == 0
    approved = n["send"](supervisor, root + "/decision", {"action": "approve", "version": 1}, method="PUT")
    assert approved.status_code == 200, approved.text
    ctl = root + "/chat/control"
    assert n["send"](n["a"], ctl, {"paused": True}, method="PUT").status_code == 403
    assert n["send"](supervisor, ctl, {"paused": True}, method="PUT").json() == {"paused": True}
    assert n["send"](supervisor, root + "/chat", method="GET").json()["automation"] == {"paused": True}
    assert n["send"](supervisor, ctl, {"paused": False}, method="PUT").json() == {"paused": False}
    note = n["send"](supervisor, root + "/chat", {"channel": "internal", "message": "Revisión confirmada"})
    assert note.status_code == 202, note.text
    assert note.json()["author_role"] == "supervisor"
    another = n["send"](n["a"], "/requirements", request_body(n)).json()
    returned = n["send"](supervisor, f"/requirements/{another['id']}/return", {
        "version": another["version"], "reason": "Aclarar el alcance del aviso",
    })
    assert returned.status_code == 200, returned.text
    returned_queue = n["send"](supervisor, "/publication-queue?state=returned", method="GET").json()
    assert [row["id"] for row in returned_queue["rows"]] == [another["id"]]
    assert n["send"](supervisor, f"/requirements/{another['id']}", method="GET").status_code == 200
    assert n["send"](n["b"], f"/requirements/{another['id']}", method="GET").status_code == 404
    assert n["send"](n["a"], root + "/decision", {"action": "select", "version": 2}, method="PUT").status_code == 200
    assert n["send"](n["a"], root + "/decision", {"action": "confirm", "version": 3}, method="PUT").status_code == 200
    closed = n["send"](n["a"], f"/requirements/{req['id']}/search-closure", {
        "outcome": "agreement", "version": req["version"], "confirmed_ids": [lead_id],
    }, method="PUT")
    assert closed.status_code == 200, closed.text
    for client in (n["admin"], supervisor, n["a"]):
        result = n["send"](client, "/requirements?hub=true&hub_group=done", method="GET").json()
        assert [(row["id"], row["search_result"]) for row in result["rows"]] == [(req["id"], "agreement")]
    with n["Session"]() as db:
        assert not db.get(FacebookLead, lead_id).ai_consent


def test_only_admin_changes_worksite_public_location(network):
    n = network
    path = f"/sites/{n['sites'][0]}/public-location"
    first = {"public_location": "Concepción", "previous_location": ""}
    assert n["send"](n["a"], path, first, method="PATCH").status_code == 403
    saved = n["send"](n["admin"], path, first, method="PATCH")
    assert saved.status_code == 200, saved.text
    assert n["send"](n["admin"], path, {**first, "public_location": "Otro sector"}, method="PATCH").status_code == 409
    private = {"public_location": "Avenida 123", "previous_location": "Concepción"}
    assert n["send"](n["admin"], path, private, method="PATCH").status_code == 422
    sites = n["send"](n["a"], "/catalog", method="GET").json()["sites"]
    assert next(site for site in sites if site["id"] == n["sites"][0])["public_location"] == "Concepción"

    history_path = "/configuration/history"
    assert n["send"](n["a"], history_path, method="GET").status_code == 403
    history = n["send"](n["admin"], history_path, method="GET")
    assert history.status_code == 200, history.text
    assert [row["action"] for row in history.json()].count("Zona pública actualizada") == 1


def test_scoped_candidate_workspace_and_follow_up(network):
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability=requirement["start_date"])
    path = "/requirements/" + requirement["id"] + "/candidates"
    read = n["send"](n["admin"], path, method="GET")
    assert read.status_code == 200, read.text
    row = next(row for row in read.json()["candidates"] if row["id"] == lead_id)
    assert row["fit"]["compatibility"] == 100
    assert row["fit"]["data_coverage"] == 100
    assert row["tracking"]["stage"] == "suggested"
    assert read.json()["summary"]["interested"] == 0
    assert n["send"](n["b"], path, method="GET").status_code == 403

    version = _approve(n, requirement, lead_id)
    save_path = path + "/" + lead_id + "/follow-up"
    saved = n["send"](n["a"], save_path, {
        "stage": "interested", "note": "Interés confirmado por revisión humana",
        "follow_up_on": requirement["start_date"], "version": version,
    }, method="PUT")
    assert saved.status_code == 200, saved.text
    assert saved.json()["version"] == version + 1
    assert n["send"](n["a"], save_path, {
        "stage": "selected", "note": "", "version": 0,
    }, method="PUT").status_code == 409
    assert n["send"](n["b"], save_path, {
        "stage": "selected", "note": "", "version": 1,
    }, method="PUT").status_code == 403
    reread = n["send"](n["a"], path, method="GET").json()
    assert reread["summary"]["interested"] == 1
    assert reread["candidates"][0]["tracking"]["note"].startswith("Interés")
    with n["Session"]() as db:
        stored = db.query(NetworkCandidateFollowUp).filter_by(
            requirement_id=requirement["id"], lead_id=lead_id
        ).one()
        assert stored.stage == "interested"


def test_worksite_specialty_conflict_is_advisory_only(network):
    n = network
    req_body = request_body(n)
    req_body["specialty"] = "Electricidad"
    req_body["title"] = "Se necesita gasfiter"
    requirement = n["send"](n["a"], "/requirements", req_body).json()
    result = n["send"](n["a"],
                       "/requirements/" + requirement["id"] + "/candidates",
                       method="GET")
    assert result.status_code == 200, result.text
    assert result.json()["classification_warning"]
    original = n["send"](n["a"],
                         "/requirements/" + requirement["id"],
                         method="GET").json()
    assert original["specialty"] == "Electricidad"


def test_original_network_migration_cannot_create_new_candidate_table():
    """0.7 must not try to create the candidate foreign key before Facebook CRM."""
    from app.migrations.v0_7_0 import LEGACY_NETWORK_TABLES

    assert "network_requirements" in LEGACY_NETWORK_TABLES
    assert "network_candidate_followups" not in LEGACY_NETWORK_TABLES
    assert "network_facebook_posts" not in LEGACY_NETWORK_TABLES


def test_review_migration_keeps_legacy_tracking_without_approving_it(network):
    from sqlalchemy import text
    from app.migrations.network_candidate_review import upgrade

    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    path = f"/requirements/{req['id']}/candidates"
    result = n["send"](n["admin"], f"{path}/{lead_id}/follow-up", {
        "stage": "selected", "note": "Preselección anterior", "version": 0,
    }, method="PUT")
    assert result.status_code == 200, result.text

    with n["engine"].begin() as connection:
        connection.execute(text("ALTER TABLE network_candidate_followups DROP COLUMN review_stage"))
        connection.execute(text("ALTER TABLE network_candidate_followups DROP COLUMN review"))
        connection.execute(text("ALTER TABLE network_requirements DROP COLUMN search_outcome"))
        connection.execute(text("ALTER TABLE network_members DROP COLUMN can_review_network"))
        connection.execute(text("ALTER TABLE facebook_chat_messages DROP COLUMN operator_role"))
        connection.execute(text("ALTER TABLE facebook_leads DROP COLUMN directory_details"))
        upgrade(connection)
        upgrade(connection)

    candidate = n["send"](n["admin"], path, method="GET").json()["candidates"][0]
    assert candidate["tracking"]["stage"] == "selected"
    assert candidate["tracking"]["note"] == "Preselección anterior"
    assert candidate["tracking"]["review_stage"] == "incomplete"
    assert n["send"](n["a"], path, method="GET").json()["candidates"] == []


def test_contact_readiness_and_unknown_availability_never_score_as_100(network):
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability="mañana", contact_email="contacto@obra.cl")
    data = n["send"](n["admin"], "/requirements/" + requirement["id"] + "/candidates", method="GET").json()
    candidate = next(c for c in data["candidates"] if c["id"] == lead_id)
    assert candidate["fit"]["compatibility"] == 80
    assert candidate["fit"]["data_coverage"] == 80
    assert candidate["email"] == "contacto@obra.cl"
    assert candidate["phone"] == ""
    assert "fecha exacta" in " ".join(candidate["fit"]["missing"]).lower()
    assert candidate["profile"]["percent"] < 100 or candidate["email"]


def test_worksite_scoped_chat_and_resident_reply_queue(network, monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import app.network_candidates as workspace
    from app.facebook_crm_models import FacebookChatMessage
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability=requirement["start_date"])
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        lead.last_inbound_at = datetime.now(timezone.utc)
        db.add(FacebookChatMessage(
            org_id=lead.org_id, lead_id=lead_id, page_id=lead.page_id,
            direction="inbound", state="received", body="Hola, hago carpintería",
        ))
        org_id, page_id = lead.org_id, lead.page_id
    _approve(n, requirement, lead_id)
    path = "/requirements/" + requirement["id"] + "/candidates/" + lead_id + "/chat"
    read = n["send"](n["a"], path, method="GET")
    assert read.status_code == 200, read.text
    assert read.json()["messages"][0]["body"].startswith("Hola")
    assert n["send"](n["b"], path, method="GET").status_code == 403
    assert n["send"](n["b"], path, {"message": "Hola"}, method="POST").status_code == 403

    monkeypatch.setattr(workspace, "settings", lambda: SimpleNamespace(
        facebook_messaging_enabled=True, facebook_page_id=page_id,
        facebook_org_id=org_id,
    ))
    ready = n["send"](n["a"], path, method="GET")
    assert ready.status_code == 200 and ready.json()["can_reply"]
    queued = n["send"](n["a"], path, {"message": "Hola, ¿te acomoda conversar por aquí?"}, method="POST")
    assert queued.status_code == 202, queued.text
    assert queued.json()["state"] == "pending"
    assert queued.json()["author_role"] == "resident"
    assert queued.json()["author_name"] == "Residente A"
    assert n["send"](n["a"], path, {"message": "Hola, ¿te acomoda conversar por aquí?"}, method="POST").status_code == 409
    with n["Session"]() as db:
        row = db.get(FacebookChatMessage, queued.json()["id"])
        assert row.operator_id
        assert row.state == "pending"



def test_candidate_contact_opt_out_is_respected(network):
    """Missing phone/email is not permission to repeat a declined request."""
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, phone_opt_out=True, contact_phone="", contact_email="")
    _approve(n, requirement, lead_id)
    path = "/requirements/" + requirement["id"] + "/candidates"
    read = n["send"](n["a"], path, method="GET")
    assert read.status_code == 200, read.text
    candidate = next(item for item in read.json()["candidates"] if item["id"] == lead_id)
    assert candidate["phone_opt_out"]
    assert "Prefirió no facilitar" in candidate["contact_action"]
    assert "ofrecer compartir" not in candidate["contact_action"]


def test_resident_internal_chat_always_available_and_history_complete(network):
    from datetime import datetime, timedelta, timezone
    from app.facebook_crm_models import FacebookChatMessage
    from app.network_models import NetworkCandidateChatNote
    n = network
    requirement = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n)
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        lead.last_inbound_at = datetime.now(timezone.utc) - timedelta(days=30)
        for i in range(125):
            db.add(FacebookChatMessage(
                org_id=lead.org_id, lead_id=lead.id, page_id=lead.page_id,
                direction="inbound", state="received", body=f"Historial {i}",
                created_at=lead.last_inbound_at + timedelta(seconds=i),
            ))
    _approve(n, requirement, lead_id)
    path = "/requirements/" + requirement["id"] + "/candidates/" + lead_id + "/chat"
    read = n["send"](n["a"], path, method="GET").json()
    assert read["can_write"] and not read["can_reply"]
    assert len(read["messages"]) == 125
    assert read["messages"][0]["body"] == "Historial 0"
    assert n["send"](n["a"], path, {"message": "No permitido"}).status_code == 409
    saved = n["send"](n["a"], path, {"message": "Coordinar visita", "channel": "internal"})
    assert saved.status_code == 202, saved.text
    assert saved.json()["state"] == "internal"
    assert saved.json()["author_role"] == "resident"
    assert saved.json()["author_name"] == "Residente A"
    assert n["send"](n["b"], path, {"message": "Ajeno", "channel": "internal"}).status_code == 403
    assert n["send"](n["a"], path, {"message": "Coordinar visita", "channel": "internal"}).status_code == 409
    history = n["send"](n["a"], path, method="GET").json()["messages"]
    assert len(history) == 126 and history[-1]["channel"] == "internal"
    admin = n["send"](n["admin"], path, method="GET").json()
    assert admin["messages"] == history
    unchanged = n["send"](n["a"], path + "?known_revision=" + admin["revision"], method="GET").json()
    assert unchanged["messages"] is None and unchanged["can_write"]
    with n["Session"]() as db:
        assert db.query(FacebookChatMessage).filter_by(lead_id=lead_id).count() == 125
        note = db.query(NetworkCandidateChatNote).filter_by(lead_id=lead_id).one()
        assert note.author_id and note.requirement_id == requirement["id"]


def test_resident_manual_delivery_and_expired_claim(network, monkeypatch):
    from datetime import datetime, timezone
    from app.config import settings
    from app.facebook_crm_models import FacebookChatMessage
    import app.facebook_chat_worker as worker
    from test_facebook_crm import enable_messaging
    n = network
    enable_messaging(n, monkeypatch)
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, page_id=settings().facebook_page_id, psid="123456789012345",
                    last_inbound_at=datetime.now(timezone.utc))
    _approve(n, req, lead_id)
    path = "/requirements/" + req["id"] + "/candidates/" + lead_id + "/chat"
    delivered = []
    monkeypatch.setattr(worker, "graph_send", lambda *args: delivered.append(args[2]) or "synthetic-delivery")
    monkeypatch.setattr(worker, "graph_sender_action", lambda *args: None)
    first = n["send"](n["a"], path, {"message": "Visita mañana"})
    assert first.status_code == 202, first.text
    assert worker.process_chat_next(n["Session"])
    assert delivered == ["Visita mañana"]
    history = n["send"](n["admin"], path, method="GET").json()
    assert history["messages"][-1]["state"] == "sent"
    assert history["messages"][-1]["author_name"] == "Residente A"
    assert n["send"](n["a"], path, {"message": "Visita mañana"}).status_code == 409
    second = n["send"](n["a"], path, {"message": "Otra coordinación"})
    assert second.status_code == 202, second.text
    window = iter([True, False])
    monkeypatch.setattr(worker, "_within_24h", lambda lead: next(window))
    assert worker.process_chat_next(n["Session"])
    with n["Session"]() as db:
        assert db.get(FacebookChatMessage, second.json()["id"]).state == "failed"
    assert delivered == ["Visita mañana"]
    # Production API does not receive the sender token. Do not regress to read-only.
    monkeypatch.setenv("FACEBOOK_PAGE_TOKEN", "")
    settings.cache_clear()
    api_only = n["send"](n["a"], path, method="GET").json()
    assert api_only["can_write"] and api_only["can_reply"]
    monkeypatch.setenv("FACEBOOK_MESSAGING_ENABLED", "false")
    settings.cache_clear()
    blocked = n["send"](n["a"], path, method="GET").json()
    assert blocked["can_write"] and not blocked["can_reply"]


def test_resident_human_agent_five_day_reply(network, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.config import settings
    from app.facebook_crm_models import FacebookChatMessage, FacebookLead
    import app.facebook_chat_worker as worker
    from test_facebook_crm import enable_messaging
    n = network
    enable_messaging(n, monkeypatch)
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, page_id=settings().facebook_page_id, psid="123456789012345",
                    last_inbound_at=datetime.now(timezone.utc) - timedelta(days=5))
    _approve(n, req, lead_id)
    path = "/requirements/" + req["id"] + "/candidates/" + lead_id + "/chat"
    thread = n["send"](n["a"], path, method="GET").json()
    assert thread["can_reply"] and thread["reply_mode"] == "human_agent"
    assert n["send"](n["b"], path, {"message": "Respuesta", "human_response": True}).status_code == 403
    assert n["send"](n["a"], path, {"message": "Respuesta"}).status_code == 422
    queued = n["send"](n["a"], path, {"message": "Respuesta a tu consulta", "human_response": True})
    assert queued.status_code == 202, queued.text
    assert queued.json()["state"] == "pending"
    assert n["send"](n["a"], path, {"message": "Respuesta a tu consulta", "human_response": True}).status_code == 409
    payloads = []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): return b'{"message_id":"synthetic-human-1"}'
    class Opener:
        def open(self, request, timeout):
            import json
            payloads.append(json.loads(request.data))
            return Response()
    monkeypatch.setattr(worker, "_opener", Opener())
    assert worker.process_chat_next(n["Session"])
    assert payloads == [{"recipient": {"id": "123456789012345"}, "messaging_type": "MESSAGE_TAG",
                         "tag": "HUMAN_AGENT", "message": {"text": "Respuesta a tu consulta"}}]
    history = n["send"](n["a"], path, method="GET").json()["messages"]
    assert history[-1]["state"] == "sent" and history[-1]["author_name"] == "Residente A"
    with n["Session"].begin() as db:
        lead = db.get(FacebookLead, lead_id)
        db.add(FacebookChatMessage(org_id=lead.org_id, page_id=lead.page_id,
            lead_id=lead.id, direction="outbound", state="pending", body="Automático"))
    assert worker.process_chat_next(n["Session"])
    assert len(payloads) == 1
    next_reply = n["send"](n["a"], path, {"message": "Otra respuesta", "human_response": True})
    assert next_reply.status_code == 202, next_reply.text
    with n["Session"].begin() as db:
        db.get(FacebookLead, lead_id).last_inbound_at = datetime.now(timezone.utc) - timedelta(days=8)
    assert worker.process_chat_next(n["Session"])
    with n["Session"]() as db:
        assert db.get(FacebookChatMessage, next_reply.json()["id"]).state == "failed"
    expired = n["send"](n["a"], path, method="GET").json()
    assert not expired["can_reply"] and expired["can_write"]
    assert n["send"](n["a"], path, {"message": "Fuera de plazo", "human_response": True}).status_code == 409
    assert len(payloads) == 1


def test_handoff_rejects_incomplete_profile(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead = _lead(n, experience="")
    path = f"/requirements/{req['id']}/candidates/{lead}/decision"
    assert n["send"](n["admin"], path, {"action":"evaluate","version":0,"evaluation":EVALUATION}, method="PUT").status_code == 200
    result = n["send"](n["admin"], path, {"action":"approve","version":1}, method="PUT")
    assert result.status_code == 409
    assert "Experiencia" in result.json()["detail"]


def test_ready_requires_resolved_profile_and_notes_preserve_stage(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead_id = _lead(n, availability="A convenir")
    base = f"/requirements/{req['id']}/candidates"
    path = f"{base}/{lead_id}"
    saved = n["send"](n["admin"], path + "/decision", {
        "action": "evaluate", "version": 0, "evaluation": EVALUATION,
    }, method="PUT")
    assert saved.json()["review_stage"] == "incomplete"
    current = n["send"](n["admin"], base, method="GET").json()["candidates"][0]
    assert current["handoff"]["missing"] == ["Disponibilidad"]
    fixed = n["send"](n["admin"], path + "/profile", {
        "field": "availability", "value": req["start_date"],
        "evidence": "Fecha declarada por el contratista", "revision": current["profile_revision"],
    }, method="PATCH")
    assert fixed.status_code == 200, fixed.text
    readiness = n["send"](n["admin"], base, method="GET").json()
    assert readiness["review_counts"]["ready"] == 1
    assert readiness["review_counts"]["incomplete"] == 0
    note = n["send"](n["admin"], path + "/follow-up", {"version": 1, "note": "Dato confirmado"}, method="PUT")
    assert note.status_code == 200, note.text
    approved = n["send"](n["admin"], path + "/decision", {"action": "approve", "version": 2}, method="PUT")
    assert approved.status_code == 200, approved.text


def test_analysis_uses_each_candidates_own_cycle(network):
    from app.models import utcnow
    from app.network_models import NetworkRequirement
    from app.ops_models import OpsChange

    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    first = _lead(n)
    second = _lead(n, psid="second-analysis-prospect")
    _approve(n, req, first)
    _approve(n, req, second)
    path = f"/requirements/{req['id']}/candidates/{second}/decision"
    for version, action in enumerate(["select", "withdraw", "select", "confirm"], start=2):
        response = n["send"](n["a"], path, {"action": action, "version": version}, method="PUT")
        assert response.status_code == 200, response.text

    now = utcnow()
    hours_ago = iter([12, 10, 5, 4, 3, 2, 1, 0.5])
    with n["Session"].begin() as db:
        submitted_at = now - timedelta(hours=13)
        db.get(NetworkRequirement, req["id"]).created_at = submitted_at
        submission = db.query(OpsChange).filter_by(entity_id=req["id"], entity_type="network_requirement").one()
        submission.created_at = submitted_at
        events = db.query(OpsChange).filter_by(
            entity_id=req["id"], entity_type="network_candidate_decision",
        ).order_by(OpsChange.created_at, OpsChange.id)
        for event in events:
            event.created_at = now - timedelta(hours=next(hours_ago))
    response = n["send"](n["admin"], "/project-analysis", method="GET")
    assert response.status_code == 200, response.text
    metrics = {row["label"]: row for row in response.json()["stage_metrics"]}
    assert metrics["Selección"] == {"label": "Selección", "count": 2, "hours": 1.0}
    assert metrics["Acuerdo"] == {"label": "Acuerdo", "count": 1, "hours": 0.5}
    analysis = response.json()
    assert analysis["stage_compliance"] == {"on_time": 4, "measured": 4}
    assert {row["action"] for row in analysis["completed_stages"]} == {"Primera gestión", "Contacto habilitado", "Selección", "Acuerdo"}
    assert analysis["participation"]["used"] == 2
    filtered = n["send"](n["admin"], "/project-analysis?site_id="+req["site_id"], method="GET").json()
    assert filtered["participation"]["eligible"] < analysis["participation"]["eligible"]


def test_entry_documents_and_active_samples(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    lead = _lead(n)
    version = _approve(n, req, lead)
    base = f"/requirements/{req['id']}"
    decision = base + f"/candidates/{lead}/decision"
    assert n["send"](n["a"], decision, {"action":"select","version":version}, method="PUT").status_code == 200
    assert n["send"](n["a"], decision, {"action":"confirm","version":version+1}, method="PUT").status_code == 200
    assert n["send"](n["a"], base+"/search-closure", {"outcome":"agreement","confirmed_ids":[lead],"version":req["version"]}, method="PUT").status_code == 200
    path = base + f"/entry-documents/{lead}"
    payload = {"action":"prepare","revision":0,"email":"qa@example.cl","link":"https://example.cl/documentos"}
    assert n["send"](n["a"], path, payload, method="PUT").status_code == 403
    assert n["send"](n["admin"], path, {**payload,"link":"javascript:alert(1)"}, method="PUT").status_code == 422
    result = n["send"](n["admin"], path, payload, method="PUT")
    assert result.status_code == 200, result.text
    assert result.json()["entry_documents"][lead]["status"] == "draft"
    assert n["send"](n["admin"], path, {"action":"reviewed","revision":1}, method="PUT").status_code == 409
    for revision, action in enumerate(("sent","received","reviewed"), 1):
        result = n["send"](n["admin"], path, {"action":action,"revision":revision}, method="PUT")
        assert result.status_code == 200, result.text
    assert n["send"](n["a"], base, method="GET").json()["search_outcome"]["entry_documents"][lead]["status"] == "reviewed"
    assert n["send"](n["a"], "/activity-sample", {"section":"requirements"}).status_code == 200
    assert n["send"](n["a"], "/activity-sample", {"section":"invalid"}).status_code == 422
    data = n["send"](n["admin"], "/project-analysis?days=7", method="GET").json()
    person = next(p for p in data["people"] if p["id"] == n["a_user"]["id"])
    assert person["active_minutes"] == 1
    assert person["active_by_section"] == {"requirements":1}


def test_management_assignment_and_stage_goals_are_explicit(network):
    n = network
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    root = f"/requirements/{req['id']}/management-assignment"
    initial = n["send"](n["admin"], root, method="GET").json()
    assert initial["assignment"] is None
    admin_id = next(row["id"] for row in n["send"](n["admin"], "/users", method="GET").json()
                    if row["role"] == "admin")
    assert admin_id in {row["id"] for row in initial["eligible"]}
    payload = {"owner_id": admin_id, "revision": None, "management_hours": 36, "resident_hours": 12}
    assert n["send"](n["a"], root, payload, method="PUT").status_code == 403
    assert n["send"](n["admin"], root, {**payload, "owner_id": n["a_user"]["id"]}, method="PUT").status_code == 422
    result = n["send"](n["admin"], root, payload, method="PUT")
    assert result.status_code == 200, result.text
    assert result.json()["assignment"]["owner_id"] == admin_id
    assert n["send"](n["admin"], root, payload, method="PUT").status_code == 409
    report = n["send"](n["admin"], "/project-analysis", method="GET").json()
    row = next(item for item in report["deadlines"] if item["id"] == req["id"])
    assert row["responsible"]
    assert row["target_hours"] == 36
    assert row["stage_hours"] is not None
    assert next(p for p in report["people"] if p["id"] == admin_id)["pending"] == 1
    version = _approve(n, req, _lead(n))
    assert version == 2
    report = n["send"](n["admin"], "/project-analysis", method="GET").json()
    row = next(item for item in report["deadlines"] if item["id"] == req["id"])
    assert row["responsible"] == "Residente A"
    assert row["target_hours"] == 12


def test_network_configuration_zones_use_existing_worksite_scope(network):
    n = network
    zones = "/configuration/zones"
    assert n["send"](n["a"], "/configuration/summary", method="GET").status_code == 403
    response = n["send"](n["admin"], zones, {"name": "Biobío"})
    assert response.status_code == 201, response.text
    zone = response.json()
    assert n["send"](n["admin"], zones, {"name": "Biobio"}).status_code == 409
    req = n["send"](n["a"], "/requirements", request_body(n)).json()
    assignment = f"/configuration/sites/{req['site_id']}/zone"
    assert n["send"](n["a"], assignment, {"zone_id": zone["id"]}, method="PUT").status_code == 403
    assert n["send"](n["admin"], assignment, {"zone_id": zone["id"]}, method="PUT").status_code == 200
    result = n["send"](n["a"], "/requirements?hub=true&mine=true&zone=Biobío", method="GET")
    assert result.status_code == 200, result.text
    assert [(row["id"], row["hub_zone"]) for row in result.json()["rows"]] == [(req["id"], "Biobío")]
    summary = n["send"](n["admin"], "/configuration/summary", method="GET").json()
    assert summary["zones"] == [zone]
    assert summary["assignments"] == {req["site_id"]: zone["id"]}
    assert n["send"](n["admin"], zones+"/"+zone["id"], {"name": "Biobío", "active": False}, method="PUT").status_code == 200
    other = f"/configuration/sites/{n['sites'][1]}/zone"
    assert n["send"](n["admin"], other, {"zone_id": zone["id"]}, method="PUT").status_code == 409
    assert n["send"](n["a"], "/requirements", request_body(n)).status_code == 409
    assert n["send"](n["a"], f"/requirements/{req['id']}", method="GET").status_code == 200
    assert n["send"](n["admin"], assignment, {"zone_id": ""}, method="PUT").status_code == 200
    status = f"/configuration/sites/{req['site_id']}/status"
    assert n["send"](n["a"], status, {"active": False}, method="PUT").status_code == 403
    assert n["send"](n["admin"], status, {"active": False}, method="PUT").status_code == 200
    assert n["send"](n["a"], "/requirements", request_body(n)).status_code == 409
    assert n["send"](n["admin"], status, {"active": True}, method="PUT").status_code == 200
    assert n["send"](n["a"], "/requirements", request_body(n)).status_code == 201
    actions = [row["action"] for row in n["send"](n["admin"], "/configuration/history", method="GET").json()]
    assert "Zona de la obra actualizada" in actions
