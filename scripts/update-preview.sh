#!/usr/bin/env bash
# Actualiza el entorno aislado de GALANT desde un commit exacto y revierte si falla.
set -Eeuo pipefail
umask 077

target_ref="${1:?Indica el SHA de 40 caracteres que debe desplegarse}"
scope="${2:-full}"
[[ "$scope" == full || "$scope" == javiera ]] || exit 64
if [[ "$scope" == javiera && "${GALANT_REQUIRE_MAIN_SHA:-no}" != yes ]]; then
    echo "La publicación independiente requiere el workflow de main." >&2
    exit 64
fi
if [[ ! "$target_ref" =~ ^[0-9a-f]{40}$ ]]; then
    echo "El objetivo debe ser un SHA de commit de 40 caracteres." >&2
    exit 64
fi

repo_dir="${GALANT_DEPLOY_DIR:-}"
if [[ -z "$repo_dir" ]]; then
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
cd "$repo_dir"
if [[ $(id -u) -ne 0 ]]; then
    echo "La actualización debe ejecutarse como root." >&2
    exit 1
fi
if [[ ! -d .git || ! -f .env.preview ]]; then
    echo "Se requiere un checkout de GALANT y su archivo .env.preview existente." >&2
    exit 1
fi
# Serialize updates on the VPS itself, including operators invoking this script directly.
command -v flock >/dev/null || { echo "Falta flock (util-linux)" >&2; exit 1; }
exec 9>/run/lock/galant-post-deploy.lock
flock -n 9 || { echo "Otra actualización GALANT está activa" >&2; exit 75; }
docker info >/dev/null
docker compose version >/dev/null
if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "Hay cambios locales rastreados; se cancela para no sobrescribirlos." >&2
    exit 1
fi

port="$(awk -F= '$1 == "PORT" { print $2; exit }' .env.preview)"
port="${port:-18512}"
if [[ ! "$port" =~ ^[0-9]{1,5}$ ]]; then
    echo "El puerto configurado no es válido." >&2
    exit 1
fi

previous_ref="$(git rev-parse HEAD)"
started=$SECONDS
report_time() {
    printf 'GALANT_TIMING phase=%s seconds=%d\n' "$1" "$((SECONDS - $2))"
}
resource_sample() {
    python3 - "$1" <<'PYRES'
import json, os, shutil, sys
from pathlib import Path
mem = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
net = [line.split(":")[1].split() for line in Path("/proc/net/dev").read_text().splitlines()[2:]]
print("GALANT_RESOURCES", json.dumps(dict(phase=sys.argv[1], cpus=os.cpu_count(),
      load=os.getloadavg(), available_kib=int(mem["MemAvailable"].split()[0]),
      disk_free=shutil.disk_usage(".").free, rx=sum(int(r[0]) for r in net),
      tx=sum(int(r[8]) for r in net))))
PYRES
}
resource_sample preflight
state="$(mktemp -d /tmp/galant-images.XXXXXXXX)"
rollback_store=/var/lib/galant-rollback-images
export GALANT_ROLLBACK_STORE="$rollback_store"
trap 'rm -rf -- "$state"' EXIT
switched=0
runtime_changed=0
previous_has_calc=0
[[ ! -f docker-compose.javiera20.yml ]] || previous_has_calc=1

configure_compose() {
    compose=(docker compose --env-file .env.preview)
    calc_services=()
    facebook_services=()
    training_services=()
    max_power_services=()
    if grep -q "^  max-power-controller:" docker-compose.preview.yml; then
        max_power_services=(max-power-controller galancito-training-ollama cpu-lora-manager)
        if grep -q "^  cpu-2b-manager:" docker-compose.preview.yml; then
            max_power_services+=(cpu-2b-manager)
        elif grep -q "^  cpu-4b-manager:" docker-compose.preview.yml; then
            max_power_services+=(cpu-4b-manager)
        fi
        compose+=(--profile max-power-auto)
    fi
    if grep -q "^  facebook-publisher:" docker-compose.preview.yml; then
        facebook_services=(facebook-publisher)
    fi
    if grep -q "^  galancito-trainer:" docker-compose.preview.yml; then
        training_services=(galancito-trainer)
        compose+=(--profile training)
    fi
    if [[ -f docker-compose.javiera20.yml ]]; then
        python3 scripts/prepare-javiera20-env.py .env.javiera20
        compose+=(--env-file .env.javiera20 -f docker-compose.preview.yml -f docker-compose.javiera20.yml)
        calc_services=(javiera-calc)
    else
        compose+=(-f docker-compose.preview.yml)
    fi
}
configure_compose
previous_training=()
previous_max_power=()
legacy_neural_container=""
for service in "${max_power_services[@]}"; do
    container="$("${compose[@]}" ps --status running --quiet "$service")"
    if [[ -n "$container" ]]; then
        previous_max_power+=("$service")
        if [[ "$service" == "cpu-4b-manager" ]]; then
            legacy_neural_container="$container"
        fi
    fi
