"""Private documents, direct URLs, and administrator activity in a shared organization."""
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from sqlalchemy import select
from app.config import settings
from app.models import User
from app.security import hash_password
from app.javiera_v166_models import JavieraLocalIssue, JavieraLocalBatch
from test_control_api import env, login
from test_javiera_v166 import setup_dossier, BASE

STUDIO = "/api/v1/javiera/studio"


def test_private_history_and_drafts_for_two_preventionists(env, tmp_path, monkeypatch):
    client, sessions = env
    monkeypatch.setenv("DOCUMENT_DIR", str(tmp_path))
    settings.cache_clear()
    admin = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, admin)
    path = STUDIO + "/dossiers/" + dossier["id"]
    accounts = ["privacy-a@example.cl", "privacy-b@example.cl"]
    identities = {}
    with sessions.begin() as db:
        org = db.scalar(select(User).where(User.email == "a@example.cl")).org_id
        for email in accounts:
            user = User(org_id=org, email=email, role="preventionist",
                        password_hash=hash_password("password-valid-2026"))
            db.add(user)
            db.flush()
            identities[email] = user.id

    drafts = {}
    for email in accounts:
        headers = login(client, email)
        response = client.post(path + "/drafts", headers=headers, json={"code": "ppe_delivery", "guided": True})
        assert response.status_code == 200, response.text
        drafts[email] = response.json()

    import fitz
    with fitz.open() as sample:
        sample.new_page().insert_text((60, 60), "Documento de auditoría QA")
        raw = sample.tobytes()
    digest = sha256(raw).hexdigest()
    folder = tmp_path / org / "javiera-v166" / dossier["id"]
    folder.mkdir(parents=True)
    issues = {}
    batches = {}
    with sessions.begin() as db:
        for i, email in enumerate(accounts):
            file = folder / f"issue-{i}.pdf"
            file.write_bytes(raw)
            issue = JavieraLocalIssue(org_id=org, dossier_id=dossier["id"],
                code="ppe_delivery", dossier_revision=1, template_revision=1,
                snapshot={"source": "native", "draft": drafts[email]["id"]},
                sha256=digest, storage_path=str(file), issued_by=identities[email])
            db.add(issue)
            db.flush()
            issues[email] = issue.id
            batch = JavieraLocalBatch(org_id=org, dossier_id=dossier["id"], codes=["ppe_delivery"],
                results=[{"ok": True, "id": issue.id, "code": issue.code, "package_sha256": digest}],
                storage_path=str(file), created_by=identities[email])
            db.add(batch)
            db.flush()
            batches[email] = batch.id
        # Even a package owned by A must not expose a PDF from B.
        mixed = JavieraLocalBatch(org_id=org, dossier_id=dossier["id"], codes=["ppe_delivery"],
            results=[{"ok": True, "id": issues[accounts[1]], "code": "ppe_delivery", "package_sha256": digest}],
            storage_path=str(file), created_by=identities[accounts[0]])
        db.add(mixed)
        db.flush()
        mixed_id = mixed.id

    for email, other in (accounts, accounts[::-1]):
        headers = login(client, email)
        history = client.get(BASE + "/history", headers=headers).json()
        assert history["scope"] == "mine"
        assert {r["id"] for r in history["issues"]} == {issues[email]}
        assert {r["id"] for r in history["batches"]} == {batches[email]}
        assert client.get(BASE + "/issues/" + issues[email] + "/pdf", headers=headers).status_code == 200
        assert client.get(BASE + "/issues/" + issues[other] + "/pdf", headers=headers).status_code == 404
        assert client.post(BASE + "/issues/download", json={"ids": [issues[email]]}).status_code == 403
        own = client.post(BASE + "/issues/download", headers=headers, json={"ids": [issues[email]]})
        assert own.status_code == 200, own.text
        assert own.headers["content-type"] == "application/zip"
        with ZipFile(BytesIO(own.content)) as bundle:
            assert len(bundle.namelist()) == 1
            assert bundle.read(bundle.namelist()[0]) == raw
        assert client.post(BASE + "/issues/download", headers=headers, json={"ids": [issues[email], issues[other]]}).status_code == 404
        printed = client.post(BASE + "/issues/download", headers=headers, json={"ids": [issues[email]], "format": "pdf"})
        assert printed.status_code == 200, printed.text
        with fitz.open(stream=printed.content, filetype="pdf") as doc:
            assert len(doc) == 1 and "Documento" in doc[0].get_text()
        assert client.post(BASE + "/issues/download", headers=headers, json={"ids": [issues[email], issues[other]], "format": "pdf"}).status_code == 404
        assert client.get(BASE + "/batches/" + batches[email] + "/pdf", headers=headers).status_code == 200
        assert client.get(BASE + "/batches/" + batches[other] + "/pdf", headers=headers).status_code == 404
        assert client.get(BASE + "/batches/" + mixed_id + "/pdf", headers=headers).status_code == 404
        assert {r["id"] for r in client.get(path + "/drafts", headers=headers).json()} == {drafts[email]["id"]}
        foreign = drafts[other]
        target = STUDIO + "/drafts/" + foreign["id"]
        assert client.get(target + "/pdf", headers=headers).status_code == 404
        assert client.put(target, headers=headers, json={"expected_revision": foreign["revision"], "content": foreign["content"]}).status_code == 404
        assert client.post(path + "/issue", headers=headers, json={"documents": [{"id": foreign["id"], "revision": foreign["revision"]}]}).status_code == 404

    headers = login(client, "a@example.cl")
    history = client.get(BASE + "/history", headers=headers).json()
    assert history["scope"] == "all"
    assert {r["issued_by_name"] for r in history["issues"]} == set(accounts)
    assert {r["id"] for r in client.get(path + "/drafts", headers=headers).json()} == {d["id"] for d in drafts.values()}
    for email in accounts:
        assert client.get(BASE + "/issues/" + issues[email] + "/pdf", headers=headers).status_code == 200

    printed = client.post(BASE + "/issues/download", headers=headers, json={"ids": list(issues.values()), "format": "pdf"})
    assert printed.status_code == 200, printed.text
    with fitz.open(stream=printed.content, filetype="pdf") as doc:
        assert len(doc) == len(issues)
    package = client.post(BASE + "/issues/download", headers=headers, json={"ids": list(issues.values())})
    assert package.status_code == 200
    with ZipFile(BytesIO(package.content)) as bundle:
        assert len(bundle.namelist()) == len(set(bundle.namelist())) == 2
        assert all(bundle.read(name) == raw for name in bundle.namelist())
    headers = login(client, "outside@example.cl")
    assert client.get(BASE + "/history", headers=headers).json()["issues"] == []
    assert client.get(BASE + "/issues/" + issues[accounts[0]] + "/pdf", headers=headers).status_code == 404
    assert client.post(BASE + "/issues/download", headers=headers, json={"ids": [issues[accounts[0]]]}).status_code == 404
