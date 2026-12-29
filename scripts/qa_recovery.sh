#!/usr/bin/env bash
# Only the hosted, synthetic project. No production variables, volumes or data.
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ -f .env.qa && ! -f .env.preview ]]
qa=(docker compose -p galant-post-qa --env-file .env.qa -f docker-compose.preview.yml -f docker-compose.qa.yml)
api_id() { "${qa[@]}" ps -q api; }
stable="$(docker inspect --format '{{.Image}}' "$(api_id)")"
[[ "$stable" == "$(docker image inspect galant-ci-backend --format '{{.Id}}')" ]]
docker tag "$stable" galant-qa-stable:verified
override="$RUNNER_TEMP/qa-recovery.json"
echo '{"services":{"api":{"image":"galant-qa-stable:verified","pull_policy":"never"}}}' > "$override"
recover() {
    local start=$SECONDS
    "${qa[@]}" -f "$override" up -d --no-deps --no-build --pull never api
    [[ "$(docker inspect --format '{{.Image}}' "$(api_id)")" == "$stable" ]]
    python3 scripts/qa_stack_smoke.py --verify-only
    echo "GALANT_TIMING phase=qa_rollback seconds=$((SECONDS - start))"
}
# A missing image must fail before touching the live QA process.
if docker image inspect galant-qa-missing:"$GITHUB_RUN_ID" >/dev/null 2>&1; then exit 1; fi
[[ "$(docker inspect --format '{{.Image}}' "$(api_id)")" == "$stable" ]]
# Force a failure *inside* the real migration transaction. Verify cause and persistence.
if "${qa[@]}" run --rm --no-deps api python -m app.cli migrate-db \
    --verified-backup-sha256 invalid >"$RUNNER_TEMP/migration-rejection.log" 2>&1; then
    echo "La migración aceptó una huella inválida" >&2
    exit 1
fi
grep -Fq 'Se requiere SHA256 del respaldo' "$RUNNER_TEMP/migration-rejection.log"
python3 scripts/qa_stack_smoke.py --verify-only
# A candidate that exits immediately must trigger recovery from the local tag.
echo '{"services":{"api":{"command":["python","-c","raise SystemExit(42)"],"restart":"no"}}}' > "$RUNNER_TEMP/qa-fault.json"
fault=("${qa[@]}" -f "$RUNNER_TEMP/qa-fault.json")
"${fault[@]}" up -d --no-deps --no-build api
bad="$("${fault[@]}" ps -aq api)"
code="$(timeout 30 docker wait "$bad")"
if [[ "$code" != 0 ]]; then
    recover
else
    echo "El arranque defectuoso no falló" >&2
    exit 1
fi
[[ "$code" == 42 ]]
