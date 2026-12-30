#!/usr/bin/env bash
# Synthetic image round-trip: no network registry, VPS, secrets, or real data.
set -Eeuo pipefail
umask 077
root="$(mktemp -d)"
sha="${GITHUB_SHA:?}"
names=(backend frontend cpu-lora cpu-2b)
probe_container=""
probe_ref="galant-ci-rollback-probe-$$:original"
probe_tag="galant-ci-rollback-probe-$$:snapshot"
cleanup() {
    if [[ -n "$probe_container" ]]; then
        docker container rm "$probe_container" >/dev/null 2>&1 || true
    fi
    docker image rm "$probe_ref" "$probe_tag" >/dev/null 2>&1 || true
    for name in "${names[@]}"; do
        docker image rm "galant-ci-$name" "galant-candidate-$name:$sha" >/dev/null 2>&1 || true
    done
    rm -rf -- "$root"
}
trap cleanup EXIT
mkdir "$root/context" "$root/stage"
for name in "${names[@]}"; do
    printf '%s\n' "synthetic transport probe: $name" > "$root/context/marker"
    printf 'FROM scratch\nLABEL org.opencontainers.image.revision="%s"\nCOPY marker /marker\n' "$sha" > "$root/context/Dockerfile"
    docker build --quiet --tag "galant-ci-$name" "$root/context"
    docker save "galant-ci-$name" | zstd -q -o "$root/$name.tar.zst"
    docker image inspect "galant-ci-$name" --format '{{.Id}}' > "$root/$name.id"
    docker image rm "galant-ci-$name" >/dev/null
done
# Mimic transfer's exact archive list to a separate directory.
tar -C "$root" -cf - backend.tar.zst frontend.tar.zst cpu-lora.tar.zst cpu-2b.tar.zst \
    | tar -x -C "$root/stage" --no-same-owner --no-same-permissions
export GALANT_CANDIDATE_DIR="$root/stage"
export GITHUB_OUTPUT="$root/test-manifest"
python3 - "$root" "$sha" <<'PY'
import json, os, sys
from pathlib import Path
from scripts import candidate_images as ci
from scripts import rollback_image_store as store
root, sha = Path(sys.argv[1]), sys.argv[2]
images = {n: {"id": store.candidate_archive_config(root / (n + ".tar.zst"), sha)} for n in ci.SERVICES}
ci.write_manifest(sha, ci.transfer_images(images, root), "ssh")
out = dict(line.split("=", 1) for line in (root / "test-manifest").read_text().splitlines())
os.environ["GALANT_IMAGE_MANIFEST"] = out["manifest"]
ci.prepare(sha, root / "candidate.json")
services = json.loads((root / "candidate.json").read_text())["services"]
assert len(services) == 8
for name, group in ci.SERVICES.items():
    for service in group:
        ref = services[service]["image"]
        assert services[service]["pull_policy"] == "never"
        ci.inspect(ref, sha, images[name]["id"])
print("GALANT_TRANSPORT=verified_4_archives_8_services")

# Independent rollback archive must survive the removal of a Docker tag,
# and loading the verified archive must restore the exact CI image ID.
from scripts import rollback_image_store as store
import hashlib, io, subprocess, tarfile
doc = {"sha": sha, "transport": "ssh", "images": ci.transfer_images(images, root)}
store.preserve(root / "rollback-store", sha, root, doc)
store.verify_generation(root / "rollback-store", sha, doc)
recovery_tag = "galant-stable-synthetic-cpu-lora:rollback"
subprocess.run(["docker", "image", "rm", "galant-ci-cpu-lora", "galant-candidate-cpu-lora:" + sha], check=True)
assert store.recover_cached(root / "rollback-store", "galant-candidate-cpu-lora:" + sha,
                            images["cpu-lora"]["id"], "", recovery_tag)
ci.inspect(recovery_tag, sha, images["cpu-lora"]["id"])
subprocess.run(["docker", "image", "rm", recovery_tag], check=True)
print("GALANT_ROLLBACK_ARCHIVE=verified_real_docker_load")

