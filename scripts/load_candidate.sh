#!/usr/bin/env bash
# The archive and its hash must come from a single immutable Actions artifact.
set -Eeuo pipefail
cd "${RUNNER_TEMP:?}/candidate"
for image in "$@"; do
    [[ "$image" =~ ^(backend|frontend|cpu-lora|cpu-2b)$ ]] || exit 64
    sha256sum -c "$image.sha256"
    zstd -dc "$image.tar.zst" | docker load
    tag="galant-ci-$image"
    test "$(docker image inspect "$tag" --format '{{.Id}}')" = "$(cat "$image.id")"
    test "$(docker image inspect "$tag" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')" = "$GITHUB_SHA"
done
