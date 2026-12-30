"""Recover and preserve exact image content, independently of mutable Docker tags.
No container filesystem, user volume, environment variable or DB content is exported.
"""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
TAG = re.compile(r"galant-recovered-[a-z0-9-]+:[a-f0-9]{64}")
MANIFEST_TYPES = {"application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"}
CONFIG_TYPES = {"application/vnd.oci.image.config.v1+json", "application/vnd.docker.container.image.v1+json"}
LAYER_TYPES = {"application/vnd.oci.image.layer.v1.tar", "application/vnd.oci.image.layer.v1.tar+gzip", "application/vnd.oci.image.layer.v1.tar+zstd", "application/vnd.docker.image.rootfs.diff.tar.gzip", "application/vnd.docker.image.rootfs.diff.tar"}


def validate_digest(digest):
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("invalid image digest")
    return digest


def verify_blob(path, digest, size=None):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            h.update(block)
    if "sha256:" + h.hexdigest() != digest or (size is not None and path.stat().st_size != size):
        raise ValueError("image blob digest or size mismatch")


def checked_descriptor(value, allowed):
    if not isinstance(value, dict) or value.get("mediaType") not in allowed:
        raise ValueError("unsupported image descriptor")
    digest = validate_digest(value.get("digest"))
    size = value.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ValueError("invalid image blob size")
    return digest, size


def add_json(tar, name, value):
    raw = json.dumps(value, separators=(",", ":")).encode()
    info = tarfile.TarInfo(name)
    info.size = len(raw)
    info.mode = 0o600
    tar.addfile(info, io.BytesIO(raw))