# Exercise the content-reconstruction archive on the real Docker daemon.
# Build a synthetic manifest from the exact config/layer blobs exported by
# Docker itself; never inspect live container data. Supports either save layout.
raw = subprocess.check_output(["zstd", "-dc", str(root / "cpu-lora.tar.zst")])
blobs = {}
def add(data):
    d = "sha256:" + hashlib.sha256(data).hexdigest()
    blobs[d] = data
    return d
with tarfile.open(fileobj=io.BytesIO(raw)) as saved:
    entry = json.load(saved.extractfile("manifest.json"))[0]
    cfg = add(saved.extractfile(entry["Config"]).read())
    layers = []
    for path in entry["Layers"]:
        data = saved.extractfile(path).read()
        layer_type = ("application/vnd.oci.image.layer.v1.tar+gzip" if data.startswith(b"\x1f\x8b")
                      else "application/vnd.oci.image.layer.v1.tar+zstd" if data.startswith(b"\x28\xb5\x2f\xfd")
                      else "application/vnd.oci.image.layer.v1.tar")
        d = add(data)
        layers.append({"digest": d, "size": len(data), "mediaType": layer_type})
manifest = add(json.dumps({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                           "config": {"digest": cfg, "size": len(blobs[cfg]), "mediaType": "application/vnd.oci.image.config.v1+json"},
                           "layers": layers}, separators=(",", ":")).encode())
ref = "galant-recovered-synthetic:" + cfg.split(":")[1]
archive = root / "recovered-oci.tar"
orphan_index = "sha256:" + "e" * 64
assert store.make_archive(lambda digest, dest: dest.write_bytes(blobs[digest]), manifest, orphan_index, ref, archive, manifest) == cfg
subprocess.run(["docker", "image", "load", "--quiet", "--input", str(archive)], check=True)
# Loading OCI may create a different top-level index digest. The config
# must remain byte-identical; use the same proof and pinning as production.
if not store.image_config_matches(ref, cfg, sha):
    # This is a fictional image built above, not a VPS image or private data.
    # Show only digests and the parser failure to make any Engine regression actionable.
    print("synthetic expected config", cfg, "manifest", manifest, flush=True)
    for field in ("{{.Id}}", "{{json .Descriptor}}", "{{.Os}}/{{.Architecture}}"):
        proc = subprocess.run(["docker", "image", "inspect", "--format", field, ref], capture_output=True, text=True)
        print("synthetic inspect", field, proc.returncode, proc.stdout.strip(), flush=True)
    try:
        print("synthetic saved config", store.streamed_config_digest(["docker", "image", "save", ref], sha), flush=True)
    except (ValueError, KeyError, OSError, TypeError, tarfile.TarError, subprocess.SubprocessError) as error:
        print("synthetic archive parser", type(error).__name__, str(error), flush=True)
    raise AssertionError("Recovered image config differs")
assert not store.image_config_matches(ref, "sha256:" + "0" * 64, sha), "Wrong config accepted"
assert store.pin_config(ref, recovery_tag, cfg, sha), "Recovered rollback alias differs"
subprocess.run(["docker", "image", "rm", recovery_tag, ref], check=True)
print("GALANT_ROLLBACK_OCI=verified_real_docker_load")

PY

# Use the actual Docker daemon and snapshot function. The synthetic container
# is created but never started; its original mutable image name moves to a
# different image, so the rollback must preserve the container's actual ID.
docker image tag "galant-candidate-backend:$sha" "$probe_ref"
expected="$(docker image inspect --format '{{.Id}}' "$probe_ref")"
probe_container="$(docker create --entrypoint /marker "$probe_ref")"
docker image tag "galant-candidate-frontend:$sha" "$probe_ref"
[[ "$(docker image inspect --format '{{.Id}}' "$probe_ref")" != "$expected" ]]
source <(sed -n '/^snapshot_running_image() {/,/^# Capture the image actually running/p' scripts/update-preview.sh | sed '$d')
snapshot_running_image synthetic "$probe_container" "$probe_tag"
[[ "$(docker image inspect --format '{{.Id}}' "$probe_tag")" == "$expected" ]]
echo "GALANT_ROLLBACK_IMAGE=verified_exact_running_image_after_mutable_tag_move"

