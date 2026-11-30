#!/usr/bin/env python3
"""One release reservation, based on the exact current main; never merges or deploys."""
from __future__ import annotations
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path
from check_auto_release import FILES, api_version, release_tuple, release_versions

REPO = "Alvarofritzsolis1/POST"
DEPLOY_WORKFLOWS = ("deploy-preview.yml", "galant-deploy-manual.yml")
RELEASE_FILES = set(FILES) | {"CHANGELOG.md"}

def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def gh(path):
    return json.loads(run("gh", "api", "repos/" + REPO + "/" + path))

def next_version(old):
    major, minor, patch, _ = release_tuple(old)
    return f"{major}.{minor}.{patch + 1}-rc1"

def check_release_diff(old, new, branch, changed, parent, base):
    if old == new or not set(changed).intersection(FILES):
        if branch.startswith("release/"):
            raise ValueError("Una rama de publicación debe incrementar la versión.")
        return False
    if branch != "release/" + next_version(old):
        raise ValueError("Numeración reservada al coordinador: release/" + next_version(old))
    if new != next_version(old):
        raise ValueError("El número no es el siguiente de main.")
    if set(FILES) - set(changed) or set(changed) - RELEASE_FILES:
        raise ValueError("El PR de publicación solo puede cambiar los tres archivos de versión y CHANGELOG.md.")
    if parent != base:
        raise ValueError("La publicación debe partir directamente del SHA actual de main.")
    return True

def active_deployments():
    active = []
    for workflow in DEPLOY_WORKFLOWS:
        # GitHub can return a stale total_count with an empty status-filtered
        # list. Read the actual runs, including older queued/waiting releases.
        page = 1
        while True:
            data = gh(f"actions/workflows/{workflow}/runs?branch=main&per_page=100&page={page}")
            runs = data["workflow_runs"]
            if page == 1 and data["total_count"] and not runs:
                raise ValueError("GitHub no devolvió las ejecuciones de " + workflow + "; no se puede comprobar el despliegue activo.")
            active.extend(run["html_url"] for run in runs if run["status"] != "completed")
            if len(runs) < 100:
                break
            page += 1
    return active

def git_source(ref):
    return lambda path: run("git", "show", f"{ref}:{path}")

def plan():
    run("git", "fetch", "--no-tags", "origin", "main")
    base = run("git", "rev-parse", "FETCH_HEAD")
    if gh("branches/main")["commit"]["sha"] != base:
        raise ValueError("main cambió durante la consulta; repetir desde la nueva revisión.")
    old = release_versions(git_source(base))
    new = next_version(old)
    branch = "release/" + new
    active = active_deployments()
    if active:
        raise ValueError("Hay una publicación en curso: " + ", ".join(active))
    existing = run("git", "ls-remote", "--heads", "origin", "refs/heads/" + branch)
    if existing:
        raise ValueError("La versión ya está reservada: " + branch + ". Reutiliza esa rama; no crees otra.")
    return base, old, new, branch

def prepare(base, old, new, branch, summary):
    # Work on a detached temporary tree; never touch the caller's edits.
    with tempfile.TemporaryDirectory(prefix="galant-publish-") as tmp:
        work = Path(tmp) / "checkout"
        run("git", "worktree", "add", "--detach", str(work), base)
        try:
            for path in FILES:
                target = work / path
                original = target.read_text(encoding="utf-8")
                expected = 2 if path.endswith("package-lock.json") else 1
                if original.count('"' + old + '"') != expected:
                    raise ValueError("Estructura de versión inesperada: " + path)
                target.write_text(original.replace('"' + old + '"', '"' + new + '"'), encoding="utf-8")
            changelog = work / "CHANGELOG.md"
            changelog.write_text(f"## {new} — Publicación coordinada\n\n- {summary}\n\n" + changelog.read_text(encoding="utf-8"), encoding="utf-8")
            if release_versions(lambda path: (work / path).read_text(encoding="utf-8")) != new:
                raise ValueError("Las versiones no coinciden.")
            run("git", "add", *FILES, "CHANGELOG.md", cwd=work)
            run("git", "commit", "-m", f"release: {new}", cwd=work)
            if gh("branches/main")["commit"]["sha"] != base or active_deployments():
                raise ValueError("main cambió o se inició un despliegue; no se reserva la versión.")
            # Empty expected SHA means the remote ref MUST NOT exist. Two chats
            # choosing the same version cannot both reserve it.
            ref = "refs/heads/" + branch
            run("git", "push", "--force-with-lease=" + ref + ":", "origin", "HEAD:" + ref, cwd=work)
        finally:
            run("git", "worktree", "remove", "--force", str(work))
    # If PR creation fails, the reservation remains; recover that same branch.
    return run("gh", "pr", "create", "--repo", REPO, "--base", "main", "--head", branch,
               "--title", f"GALANT {new} — publicación centralizada",
               "--body", f"Base exacta: {base}\n\n{summary}\n\nRevisar CI y despliegue activo antes de fusionar.\n",
               "--draft")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true", help="Reservar la rama y abrir un PR en borrador")
    parser.add_argument("--summary", default="")
    args = parser.parse_args()
    try:
        base, old, new, branch = plan()
        print(f"main: {base}\nVersión actual: {old}\nSiguiente: {new}\nRama: {branch}")
        if args.prepare:
            if not args.summary.strip():
                raise ValueError("--summary es obligatorio con --prepare")
            print(prepare(base, old, new, branch, args.summary.strip()))
        else:
            print("Consulta únicamente; no se han creado ramas ni publicaciones.")
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError) as exc:
        parser.exit(1, f"PUBLICACIÓN DETENIDA: {exc}\n")

if __name__ == "__main__":
    main()