done
for service in "${training_services[@]}"; do
    if [[ -n "$("${compose[@]}" ps --status running --quiet "$service")" ]]; then
        previous_training+=("$service")
    fi
done

# Resolve the exact running image before touching any production service. Docker
# installations can expose a container's identity as a config ID or a manifest
# digest; tagging via the original name can also work when tagging by ID fails.
# A mutable name is NEVER sufficient evidence on its own.
snapshot_running_image() {
    local service="$1" container="$2" tag="$3"
    local id original manifest ref image_id descriptor digest alias_id pass
    local recovery_ref="" proof recovery_mode verified_id verified_manifest live_manifest
    local -a docker_pull=(docker)
    if [[ -n "${GALANT_REGISTRY_CONFIG:-}" ]]; then
        docker_pull+=(--config "$GALANT_REGISTRY_CONFIG")
    fi
    local -a refs=()
    id="$(docker container inspect --format '{{.Image}}' "$container")" || return 1
    if [[ ! "$id" =~ ^sha256:[0-9a-f]{64}$ ]]; then
        echo "GALANT_ROLLBACK_SNAPSHOT service=$service invalid_container_image_id" >&2
        return 1
    fi
    original="$(docker container inspect --format '{{.Config.Image}}' "$container")" || return 1
    # The descriptor is not present on all Docker Engine versions.
    manifest="$(docker container inspect --format '{{if .ImageManifestDescriptor}}{{.ImageManifestDescriptor.Digest}}{{end}}' "$container" 2>/dev/null || true)"
    [[ "$manifest" =~ ^sha256:[0-9a-f]{64}$ ]] || manifest=""
    refs+=("$id" "${id#sha256:}")
    if [[ "$original" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/@-]*$ ]]; then
        refs+=("$original")
        # Resolve a manifest in its original repository instead of trusting
        # a possibly moved tag. Strip a tag only from the final path segment.
        local repository="${original%@*}"
        if [[ "${repository##*/}" == *:* && "$repository" != sha256:* ]]; then
            repository="${repository%:*}"
        fi
        if [[ -n "$manifest" && "$repository" != sha256:* ]]; then
            refs+=("$repository@$manifest")
            # Ollama is the one external mutable image managed by this updater.
            # If its local image vanished, recover only its exact old manifest.
            if [[ "$repository" == ollama/ollama || "$repository" == docker.io/ollama/ollama ]]; then
                recovery_ref="$repository@$manifest"
            fi
        fi
        if [[ "$original" =~ /.+@sha256:[0-9a-f]{64}$ ]]; then
            recovery_ref="$original"
        fi
    fi
    # Inspect local tags/digests with the running config ID as additional
    # handles; this also covers unnamed/dangling images where possible.
    while read -r digest ref; do
        if [[ "$digest" == "$id" && "$ref" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/@-]*$ ]]; then
            refs+=("$ref")
        fi
    done < <(docker image ls --all --no-trunc --format '{{.ID}} {{.Repository}}:{{.Tag}}' 2>/dev/null || true)
    for pass in local pinned_recovery; do
        if [[ "$pass" == pinned_recovery ]]; then
            [[ -n "$recovery_ref" ]] || break
            # Pull only an immutable previously configured digest. Never
            # download a mutable latest tag or reconstruct an old image.
            echo "GALANT_ROLLBACK_SNAPSHOT service=$service recovering_pinned_digest" >&2
            if ! timeout 240 "${docker_pull[@]}" image pull "$recovery_ref" >/dev/null 2>&1; then
                echo "GALANT_ROLLBACK_SNAPSHOT service=$service pinned_recovery_unavailable" >&2
                break
            fi
            refs=("$recovery_ref" "$id" "${id#sha256:}")
        fi
        for ref in "${refs[@]}"; do
            image_id="$(docker image inspect --format '{{.Id}}' "$ref" 2>/dev/null)" || continue
            [[ "$image_id" =~ ^sha256:[0-9a-f]{64}$ ]] || continue
            if [[ "$image_id" != "$id" ]]; then
                # Verify the exact platform manifest descriptor, not an arbitrary
                # repository tag or a multi-platform index digest.
                [[ -n "$manifest" ]] || continue
                descriptor="$(docker image inspect --format '{{if .Descriptor}}{{.Descriptor.Digest}}{{end}}' "$ref" 2>/dev/null || true)"
                [[ "$descriptor" == "$manifest" ]] || continue
            fi
            docker image tag "$ref" "$tag" 2>/dev/null || continue
            alias_id="$(docker image inspect --format '{{.Id}}' "$tag" 2>/dev/null)" || continue
            if [[ "$alias_id" != "$image_id" ]]; then
                echo "GALANT_ROLLBACK_SNAPSHOT service=$service alias_identity_mismatch" >&2
                return 1
            fi
            if [[ "$image_id" != "$id" ]]; then
                descriptor="$(docker image inspect --format '{{if .Descriptor}}{{.Descriptor.Digest}}{{end}}' "$tag" 2>/dev/null || true)"
                [[ "$descriptor" == "$manifest" ]] || return 1
            fi
            # Recheck the container (not just its configured tag) after pinning.
            [[ "$(docker container inspect --format '{{.Image}}' "$container")" == "$id" ]] || return 1
            echo "GALANT_ROLLBACK_SNAPSHOT service=$service verified id=$id" >&2
            return 0
        done
    done
    # Legacy installations can still retain the immutable content even when
    # no Docker name exists. A new deployment can also recover its validated
    # archives outside the daemon. Never export a running container.
    if [[ -n "${state:-}" && -n "${target_ref:-}" && -n "${rollback_store:-}" ]]; then
        if git show "${target_ref}:scripts/rollback_image_store.py" > "$state/recover-image.py" &&
            proof="$(python3 "$state/recover-image.py" recover "$rollback_store" "$service" "$id" "$manifest" "$original" "$tag" "$state")"; then
            read -r recovery_mode verified_id verified_manifest <<< "$proof"
            [[ "$recovery_mode" == verified_archive || "$recovery_mode" == verified_local_content ]] || return 1
            [[ "$verified_id" =~ ^sha256:[a-f0-9]{64}$ ]] || return 1
            alias_id="$(docker image inspect --format '{{.Id}}' "$tag" 2>/dev/null)" || return 1
            [[ "$alias_id" == "$verified_id" ]] || return 1
            if [[ "$alias_id" != "$id" ]]; then
                [[ -n "$manifest" && "$verified_manifest" == "$manifest" ]] || return 1
                live_manifest="$(docker container inspect --format '{{if .ImageManifestDescriptor}}{{.ImageManifestDescriptor.Digest}}{{end}}' "$container" 2>/dev/null || true)"
                [[ "$live_manifest" == "$manifest" ]] || return 1
            fi
            [[ "$(docker container inspect --format '{{.Image}}' "$container")" == "$id" ]] || return 1
            echo "GALANT_ROLLBACK_SNAPSHOT service=$service recovered_verified mode=$recovery_mode id=$id" >&2
            return 0
        fi
    fi
    echo "GALANT_ROLLBACK_SNAPSHOT service=$service missing_exact_image id=$id; no se modificaron los servicios ni los datos" >&2
    return 1
}

