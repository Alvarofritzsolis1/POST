#!/usr/bin/env bash
set -Eeuo pipefail
: "${GH_TOKEN:?Falta autorización del registro privado en GALANT-VPS}"
export DOCKER_CONFIG
DOCKER_CONFIG="$(mktemp -d)"
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
printf '%s' "$GH_TOKEN" | docker login ghcr.io -u Alvarofritzsolis1 --password-stdin
python3 scripts/candidate_images.py promote "$GITHUB_SHA"
