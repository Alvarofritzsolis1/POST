#!/usr/bin/env bash
set -Eeuo pipefail
: "${GH_TOKEN:?Falta credencial temporal del trabajo de promoción}"
export DOCKER_CONFIG
DOCKER_CONFIG="$(mktemp -d)"
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
printf '%s' "$GH_TOKEN" | docker login ghcr.io -u "${GITHUB_ACTOR:?Falta actor de GitHub}" --password-stdin
python3 scripts/candidate_images.py promote "$GITHUB_SHA"