# Capture the image actually running, even if a local tag has since moved.
# No new checkout, candidate download or writer interruption until rollback is possible.
snapshot_images() {
    local service container tag original_ref
    : > "$state/active-revisions.txt"
    existing_ai=()
    if [[ -n "$("${compose[@]}" --profile local-ai ps --status running -q galancito-ollama)" ]]; then
        existing_ai=(galancito-ollama)
    fi
    for service in "${existing_ai[@]}" api worker frontend "${facebook_services[@]}" "${training_services[@]}" "${max_power_services[@]}" "${calc_services[@]}"; do
        container="$("${compose[@]}" ps --status running --quiet "$service")"
        [[ -n "$container" ]] || { echo "Servicio estable ausente: $service" >&2; return 1; }
        tag="galant-stable-$service:rollback"
        snapshot_running_image "$service" "$container" "$tag" || return 1
        original_ref="$(docker container inspect --format '{{.Config.Image}}' "$container")"
        if [[ "$original_ref" =~ ^galant-candidate-(backend|frontend|cpu-lora|cpu-2b):([a-f0-9]{40})$ ]]; then
            printf '%s\n' "${BASH_REMATCH[2]}" >> "$state/active-revisions.txt"
        fi
        printf '%s %s\n' "$service" "$tag"
    done > "$state/previous.txt"
    python3 - "$state" <<'PYOLD'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
images = dict(line.split() for line in (root / "previous.txt").read_text().splitlines())
(root / "previous.json").write_text(json.dumps({"services": {
    key: {"image": value, "pull_policy": "never"} for key, value in images.items()
}}))
PYOLD
}
snapshot_images

