#!/usr/bin/env bash
# The archive and its hash must come from a single immutable Actions artifact.
set -Eeuo pipefail
cd "${RUNNER_TEMP:?}/candidate"
for image in "$@"; do
    [[ "$image" =~ ^(backend|frontend|cpu-lora|cpu-2b)$ ]] || exit 64
    sha256sum -c "$image.sha256"
    zstd -dc "$image.tar.zst" | docker load
    tag="galant-ci-$image"
    actual="$(docker image inspect "$tag" --format '{{.Id}}')"
    expected="$(cat "$image.id")"
    [[ "$actual" == "$expected" ]] || { echo "Image ID mismatch for $image, $actual != $expected" >&2; exit 1; }
    revision="$(docker image inspect "$tag" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')"
    [[ "$revision" == "$GITHUB_SHA" ]] || { echo "Wrong revision for $image" >&2; exit 1; }
done
