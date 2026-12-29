"""Promote tested images only to existing private packages. No registry setup."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

OWNER = "alvarofritzsolis1"
SERVICES = {
    "backend": ("api", "worker", "facebook-publisher", "galancito-trainer", "max-power-controller"),
    "frontend": ("frontend",),
    "cpu-lora": ("cpu-lora-manager",),
    "cpu-2b": ("cpu-2b-manager",),
}
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def registry(name):
    return f"ghcr.io/{OWNER}/galant-{name}"


def check_private(name):
    package = json.loads(run("gh", "api", f"/user/packages/container/galant-{name}"))
    if (package["visibility"] != "private" or package["package_type"] != "container"
            or package["owner"]["login"].lower() != OWNER or package["name"] != "galant-" + name):
        raise ValueError("A pre-existing private package is required")


def inspect(ref, sha, expected, digest=None):
    info = json.loads(run("docker", "image", "inspect", ref))[0]
    if ((info["Id"] != expected and (not digest or info["Id"] != digest)) or not DIGEST.fullmatch(expected)
            or info["Config"]["Labels"]["org.opencontainers.image.revision"] != sha):
        raise ValueError("Unexpected image identity or commit")


def promote(sha):
    if (os.environ["GITHUB_REF"] != "refs/heads/main" or os.environ["GITHUB_SHA"] != sha
            or os.environ["GITHUB_REPOSITORY"].lower() != OWNER + "/post"
            or os.environ["GITHUB_EVENT_NAME"] not in ("push", "workflow_dispatch")):
        raise ValueError("Not a protected release")
    images = {}
    for name in SERVICES:
        check_private(name)
        image_id = (Path(os.environ["RUNNER_TEMP"]) / "candidate" / (name + ".id")).read_text().strip()
        inspect("galant-ci-" + name, sha, image_id)
        images[name] = {"id": image_id}
    for name, image in images.items():
        tag = registry(name) + ":" + sha
        run("docker", "tag", image["id"], tag)
        output = run("docker", "push", tag)
        matches = re.findall(r"digest: (sha256:[a-f0-9]{64})", output)
        if len(matches) != 1:
            raise ValueError("No unique registry digest")
        ref = registry(name) + "@" + matches[0]
        manifest = json.loads(run("docker", "buildx", "imagetools", "inspect", "--raw", ref))
        if manifest["config"]["digest"] != image["id"]:
            raise ValueError("Registry did not serve the tested image")
        image["digest"] = matches[0]
        print(ref)
    encoded = base64.b64encode(json.dumps({"sha": sha, "images": images}).encode()).decode()
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("manifest=" + encoded, file=out)


def resolve(encoded, sha):
    doc = json.loads(base64.b64decode(encoded, validate=True))
    images = doc["images"]
    if doc["sha"] != sha or set(images) != set(SERVICES):
        raise ValueError("Incomplete or stale candidate")
    for image in images.values():
        if not all(DIGEST.fullmatch(image[k]) for k in ("id", "digest")):
            raise ValueError("Invalid digest")
    return images


def prepare(sha, dest):
    images = resolve(os.environ["GALANT_IMAGE_MANIFEST"], sha)

    def fetch(name):
        image = images[name]
        ref = registry(name) + "@" + image["digest"]
        run("docker", "pull", ref)
        inspect(ref, sha, image["id"], image["digest"])
        return {service: {"image": ref, "pull_policy": "never"} for service in SERVICES[name]}

    services = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(fetch, SERVICES):
            services.update(result)
    Path(dest).write_text(json.dumps({"services": services}))


def verify(sha, *compose):
    for name, image in resolve(os.environ["GALANT_IMAGE_MANIFEST"], sha).items():
        for service in SERVICES[name]:
            container = run(*compose, "ps", "--status", "running", "-q", service)
            if not container or run("docker", "inspect", "--format", "{{.Image}}", container) not in (image["id"], image["digest"]):
                raise ValueError(f"Unexpected running image for {service}")


if __name__ == "__main__":
    action, sha, *args = sys.argv[1:]
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise SystemExit("Invalid SHA")
    {"promote": promote, "prepare": prepare, "verify": verify}[action](sha, *args)