wait_for_health() {
    local expected_version health attempt expected_revision
    expected_revision="${1:-}"
    expected_version="$("${compose[@]}" exec -T api python -c 'from app.version import VERSION; print(VERSION)')"
    for attempt in {1..40}; do
        health="$(curl -fsS --max-time 4 "http://127.0.0.1:${port}/api/v1/health" 2>/dev/null || true)"
        if [[ "$health" == *'"status":"ok"'* && "$health" == *"\"version\":\"${expected_version}\""* && ( -z "$expected_revision" || "$health" == *"\"commit\":\"${expected_revision}\""* ) ]]; then
            return 0
        fi
        sleep 3
    done
    return 1
}

probe_pid=""
cleanup_state() {
    if [[ -n "$probe_pid" ]]; then
        touch "$state/stop"
        wait "$probe_pid" || echo "Medición local de salud incompleta" >&2
    fi
    rm -rf -- "$state"
}

rollback() {
    local status=$?
    # EXIT captura también los 'exit 1' explícitos (ERR no lo hace).
    trap - EXIT ERR
    trap cleanup_state EXIT
    local rollback_start=$SECONDS
    if (( status != 0 && switched )); then
        echo "La actualización falló; restaurando ${previous_ref}." >&2
        if (( ! runtime_changed )); then
            # A failed build/preflight has not replaced any running container.
            if git checkout --detach "$previous_ref"; then
                echo "Checkout anterior restaurado; no se reiniciaron servicios." >&2
            else
                echo "No se pudo restaurar el checkout; requiere intervención." >&2
            fi
            report_time rollback "$rollback_start"
            exit "$status"
        fi
        # Detener el publicador nuevo antes de restaurar un Compose anterior.
        if (( ${#facebook_services[@]} )); then
            "${compose[@]}" stop "${facebook_services[@]}" || true
        fi
        if (( ${#training_services[@]} )); then
            "${compose[@]}" stop "${training_services[@]}" || true
        fi
        if (( ${#max_power_services[@]} )); then
            "${compose[@]}" stop "${max_power_services[@]}" || true
        fi
        if (( ! previous_has_calc && ${#calc_services[@]} )); then
            "${compose[@]}" stop javiera-calc || true
        fi
        export SOURCE_COMMIT="$previous_ref"
        if git checkout --detach "$previous_ref" \
            && configure_compose \
            && compose+=(-f "$state/previous.json") \
            && "${compose[@]}" config --quiet \
            && COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --no-build --pull never db "${calc_services[@]}" api worker "${facebook_services[@]}" frontend proxy "${previous_training[@]}" "${previous_max_power[@]}" "${existing_ai[@]}" \
            && "${compose[@]}" exec -T api python -m app.cli init-db \
            && wait_for_health "$previous_ref"; then
            echo "Se restauró la versión anterior." >&2
        else
            echo "La restauración automática también falló; revisa docker compose logs." >&2
        fi
    fi
    if (( status != 0 )); then report_time rollback "$rollback_start"; fi
    exit "$status"
}
trap rollback EXIT

git fetch --no-tags --depth=1 origin "$target_ref"
git cat-file -e "${target_ref}^{commit}"
if [[ "$scope" == javiera ]]; then
    git show "${target_ref}:scripts/check_javiera_release.py" | python3 - "$previous_ref" "$target_ref"
fi
git checkout --detach "$target_ref"
switched=1
# The secret is generated once on the VPS, before recreating the API container.
# The existing value is never overwritten and no key is printed in Actions logs.
python3 scripts/ensure-ai-key.py .env.preview
# Allow the new CPU LoRA / GPU QLoRA dashboard to receive authenticated
# measurements without requiring manual secret provisioning. Never starts
# training or logs the generated secret.
python3 scripts/ensure-finetune-metrics-key.py .env.preview
# Provision only the dedicated isolated trainer volume (never user data).
# The model container is UID 10001 and must not run as root.
install -d -o 10001 -g 10001 -m 0700 /opt/galant-cpu-lora-private
configure_compose
"${compose[@]}" config --quiet
export SOURCE_COMMIT="$target_ref"
prepare_start=$SECONDS
if [[ -n "${GALANT_IMAGE_MANIFEST:-}" ]]; then
    python3 scripts/candidate_images.py prepare "$target_ref" "$state/candidate.json"
    # The image archive remains recoverable even if Docker drops the tag or image record.
    python3 scripts/rollback_image_store.py preserve "$rollback_store" "$target_ref"
    compose+=(-f "$state/candidate.json")
    "${compose[@]}" config --quiet
elif [[ "${GALANT_REQUIRE_MAIN_SHA:-no}" == yes ]]; then
    echo "Publicación sin manifiesto de imágenes verificadas" >&2
    exit 1
else
    # Local maintenance only. A workflow cannot fall back to a rebuild.
    build_services=(api worker "${facebook_services[@]}" frontend "${calc_services[@]}" "${training_services[@]}")
    for service in "${max_power_services[@]}"; do
        if [[ "$service" != galancito-training-ollama ]]; then
            build_services+=("$service")
        fi
    done
    COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" build "${build_services[@]}"
    # Record the exact build IDs before changing runtime; Compose may otherwise
    # re-start an old container under a mutable name without replacing it.
    python3 - "$state" "${#build_services[@]}" "${build_services[@]}" "${compose[@]}" <<'PYLOCAL'
import json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
count = int(sys.argv[2])
services = sys.argv[3:3+count]
config = json.loads(subprocess.check_output([*sys.argv[3+count:], "config", "--format", "json"], text=True))
images = {}
for service in services:
    ref = config["services"][service].get("image") or (config["name"] + "-" + service)
    images[service] = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", ref], text=True).strip()
(root / "local-build-ids.json").write_text(json.dumps(images))
PYLOCAL
fi
if (( ${#max_power_services[@]} )); then
    "${compose[@]}" pull galancito-training-ollama
fi
report_time images "$prepare_start"
local_ai_services=()
local_ai_enabled="$("${compose[@]}" config --format json | python3 -c '
import json, sys
env = json.load(sys.stdin)["services"]["api"]["environment"]
print("yes" if env.get("GALANCITO_LOCAL_AI_ENABLED", "").lower() in {"1", "true", "yes", "on", "y", "t"} else "no")
')"
if [[ "$local_ai_enabled" == yes ]]; then
    model="$(python3 -c 'from apps.backend.app.galancito_model_config import QWEN_2B; print(QWEN_2B)')"
    "${compose[@]}" pull galancito-ollama
    # Download beside the previous tag before switching the application.
    runtime_changed=1
    "${compose[@]}" up -d --no-deps --no-recreate galancito-ollama
    for attempt in {1..15}; do
        "${compose[@]}" exec -T -e OLLAMA_HOST=http://127.0.0.1:11434 galancito-ollama ollama list && break
        sleep 2
    done
    ollama=("${compose[@]}" exec -T -e OLLAMA_HOST=http://127.0.0.1:11434 galancito-ollama ollama)
    if ! "${ollama[@]}" show "$model" >/dev/null 2>&1; then
        "${ollama[@]}" pull "$model"
        "${ollama[@]}" show "$model" >/dev/null
    else
        echo "GALANT_CACHE model=hit"
    fi
    local_ai_services=(galancito-ollama)
fi
# Recheck main after the long build, before stopping writers.
# The deployment workflow passes this flag; local maintenance remains explicit.
if [[ "${GALANT_REQUIRE_MAIN_SHA:-no}" == yes ]]; then
    main_ref="$(git ls-remote origin refs/heads/main | awk 'NR == 1 {print $1}')"
    [[ "$main_ref" == "$target_ref" ]] || { echo "main avanzó durante la preparación; no migrar" >&2; exit 1; }
fi
runtime_changed=1
# Freeze writers before reprojecting legacy attendance. Old rows remain intact.
# On failure the EXIT trap restores the previous containers; no volumes are removed.
if [[ -n "$legacy_neural_container" && ! " ${max_power_services[*]} " =~ " cpu-4b-manager " ]]; then
    docker stop "$legacy_neural_container"
fi
python3 scripts/health_window.py "$port" "$state" 9>&- &
probe_pid=$!
freeze_start=$SECONDS
"${compose[@]}" stop api worker "${facebook_services[@]}" "${training_services[@]}" "${max_power_services[@]}"
# Create and verify the database/files backup while application writers are stopped.
# Restaurar el respaldo en PostgreSQL aislado antes de modificar el esquema.
# Un fallo de respaldo/restauración aborta la actualización; rollback restaura
# únicamente el checkout previo (el volumen de datos no se altera).
backup_start=$SECONDS
backup_output="$(bash scripts/backup-preview.sh)"
printf '%s\n' "$backup_output"
backup_path="$(printf '%s\n' "$backup_output" | sed -n 's/^BACKUP_PATH=//p' | tail -1)"
if [[ -z "$backup_path" || ! -d "$backup_path" ]]; then
    echo "No existe directorio de respaldo verificable; despliegue cancelado" >&2
    exit 1
fi
report_time backup "$backup_start"
restore_start=$SECONDS
bash scripts/verify-restore-preview.sh "$backup_path"
report_time restore "$restore_start"
if [[ "${GALANT_REQUIRE_MAIN_SHA:-no}" == yes ]]; then
    [[ "$(git ls-remote origin refs/heads/main | awk 'NR == 1 {print $1}')" == "$target_ref" ]] || exit 1
fi
migration_start=$SECONDS
backup_sha256="$(sha256sum "$backup_path/postgres.dump" | cut -d' ' -f1)"
"${compose[@]}" run --rm --no-deps api python -m app.cli migrate-db --verified-backup-sha256 "$backup_sha256"
report_time migration "$migration_start"
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --no-build db "${calc_services[@]}" api worker "${facebook_services[@]}" frontend proxy "${training_services[@]}" "${max_power_services[@]}" "${local_ai_services[@]}"
# Fail the release if the actual running API cannot encrypt stored credentials.
"${compose[@]}" exec -T api python -c "from app.ai_gateway import encryption_ready; assert encryption_ready(), 'Cifrado IA sin inicializar'"
wait_for_health "$target_ref"
report_time writer_freeze_to_health "$freeze_start"
if [[ -f "$state/candidate.json" ]]; then
    python3 scripts/candidate_images.py verify "$target_ref" "${compose[@]}"
elif [[ -f "$state/local-build-ids.json" ]]; then
    python3 - "$state" "${compose[@]}" <<'PYLOCALVERIFY'
import json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
for service, expected in json.loads((root / "local-build-ids.json").read_text()).items():
    cid = subprocess.check_output([*sys.argv[2:], "ps", "--status", "running", "-q", service], text=True).strip()
    actual = subprocess.check_output(["docker", "container", "inspect", "--format", "{{.Image}}", cid], text=True).strip()
    if actual != expected:
        raise SystemExit("Imagen local no coincide con build verificado: " + service)
print("GALANT_LOCAL_BUILD=verified")
PYLOCALVERIFY
fi
# An API health check alone does not prove the MAX POWER conductor runs.
if (( ${#max_power_services[@]} )); then
    for i in {1..12}; do
        [[ -n "$("${compose[@]}" ps --status running --quiet max-power-controller)" ]] && break
        sleep 2
    done
    [[ -n "$("${compose[@]}" ps --status running --quiet max-power-controller)" ]] || {
        echo "MAX POWER no quedó operativo; se revierte el despliegue." >&2
        exit 1
    }
    controller_id="$("${compose[@]}" ps --quiet max-power-controller)"
    for i in {1..15}; do
        health="$(docker inspect --format '{{.State.Health.Status}}' "$controller_id" 2>/dev/null || true)"
        [[ "$health" == "healthy" ]] && break
        sleep 4
    done
    [[ "$health" == "healthy" ]] || {
        echo "MAX POWER no supera su comprobación de controlador y base de datos." >&2
        exit 1
    }
    "${compose[@]}" exec -T api python -c "from app.max_power_api import router; from app.max_power_models import MaxPowerState, MaxPowerEvent, MaxPowerMessengerTrial; assert any(r.path.endswith('/export') for r in router.routes)"
    # The one-button training supervisor is a required authenticated service.
    manager_id="$("${compose[@]}" ps --quiet cpu-lora-manager)"
    [[ -n "$manager_id" ]] || { echo "Supervisor neuronal CPU ausente; se revierte." >&2; exit 1; }
    manager_health=""
    for i in {1..15}; do
        manager_health="$(docker inspect --format '{{.State.Health.Status}}' "$manager_id" 2>/dev/null || true)"
        [[ "$manager_health" == "healthy" ]] && break
        sleep 4
    done
    [[ "$manager_health" == "healthy" ]] || { echo "Supervisor neuronal sin heartbeat; se revierte." >&2; exit 1; }
    if grep -q "^  cpu-2b-manager:" docker-compose.preview.yml; then
        neural_id="$("${compose[@]}" ps --quiet cpu-2b-manager)"
        [[ -n "$neural_id" ]] || { echo "Trabajador 2B ausente; se revierte." >&2; exit 1; }
        neural_health=""
        for i in {1..15}; do
            neural_health="$(docker inspect --format '{{.State.Health.Status}}' "$neural_id" 2>/dev/null || true)"
            [[ "$neural_health" == "healthy" ]] && break
            sleep 4
        done
        [[ "$neural_health" == "healthy" ]] || { echo "Trabajador 2B sin heartbeat; se revierte." >&2; exit 1; }
    fi
    echo "MAX POWER: trabajadores disponibles; piloto sintético separado de datos reales firmados."
fi
"${compose[@]}" exec -T api python -m app.deploy_verify --expected-commit "$target_ref" --training-worker-only
# Check the exact build and additive migration, and exercise the authenticated
# Calc transport with a disposable workbook. No production dossier is created.
"${compose[@]}" exec -T api python -m app.deploy_verify --expected-commit "$target_ref"
# Non-blocking, real VPS check. Never installs a model, logs chat texts,
# touches production records or makes an external API call.
"${compose[@]}" exec -T api python - <<'PY' || true
from app.config import settings
from app.galancito_model_config import QWEN_2B
from app.galancito_local import installed_model_status, generate_local_text, last_timings

cfg = settings()
if not cfg.galancito_local_ai_enabled or cfg.galancito_local_model != QWEN_2B:
    print("GALANCITO_MODEL_CHECK=not_configured")
elif installed_model_status(QWEN_2B) is not True:
    print("GALANCITO_MODEL_CHECK=not_confirmed_installed")
else:
    try:
        answer = generate_local_text(
            "Verificación sin datos de usuarios. Responde solo OK.", "OK", max_chars=40)
        actual = last_timings.get().get("response_model")
        valid = actual == QWEN_2B and answer.strip().casefold().strip(".! ") == "ok"
        print("GALANCITO_MODEL_CHECK=" + ("verified_2b" if valid else "unverified"))
        print("GALANCITO_MODEL_TAG=" + str(actual or "unreported"))
    except (OSError, RuntimeError, TimeoutError, ValueError):
        print("GALANCITO_MODEL_CHECK=unavailable_or_busy")
PY
python3 - "$port" "$target_ref" <<'PY'
import json, re, sys
from urllib.request import urlopen
base = "http://127.0.0.1:" + sys.argv[1]
with urlopen(base + "/api/v1/health", timeout=5) as response:
    health = json.load(response)
if health.get("status") != "ok" or health.get("commit") != sys.argv[2]:
    raise SystemExit("El proxy no está sirviendo el commit solicitado")
with urlopen(base + "/", timeout=5) as response:
    html = response.read().decode()
assets = re.findall(r'(?:src|href)="(/assets/[^"<>]+\.(?:js|css))"', html)
if 'id="root"' not in html or not assets:
    raise SystemExit("La portada no contiene la aplicación compilada")
for asset in assets:
    with urlopen(base + asset, timeout=5) as response:
        if response.status != 200 or not response.read(1):
            raise SystemExit("Un recurso del frontend no está disponible")
print(json.dumps({"proxy": "ok", "frontend_assets": len(assets), **health}))
PY
python3 scripts/check_contratista.py "$port"
resource_sample verified
if [[ -d "$rollback_store" && -f "$state/candidate.json" ]]; then
    mapfile -t active_revisions < "$state/active-revisions.txt"
    python3 scripts/rollback_image_store.py retain "$rollback_store" "$target_ref" "$previous_ref" "${active_revisions[@]}" ||
        echo "GALANT_IMAGE_ARCHIVE=retention_deferred (verified archives retained)" >&2
fi
report_time deploy "$started"
switched=0
trap - EXIT
cleanup_state
echo "GALANT actualizado a ${target_ref}."
