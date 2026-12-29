"""Promote tested images only to verified private packages using job tokens."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

try:
    from .rollback_image_store import candidate_archive_config, image_config_matches, manifest_config_matches, record_runtime
except ImportError:
    from rollback_image_store import candidate_archive_config, image_config_matches, manifest_config_matches, record_runtime

OWNER = "alvarofritzsolis1"
SERVICES = {
    "backend": ("api", "worker", "facebook-publisher", "galancito-trainer", "max-power-controller"),
    "frontend": ("frontend",),
    "cpu-lora": ("cpu-lora-manager",),
    "cpu-2b": ("cpu-2b-manager",),
}
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")


class RegistryPrivacyError(ValueError):
    """Private package metadata could not be positively established."""


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def registry(name):
    return f"ghcr.io/{OWNER}/galant-{name}"


def get_package(name):
    """Query one known package; the namespace-wide list fails for Actions tokens."""
    if name not in SERVICES:
        raise ValueError("Unexpected package name")
    endpoint = f"/users/{OWNER}/packages/container/galant-{name}"
    result = subprocess.run(
        ["gh", "api", "--include", "--method", "GET",
         "-H", "Accept: application/vnd.github+json",
         "-H", "X-GitHub-Api-Version: 2022-11-28", endpoint],
        capture_output=True, text=True, timeout=30,
    )
    headers, separator, body = result.stdout.partition("\n\n")
    status_line = headers.splitlines()[0] if headers else ""
    match = re.fullmatch(r"HTTP/\S+ (\d{3})(?: .*)?", status_line)
    status = int(match.group(1)) if match else None
    if status == 404 and result.returncode != 0:
        # Missing or not visible to this token. At most an inert marker can
        # be pushed; real candidates still require positive private metadata.
        return None
    if status != 200 or result.returncode != 0 or not separator:
        raise RuntimeError(f"Cannot verify registry package galant-{name} (HTTP {status or 'unknown'})")
    package = json.loads(body)
    if not isinstance(package, dict):
        raise ValueError("Unexpected registry metadata")
    return package


def list_packages():
    packages = {}
    for name in SERVICES:
        package = get_package(name)
        if package is not None:
            # Key by the requested name so malformed metadata cannot masquerade
            # as absence and trigger a bootstrap.
            packages["galant-" + name] = package
    return packages


def check_private(name, packages=None):
    if name not in SERVICES:
        raise ValueError("Unexpected package name")
    package = get_package(name) if packages is None else packages.get("galant-" + name)
    if (not package or package.get("visibility") != "private"
            or package.get("package_type") != "container"
            or package.get("owner", {}).get("login", "").lower() != OWNER
            or package.get("name") != "galant-" + name):
        raise RegistryPrivacyError("A verified private package is required: " + name)


def ensure_private_packages():
    packages = list_packages()
    missing = [name for name in SERVICES if "galant-" + name not in packages]
    # Reject public or malformed packages BEFORE doing any writes.
    for name in SERVICES:
        if name not in missing:
            check_private(name, packages)
    if missing:
        # First publication defaults to private. Bootstrap only a FROM scratch
        # marker, never an application image, credential or private data.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "marker").write_text("GALANT registry initialization\n", encoding="utf-8")
            (root / "Dockerfile").write_text(
                'FROM scratch\nLABEL org.opencontainers.image.source="https://github.com/Alvarofritzsolis1/POST"\n'
                'COPY marker /marker\n', encoding="utf-8")
            run("docker", "build", "--tag", "galant-registry-bootstrap:local", tmp)
            for name in missing:
                tag = registry(name) + ":registry-bootstrap"
                run("docker", "tag", "galant-registry-bootstrap:local", tag)
                run("docker", "push", tag)
        # Metadata can lag the registry. Never promote real images until all
        # four packages are verifiably private, even after a successful push.
        for attempt in range(6):
            packages = list_packages()
            if all("galant-" + name in packages for name in SERVICES):
                break
            if attempt < 5:
                time.sleep(5)
    for name in SERVICES:
        check_private(name, packages)


def inspect(ref, sha, expected, digest=None):
    info = json.loads(run("docker", "image", "inspect", ref))[0]
    if not DIGEST.fullmatch(expected) or info["Config"]["Labels"]["org.opencontainers.image.revision"] != sha:
        raise ValueError("Unexpected image identity or commit")
    if info["Id"] not in (expected, digest):
        metadata = info.get("Descriptor") or {}
        descriptor = metadata.get("digest") or metadata.get("Digest", "")
        if (not manifest_config_matches(descriptor, expected, sha, allow_index=True)
                and not image_config_matches(ref, expected, sha)):
            raise ValueError("Unexpected image identity or commit")


def archive_digest(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as archive:
        for chunk in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def transfer_images(images, candidate_dir):
    """Bind the encrypted SSH transport to the archives actually loaded in CI."""
    return {name: {"id": image["id"],
                   "archive_sha256": archive_digest(Path(candidate_dir) / (name + ".tar.zst"))}
            for name, image in images.items()}


def write_manifest(sha, images, transport):
    encoded = base64.b64encode(json.dumps(
        {"sha": sha, "images": images, "transport": transport}).encode()).decode()
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("manifest=" + encoded, file=out)
        print("transport=" + transport, file=out)


def promote(sha):
    if (os.environ["GITHUB_REF"] != "refs/heads/main" or os.environ["GITHUB_SHA"] != sha
            or os.environ["GITHUB_REPOSITORY"].lower() != OWNER + "/post"
            or os.environ["GITHUB_EVENT_NAME"] not in ("push", "workflow_dispatch")):
        raise ValueError("Not a protected release")
    images = {}
    for name in SERVICES:
        root = Path(os.environ["RUNNER_TEMP"]) / "candidate"
        image_id = (root / (name + ".id")).read_text().strip()
        ref = "galant-ci-" + name
        inspect(ref, sha, image_id)
        # CI's local Engine ID can also be an index. Transfer canonical
        # config identity from the tested archive, not that Engine's ID.
        config = candidate_archive_config(root / (name + ".tar.zst"), sha)
        inspect(ref, sha, config)
        images[name] = {"id": config}
    try:
        ensure_private_packages()
    except RegistryPrivacyError:
        # Never push application layers unless ALL destinations are confirmed
        # private. Direct, host-verified SSH is an independent secure transport.
        print("GHCR privacy not verified; using encrypted SSH for tested candidates", flush=True)
        write_manifest(sha, transfer_images(images, Path(os.environ["RUNNER_TEMP"]) / "candidate"), "ssh")
        return
    for name, image in images.items():
        # Re-evaluate visibility immediately before each real image push.
        check_private(name)
        tag = registry(name) + ":" + sha
        run("docker", "tag", "galant-ci-" + name, tag)
        inspect(tag, sha, image["id"])
        output = run("docker", "push", tag)
        matches = re.findall(r"digest: (sha256:[a-f0-9]{64})", output)
        if len(matches) != 1:
            raise ValueError("No unique registry digest")
        ref = registry(name) + "@" + matches[0]
        manifest = json.loads(run("docker", "buildx", "imagetools", "inspect", "--raw", ref))
        if manifest["config"]["digest"] != image["id"]:
            raise ValueError("Registry did not serve the tested image")
        check_private(name)
        image["digest"] = matches[0]
        print(ref)
    write_manifest(sha, images, "registry")


def resolve_manifest(encoded, sha):
    doc = json.loads(base64.b64decode(encoded, validate=True))
    images = doc["images"]
    transport = doc.get("transport", "registry")
    if doc["sha"] != sha or set(images) != set(SERVICES):
        raise ValueError("Incomplete or stale candidate")
    if transport not in ("registry", "ssh"):
        raise ValueError("Invalid candidate transport")
    field = "digest" if transport == "registry" else "archive_sha256"
    for image in images.values():
        if set(image) != {"id", field} or not all(
                isinstance(image[k], str) and DIGEST.fullmatch(image[k]) for k in ("id", field)):
            raise ValueError("Invalid digest")
    return transport, images


def resolve(encoded, sha):
    return resolve_manifest(encoded, sha)[1]


def prepare(sha, dest):
    transport, images = resolve_manifest(os.environ["GALANT_IMAGE_MANIFEST"], sha)
    services = {}
    if transport == "ssh":
        root = Path(os.environ["GALANT_CANDIDATE_DIR"])
        # Verify all transferred bytes before loading any archives.
        for name, image in images.items():
            if archive_digest(root / (name + ".tar.zst")) != image["archive_sha256"]:
                raise ValueError("Transferred archive hash mismatch: " + name)
        for name, image in images.items():
            archive = root / (name + ".tar.zst")
            run("docker", "load", "--input", str(archive))
            ref = "galant-ci-" + name
            inspect(ref, sha, image["id"])
            target = "galant-candidate-" + name + ":" + sha
            # The freshly loaded name has already passed exact ID and SHA
            # validation. Some daemon stores reject tagging by raw config ID;
            # use the verified name, and independently verify the resulting tag.
            run("docker", "tag", ref, target)
            inspect(target, sha, image["id"])
            services.update({service: {"image": target, "pull_policy": "never"}
                             for service in SERVICES[name]})
        Path(dest).write_text(json.dumps({"services": services}))
        return

    def fetch(name):
        image = images[name]
        ref = registry(name) + "@" + image["digest"]
        config = os.environ.get("GALANT_REGISTRY_CONFIG")
        run("docker", *(("--config", config) if config else ()), "pull", ref)
        inspect(ref, sha, image["id"], image["digest"])
        return {service: {"image": ref, "pull_policy": "never"} for service in SERVICES[name]}

    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(fetch, SERVICES):
            services.update(result)
    Path(dest).write_text(json.dumps({"services": services}))


def verify(sha, *compose):
    transport, images = resolve_manifest(os.environ["GALANT_IMAGE_MANIFEST"], sha)
    records = {}
    root = os.environ.get("GALANT_ROLLBACK_STORE") if transport == "ssh" else None
    for name, image in images.items():
        for service in SERVICES[name]:
            container = run(*compose, "ps", "--status", "running", "-q", service)
            if not container:
                raise ValueError(f"Missing running container for {service}")
            actual = run("docker", "inspect", "--format", "{{.Image}}", container)
            manifest = ""
            if root or actual not in (image["id"], image.get("digest", image["id"])):
                try:
                    manifest = run("docker", "container", "inspect", "--format",
                                   "{{if .ImageManifestDescriptor}}{{.ImageManifestDescriptor.Digest}}{{end}}", container)
                except subprocess.CalledProcessError:
                    manifest = ""
                if not DIGEST.fullmatch(manifest):
                    manifest = ""
            if actual not in (image["id"], image.get("digest", image["id"])):
                if not manifest_config_matches(manifest, image["id"], sha):
                    raise ValueError(f"Unexpected running image for {service}")
            if root:
                records[service] = {"group": name, "id": actual, "manifest": manifest, "config": image["id"]}
    if root:
        record_runtime(root, sha, records)


if __name__ == "__main__":
    action, sha, *args = sys.argv[1:]
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise SystemExit("Invalid SHA")
    {"promote": promote, "prepare": prepare, "verify": verify}[action](sha, *args)
