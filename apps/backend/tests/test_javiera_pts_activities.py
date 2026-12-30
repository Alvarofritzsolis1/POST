"""Activity catalog, print parity and company scope."""
import fitz

from app.javiera_formats import initial
from app.javiera_pts_activities import activity_catalog, activity_profile
from app.javiera_pts_profiles import apply_profile, profiles
from app.javiera_studio import render_draft
from test_control_api import env, login
from test_javiera_v166 import setup_dossier, BASE

ROOT = "/api/v1/javiera/studio"


def test_every_role_has_multiple_distinct_printable_activities():
    catalogue = activity_catalog()
    assert set(catalogue) == set(profiles()) and len(catalogue) == 25
    for role, activities in catalogue.items():
        assert len(activities) >= 2
        stage_sets = []
        for activity in activities:
            profile = activity_profile(role, activity)
            assert profile and profile["stages"]
            stage_sets.append(tuple(s[0] for s in profile["stages"]))
            content = initial("pts", {
                "role": role, "site": {"name": "Obra QA"},
                "employer": {"name": "Empresa QA", "rut": "10.000.111-K"},
                "event": {"date": "2026-12-01", "pts_code": "PTS-QA", "pts_version": "1",
                          "pts_scope": profile["scope"], "control_references": profile["prerequisites"],
                          "work_front": "Obra QA", "emergency_plan": "Plan de prueba QA",
                          "stop_conditions": profile["stop"], "work_closeout": profile["stages"][-1][-1]},
            }, activity)
            apply_profile(content, profile)
            with fitz.open(stream=render_draft("pts", content), filetype="pdf") as proof:
                assert len(proof) >= 2
                for page in proof:
                    assert "galilea" not in page.get_text().casefold()
                    assert "PTS-QA" in page.get_text()
                    assert all(b[0] >= -1 and b[1] >= -1 and b[2] <= page.rect.width+1 and b[3] <= page.rect.height+1
                               for b in page.get_text("blocks"))
        assert len(set(stage_sets)) == len(activities), role


def test_company_pts_guided_activity_uses_only_selected_scope(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    firm, _, _, payload = setup_dossier(client, headers)
    company = client.post(BASE + "/dossiers", headers=headers, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "relationship": "contractor", "selected_codes": ["pts"]}).json()
    path = ROOT + "/dossiers/" + company["id"] + "/drafts"
    activity = activity_catalog()["MOLDAJERO"][0]
    response = client.post(path, headers=headers, json={
        "code": "pts", "role": "MOLDAJERO", "activity": activity, "guided": True})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["provenance"]["reference"]["activity"] == activity
    assert draft["provenance"]["reference"]["source"] == "javiera_pts_por_actividad"
    assert not draft["status"]["missing_fields"], draft["status"]
    assert not draft["content"]["values"].get("worker.name")
    assert draft["status"]["can_issue"], draft["status"]
    assert "Desmolde y desapuntalamiento" not in [b["title"] for b in draft["content"]["blocks"]]
    draft["content"]["values"]["extra.activity"] = "Desmolde y desapuntalamiento"
    changed = client.put(ROOT + "/drafts/" + draft["id"], headers=headers, json={
        "expected_revision": draft["revision"], "content": draft["content"]})
    assert changed.status_code == 409


def test_receipt_links_multiple_exact_company_pts_and_rejects_duplicate_or_outside(env):
    from sqlalchemy import select
    from app.javiera_v166_models import JavieraLocalDossier, JavieraLocalIssue
    from app.models import User
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, worker, payload = setup_dossier(client, headers)
    company = client.post(BASE + "/dossiers", headers=headers, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "relationship": "contractor", "selected_codes": ["pts"]}).json()
    folios = []
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        record = db.get(JavieraLocalDossier, company["id"])
        for i, activity in enumerate(activity_catalog()["CARPINTERO"][:2], 1):
            issue = JavieraLocalIssue(org_id=record.org_id, dossier_id=record.id, code="pts",
                dossier_revision=record.revision, template_revision=1,
                snapshot={"content": {"title": "PTS " + activity, "values": {
                    "employer.name": firm["name"], "employer.rut": firm["rut"],
                    "site.name": company["site_name"], "role": "CARPINTERO",
                    "event.pts_code": f"PTS-QA-{i}", "event.pts_version": "1",
                    "event.date": "2026-01-01", "extra.activity": activity}}},
                sha256="0"*64, storage_path="synthetic-test-only", issued_by=user.id)
            db.add(issue)
            db.flush()
            folios.append(issue.id)
    path = ROOT + "/dossiers/" + worker["id"] + "/drafts"
    draft = client.post(path, headers=headers, json={"code":"pts_receipt", "guided":True,
                        "role":"CARPINTERO"}).json()
    draft["content"]["values"]["event.pts_folio"] = "\n".join(folios)
    saved = client.put(ROOT+"/drafts/"+draft["id"], headers=headers, json={
        "expected_revision":draft["revision"], "content":draft["content"]})
    assert saved.status_code == 200, saved.text
    draft = saved.json()
    assert draft["content"]["values"]["event.pts_code"] == "PTS-QA-1\nPTS-QA-2"
    pdf = client.get(ROOT+"/drafts/"+draft["id"]+"/pdf", headers=headers)
    assert pdf.status_code == 200, pdf.text
    with fitz.open(stream=pdf.content, filetype="pdf") as proof:
        text = "".join(page.get_text() for page in proof)
        assert all(folio in text for folio in folios)
        assert "PTS-QA-1" in text and "PTS-QA-2" in text
    draft["content"]["values"]["event.pts_folio"] = "\n".join([folios[0], folios[0]])
    duplicate = client.put(ROOT+"/drafts/"+draft["id"], headers=headers, json={
        "expected_revision":draft["revision"], "content":draft["content"]})
    assert duplicate.status_code == 422
    draft["content"]["values"]["event.pts_folio"] = folios[0] + "\n" + "not-an-eligible-folio"
    outside = client.put(ROOT+"/drafts/"+draft["id"], headers=headers, json={
        "expected_revision":draft["revision"], "content":draft["content"]})
    assert outside.status_code == 422
