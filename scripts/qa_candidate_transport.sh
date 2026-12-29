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
root, sha = Path(sys.argv[1]), sys.argv[2]
images = {n: {"id": (root / (n + ".id")).read_text().strip()} for n in ci.SERVICES}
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