def make_archive(fetch, manifest_digest, expected_id, tag, dest, trusted_manifest=""):
    """fetch(digest, Path) writes exact stored blob. Fail closed before Docker load."""
    validate_digest(manifest_digest)
    validate_digest(expected_id)
    if trusted_manifest:
        validate_digest(trusted_manifest)
        if manifest_digest != trusted_manifest:
            raise ValueError("manifest disagrees with running container descriptor")
    if not TAG.fullmatch(tag):
        raise ValueError("invalid recovery alias")
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError("recovery archive exists")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        temp = Path(tmp)
        manifest_path = temp / "manifest"
        fetch(manifest_digest, manifest_path)
        verify_blob(manifest_path, manifest_digest)
        if manifest_path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("not a small platform manifest")
        m = json.loads(manifest_path.read_bytes())
        if m.get("schemaVersion") != 2 or m.get("mediaType") not in MANIFEST_TYPES or not isinstance(m.get("layers"), list):
            raise ValueError("not a supported platform manifest")
        config, config_size = checked_descriptor(m["config"], CONFIG_TYPES)
        if expected_id not in (config, manifest_digest) and manifest_digest != trusted_manifest:
            raise ValueError("manifest is not the running image")
        layers = [checked_descriptor(layer, LAYER_TYPES) for layer in m["layers"]]
        if sum(size for _, size in layers) + config_size + max([size for _, size in layers] or [0]) + 512 * 1024**2 > shutil.disk_usage(temp).free:
            raise OSError("insufficient temporary disk space for exact recovery")
        config_path = temp / "config"
        fetch(config, config_path)
        verify_blob(config_path, config, config_size)
        if config_size > 4 * 1024 * 1024:
            raise ValueError("oversized config")
        c = json.loads(config_path.read_bytes())
        if c.get("rootfs", {}).get("type") != "layers" or len(c["rootfs"].get("diff_ids", [])) != len(layers):
            raise ValueError("invalid image config layers")
        for d in c["rootfs"]["diff_ids"]:
            validate_digest(d)
        platform = {k: c[k] for k in ("os", "architecture", "variant", "os.version", "os.features") if k in c}
        if platform.get("os") != "linux" or not isinstance(platform.get("architecture"), str) or not platform["architecture"]:
            raise ValueError("missing or unsupported image platform")
        pending = temp / "recovery.tar"
        blobpath = lambda digest: "blobs/sha256/" + digest.split(":", 1)[1]
        with tarfile.open(pending, "w") as tar:
            add_json(tar, "oci-layout", {"imageLayoutVersion": "1.0.0"})
            add_json(tar, "index.json", {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.index.v1+json", "manifests": [{"mediaType": m["mediaType"], "digest": manifest_digest, "size": manifest_path.stat().st_size, "platform": platform, "annotations": {"org.opencontainers.image.ref.name": tag, "io.containerd.image.name": "docker.io/library/" + tag}}]})
            tar.add(manifest_path, arcname=blobpath(manifest_digest), recursive=False)
            tar.add(config_path, arcname=blobpath(config), recursive=False)
            # Containerd must import the OCI descriptor unchanged. Do not
            # include a legacy manifest that could select another conversion.
            # Classic-store recovery uses the verified Docker save archive.
            seen = {manifest_digest, config}
            for d, size in layers:
                if d in seen:
                    continue
                layer = temp / "layer"
                fetch(d, layer)
                verify_blob(layer, d, size)
                tar.add(layer, arcname=blobpath(d), recursive=False)
                layer.unlink()
                seen.add(d)
        pending.replace(dest)
        return config

NAMES = ("backend", "frontend", "cpu-lora", "cpu-2b")
REV = re.compile(r"[a-f0-9]{40}")
CANDIDATE = re.compile(r"galant-candidate-(backend|frontend|cpu-lora|cpu-2b):([a-f0-9]{40})")
STABLE = re.compile(r"galant-stable-[a-z0-9-]+:rollback")


def cmd(*args, timeout=30):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=timeout).decode().strip()


def private_directory(root, *, create=False):
    root = Path(root)
    if create:
        try:
            root.mkdir(mode=0o700)
        except FileExistsError:
            pass
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("rollback storage is not owner-only")
    return root


def archive_sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def validated_manifest(doc, revision):
    if not REV.fullmatch(revision) or doc.get("sha") != revision or doc.get("transport") != "ssh":
        raise ValueError("invalid archived revision")
    images = doc["images"]
    if set(images) != set(NAMES):
        raise ValueError("incomplete rollback archives")
    for image in images.values():
        if set(image) != {"id", "archive_sha256"}:
            raise ValueError("invalid rollback image metadata")
        validate_digest(image["id"])
        validate_digest(image["archive_sha256"])
    return images


def checked_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("rollback archive not private regular file")
    return path


def read_generation(root, revision):
    if not REV.fullmatch(revision):
        raise ValueError("invalid rollback revision")
    folder = private_directory(root / revision)
    doc = json.loads(checked_file(folder / "manifest.json").read_text())
    return folder, doc, validated_manifest(doc, revision)


def verify_generation(root, revision, expected):
    folder, doc, images = read_generation(root, revision)
    if doc != expected:
        raise ValueError("rollback generation manifest mismatch")
    for name, image in images.items():
        if archive_sha(checked_file(folder / (name + ".tar.zst"))) != image["archive_sha256"]:
            raise ValueError("rollback archive corrupted")


def preserve(root, revision, source, doc):
    """Store the exact already-tested SSH archives before any service changes."""
    images = validated_manifest(doc, revision)
    root = private_directory(root, create=True)
    target = root / revision
    if target.exists() or target.is_symlink():
        verify_generation(root, revision, doc)
        return
    source = Path(source)
    size = sum((source / (n + ".tar.zst")).stat().st_size for n in NAMES)
    if shutil.disk_usage(root).free < size + 2 * 1024**3:
        raise OSError("not enough free disk for independently recoverable images")
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=root) as td:
        staging = Path(td) / "generation"
        staging.mkdir(mode=0o700)
        for name, image in images.items():
            path = staging / (name + ".tar.zst")
            with (source / path.name).open("rb") as src, path.open("xb") as dst:
                os.fchmod(dst.fileno(), 0o600)
                shutil.copyfileobj(src, dst, 1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            if archive_sha(path) != image["archive_sha256"]:
                raise ValueError("copied archive digest mismatch")
        with (staging / "manifest.json").open("x") as f:
            os.fchmod(f.fileno(), 0o600)
            json.dump(doc, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        # The generation only becomes visible after all four archive hashes pass.
        staging.rename(target)
    verify_generation(root, revision, doc)


def exact_image(ref, identity, manifest=""):
    try:
        current = cmd("docker", "image", "inspect", "--format", "{{.Id}}", ref)
        if current == identity:
            return True
        if manifest:
            return cmd("docker", "image", "inspect", "--format",
                       "{{if .Descriptor}}{{.Descriptor.Digest}}{{end}}", ref) == manifest
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def pin(ref, target, identity, manifest=""):
    if not STABLE.fullmatch(target) or not exact_image(ref, identity, manifest):
        return False
    cmd("docker", "image", "tag", ref, target)
    return exact_image(target, identity, manifest)


def recover_cached(root, original, identity, manifest, target):
    match = CANDIDATE.fullmatch(original)
    if not match:
        return False
    name, revision = match.groups()
    folder, _, images = read_generation(private_directory(root), revision)
    info = images[name]
    config = info["id"]
    if config != identity:
        # A recorded runtime proof links the old index/manifest identity to
        # this exact CI config even if the daemon itself lost its metadata.
        if not manifest:
            return False
        runtime_path = folder / "runtime.json"
        matched = False
        if runtime_path.exists():
            runtime = json.loads(checked_file(runtime_path).read_text())
            service = target.removeprefix("galant-stable-").removesuffix(":rollback")
            proof = runtime.get(service, {})
            matched = (proof.get("id") == identity and proof.get("manifest") == manifest
                       and proof.get("config") == config and proof.get("group") == name)
        if not matched and not manifest_config_matches(manifest, config, revision):
            return False
    archive = checked_file(folder / (name + ".tar.zst"))
    if archive_sha(archive) != info["archive_sha256"]:
        raise ValueError("stored image archive failed verification")
    cmd("docker", "image", "load", "--quiet", "--input", str(archive), timeout=600)
    ref = "galant-ci-" + name
    if not image_config_matches(ref, config, revision):
        raise ValueError("restored archive image or revision mismatch")
    cmd("docker", "image", "tag", ref, target)
    return image_config_matches(target, config, revision)


def local_manifest_candidates(listing, identity, manifest):
    """Never search arbitrary container data; only known digest/manifest metadata."""
    existing = {line.split()[0] for line in listing.splitlines()
                if line.split() and DIGEST.fullmatch(line.split()[0])}
    if manifest:
        return [manifest] if manifest in existing else []
    candidates = [identity]
    for line in listing.splitlines():
        fields = line.split()
        if fields and fields[0] in existing and ("containerd.io/gc.ref.content.config=" + identity) in line:
            candidates.append(fields[0])
    return list(dict.fromkeys(c for c in candidates if c in existing))


def content_sources():
    if shutil.which("ctr"):
        for socket in ("/var/run/docker/containerd/containerd.sock", "/run/docker/containerd/containerd.sock", "/run/containerd/containerd.sock"):
            if Path(socket).is_socket():
                yield ("ctr", "--address", socket, "--namespace", "moby", "content")


def manifest_config_matches(descriptor, expected_config, revision=None, allow_index=False):
    """Prove a Docker manifest references the exact CI config digest.

    Docker classic returns config ID; containerd-backed Engine can expose
    a platform manifest or index digest instead. Never equate mutable names.
    """
    if not DIGEST.fullmatch(descriptor or "") or not DIGEST.fullmatch(expected_config or ""):
        return False
    import platform
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    for base in content_sources():
        def read_json(digest):
            validate_digest(digest)
            # Only manifest/config JSON descriptor bytes are read.
            raw = subprocess.check_output([*base, "get", digest], stderr=subprocess.DEVNULL, timeout=20)
            if len(raw) > 4 * 1024 * 1024 or "sha256:" + hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("content descriptor hash mismatch")
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("invalid content descriptor")
            return value
        def check(digest, depth):
            doc = read_json(digest)
            if isinstance(doc.get("config"), dict):
                if doc["config"].get("digest") != expected_config:
                    return False
                config = read_json(expected_config)
                return revision is None or config.get("config", {}).get("Labels", {}).get("org.opencontainers.image.revision") == revision
            if not depth:
                return False
            entries = doc.get("manifests", [])
            matching = [item for item in entries if item.get("platform", {}).get("os") == "linux"
                        and item.get("platform", {}).get("architecture") == arch]
            if not matching and len(entries) == 1 and not entries[0].get("platform"):
                matching = entries
            return len(matching) == 1 and check(matching[0]["digest"], depth - 1)
        try:
            if check(descriptor, 2 if allow_index else 0):
                return True
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
    return False


def archive_config_digest(stream, revision=None):
    """Read only single-platform image metadata from a Docker save stream.
    The config digest is calculated from its bytes, not the daemon's index ID.
    No extraction, container filesystem access, or metadata logging.
    """
    manifest = None
    configs = {}
    max_json = 4 * 1024 * 1024
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if name == "manifest.json":
                if manifest is not None or not member.isfile() or member.size > max_json:
                    raise ValueError("ambiguous image archive manifest")
                manifest = json.load(tar.extractfile(member))
            elif re.fullmatch(r"(?:[a-f0-9]{64}\.json|blobs/sha256/[a-f0-9]{64})", name):
                if not member.isfile() or member.size > max_json:
                    continue
                raw = tar.extractfile(member).read()
                try:
                    doc = json.loads(raw)
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(doc, dict) or not isinstance(doc.get("rootfs"), dict):
                    continue
                rootfs = doc["rootfs"]
                diff_ids = rootfs.get("diff_ids")
                if rootfs.get("type") != "layers" or not isinstance(diff_ids, list):
                    continue
                if not all(isinstance(d, str) and DIGEST.fullmatch(d) for d in diff_ids):
                    continue
                digest = "sha256:" + hashlib.sha256(raw).hexdigest()
                if name in configs:
                    raise ValueError("duplicate image config")
                labels = (doc.get("config") or {}).get("Labels") or {}
                configs[name] = (digest, labels.get("org.opencontainers.image.revision"), len(diff_ids))
    if not isinstance(manifest, list) or len(manifest) != 1:
        raise ValueError("single-platform Docker archive required")
    entry = manifest[0]
    name = entry["Config"].removeprefix("./")
    digest, actual_revision, layer_count = configs[name]
    if not isinstance(entry.get("Layers"), list) or len(entry["Layers"]) != layer_count:
        raise ValueError("image archive layer count mismatch")
    if revision is not None and actual_revision != revision:
        raise ValueError("image archive revision mismatch")
    return digest


def streamed_config_digest(args, revision=None):
    # A bounded local stream avoids writing multi-gigabyte duplicate archives.
    # Only image config hashes are returned; never emit any archive bytes.
    with subprocess.Popen(["timeout", "600", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        try:
            result = archive_config_digest(process.stdout, revision)
            while process.stdout.read(1024 * 1024):
                pass
            if process.wait(timeout=10) != 0:
                raise ValueError("image archive stream failed")
            return result
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def candidate_archive_config(path, revision):
    return streamed_config_digest(["zstd", "-dc", str(path)], revision)


def image_config_matches(ref, config, revision=None):
    try:
        local_id = cmd("docker", "image", "inspect", "--format", "{{.Id}}", ref)
        if local_id == config:
            if revision is None:
                return True
            return cmd("docker", "image", "inspect", "--format",
                       '{{index .Config.Labels "org.opencontainers.image.revision"}}', ref) == revision
        if manifest_config_matches(local_id, config, revision, allow_index=True):
            return True
        descriptor = cmd("docker", "image", "inspect", "--format",
                         "{{if .Descriptor}}{{.Descriptor.Digest}}{{end}}", ref)
        if descriptor != local_id and manifest_config_matches(descriptor, config, revision, allow_index=True):
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    # Some Engine versions expose a new index ID after OCI import, and CI
    # may have Docker access but no permission to query containerd directly.
    # Prove the same config via the named IMAGE's Docker save representation.
    try:
        return streamed_config_digest(["docker", "image", "save", ref], revision) == config
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.SubprocessError):
        return False


def pin_config(ref, target, config, revision=None):
    if not STABLE.fullmatch(target) or not image_config_matches(ref, config, revision):
        return False
    cmd("docker", "image", "tag", ref, target)
    return image_config_matches(target, config, revision)


def record_runtime(root, revision, records):
    folder, _, images = read_generation(private_directory(root), revision)
    for service, record in records.items():
        validate_digest(record["id"])
        if record["manifest"]:
            validate_digest(record["manifest"])
        if record["group"] not in images or record["config"] != images[record["group"]]["id"]:
            raise ValueError("invalid runtime image proof")
    path = folder / "runtime.json"
    with tempfile.NamedTemporaryFile(mode="w", prefix=".runtime-", dir=folder, delete=False) as stream:
        pending = Path(stream.name)
        json.dump(records, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def recover_content(service, identity, manifest, target, temp):
    # Docker's managed containerd store, never a container snapshot or filesystem.
    for base in content_sources():
        try:
            listing = cmd(*base, "ls", timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        for candidate in local_manifest_candidates(listing, identity, manifest):
            try:
                with tempfile.TemporaryDirectory(dir=temp, prefix="recover-") as td:
                    folder = Path(td)
                    archive = folder / "verified.tar"
                    def fetch(digest, path):
                        validate_digest(digest)
                        with path.open("xb") as stream:
                            subprocess.run([*base, "get", digest], stdout=stream, stderr=subprocess.DEVNULL,
                                           check=True, timeout=180)
                    alias = "galant-recovered-" + service + ":" + identity.split(":")[1]
                    # Recovery from this content store uses OCI. Classic Docker
                    # has no orphaned containerd descriptor to recover.
                    config = make_archive(fetch, candidate, identity, alias, archive, manifest)
                    cmd("docker", "image", "load", "--quiet", "--input", str(archive), timeout=600)
                    if pin(alias, target, identity, manifest):
                        return (cmd("docker", "image", "inspect", "--format", "{{.Id}}", target), manifest)
                    # With containerd, Container.Image can be an old index ID,
                    # while ImageManifestDescriptor identifies the actual
                    # running platform image. If the exact trusted manifest
                    # was recovered, the loaded config digest is also proof.
                    if manifest and candidate == manifest and pin_config(alias, target, config):
                        return (cmd("docker", "image", "inspect", "--format", "{{.Id}}", target), manifest)
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                # Do not emit content, config or daemon metadata into workflow logs.
                continue
    return False


def recover(root, service, identity, manifest, original, target, temp):
    validate_digest(identity)
    if manifest:
        validate_digest(manifest)
    if not re.fullmatch(r"[a-z0-9-]+", service) or target != "galant-stable-" + service + ":rollback":
        raise ValueError("unapproved rollback alias")
    try:
        if recover_cached(root, original, identity, manifest, target):
            return ("verified_archive", cmd("docker", "image", "inspect", "--format", "{{.Id}}", target), manifest or "-")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        pass
    proof = recover_content(service, identity, manifest, target, temp)
    if proof:
        verified_id, verified_manifest = proof
        return ("verified_local_content", verified_id, verified_manifest or "-")
    raise ValueError("exact rollback image could not be recovered")


def retain(root, *revisions):
    """Only remove recognized inactive image-archive generations after success."""
    keep = set(revisions)
    if len(keep) < 1 or not all(REV.fullmatch(r) for r in keep):
        raise ValueError("invalid archive retention set")
    root = private_directory(root)
    allowed = {n + ".tar.zst" for n in NAMES} | {"manifest.json"}
    for folder in root.iterdir():
        if not REV.fullmatch(folder.name) or folder.name in keep:
            continue
        try:
            checked, _, _ = read_generation(root, folder.name)
            fields = {p.name for p in checked.iterdir()}
            if fields not in (allowed, allowed | {"runtime.json"}):
                continue
            for name in fields:
                checked_file(checked / name)
            for name in fields:
                (checked / name).unlink()
            checked.rmdir()
        except (OSError, ValueError, KeyError, TypeError):
            # Do not remove unknown files, directories, symlinks or data.
            continue


def main():
    action, *args = sys.argv[1:]
    try:
        if action == "preserve":
            root, rev = args
            doc = json.loads(base64.b64decode(os.environ["GALANT_IMAGE_MANIFEST"], validate=True))
            if doc.get("transport") == "ssh":
                preserve(root, rev, os.environ["GALANT_CANDIDATE_DIR"], doc)
                print("GALANT_IMAGE_ARCHIVE=verified_independent")
            elif doc.get("transport", "registry") != "registry":
                raise ValueError("invalid transport")
        elif action == "recover":
            mode, identity, manifest = recover(*args)
            print(mode, validate_digest(identity), manifest)
        elif action == "retain":
            retain(*args)
        else:
            raise ValueError("unknown rollback archive action")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("GALANT_IMAGE_RECOVERY=not_verified", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

