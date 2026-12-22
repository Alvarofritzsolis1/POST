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
# Preserve the running API's pinned worker revision when rebuilding it on rollback.
previous_api="$("${compose[@]}" ps --all --quiet api)"
previous_held_worker=""
if [[ -n "$previous_api" ]]; then
    previous_held_worker="$(docker inspect --format '{{with index .Config.Labels "org.galant.held-chiletrabajos-commit"}}{{.}}{{end}}' "$previous_api")"
    [[ -z "$previous_held_worker" || "$previous_held_worker" =~ ^[0-9a-f]{40}$ ]]
fi
export GALANT_HELD_CHILETRABAJOS_COMMIT=""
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

rollback() {
    local status=$?
    # EXIT captura también los 'exit 1' explícitos (ERR no lo hace).
    trap - EXIT ERR
    if (( status != 0 && switched )); then
        echo "La actualización falló; restaurando ${previous_ref}." >&2
        if (( ! runtime_changed )); then
            # A failed build/preflight has not replaced any running container.
            if git checkout --detach "$previous_ref"; then
                echo "Checkout anterior restaurado; no se reiniciaron servicios." >&2
            else
                echo "No se pudo restaurar el checkout; requiere intervención." >&2
            fi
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
        export GALANT_HELD_CHILETRABAJOS_COMMIT="$previous_held_worker"
        if git checkout --detach "$previous_ref" \
            && configure_compose \
            && "${compose[@]}" config --quiet \
            && COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --build db "${calc_services[@]}" api worker "${facebook_services[@]}" frontend proxy "${previous_training[@]}" "${previous_max_power[@]}" \
            && "${compose[@]}" exec -T api python -m app.cli init-db \
            && wait_for_health "$previous_ref"; then
            echo "Se restauró la versión anterior." >&2
        else
            echo "La restauración automática también falló; revisa docker compose logs." >&2
        fi
    fi
    exit "$status"
}
trap rollback EXIT

git fetch --no-tags --depth=1 origin "$target_ref"
git cat-file -e "${target_ref}^{commit}"
# Validate a changed Chiletrabajos price reader with the current employer
# browser before checkout or any service restart. Run only on already enabled
# installations. Read the reviewed candidate directly from its commit.
check_chiletrabajos_price() (
    set -Eeuo pipefail
    local root=/opt/galant-chiletrabajos node=/usr/bin/node probe source
    if [[ -x "$root/node-v22.24.0" ]]; then node="$root/node-v22.24.0"; fi
    "${compose[@]}" exec -T api python - >&2 <<'PY'
from app.config import settings
from app.network_chiletrabajos_api import worker
from types import SimpleNamespace
org = settings().chiletrabajos_org_id
if not org or worker(SimpleNamespace(org_id=org), "/revision").get("occupied") is not False:
    raise SystemExit("Chiletrabajos no está disponible para validar el plan.")
PY
    probe=$(mktemp -d "$root/price.XXXXXXXX")
    trap 'rm -rf -- "$probe"' EXIT
    install -d -m 0755 "$probe/tools/"{chiletrabajos-server,chilebot-local}
    for source in tools/chiletrabajos-server/{worker,listing,submission}.mjs tools/chilebot-local/{portal.js,session.js,cdp.mjs}; do
        git show "$target_ref:$source" > "$probe/$source"
        chmod 0644 "$probe/$source"
    done
    chmod 0755 "$probe" "$probe/tools"
    cd "$probe"
    echo "CHILETRABAJOS_PRICE_CHECK=$target_ref" >&2
    local output status=0
    output="$(timeout 55s runuser -u galant-chiletrabajos -- env -i PATH=/usr/bin:/bin \
        CHILETRABAJOS_DATA_DIR=/var/lib/galant-chiletrabajos \
        "$node" tools/chiletrabajos-server/worker.mjs --check-selected-plan 2>&1)" || status=$?
    printf '%s\n' "$output" >&2
    classify_plan_check "$status" "$output"
)
worker_ref="${previous_held_worker:-$previous_ref}"
worker_invocation=""
verify_held_worker() {
    "${compose[@]}" exec -T api python - "$1" "$worker_ref" "${2:-false}" <<'PYTHON'
import sys
from types import SimpleNamespace

from app.config import settings
from app import network_chiletrabajos_api as chiletrabajos
from app.version import SOURCE_COMMIT

api_commit, worker_commit, require_idle = sys.argv[1:]
expected = getattr(chiletrabajos, "HELD_CHILETRABAJOS_COMMIT", "") or SOURCE_COMMIT
if SOURCE_COMMIT != api_commit or expected != worker_commit:
    raise SystemExit("La API no está vinculada a la revisión esperada de Chiletrabajos.")
config = settings()
if config.chiletrabajos_worker_url != chiletrabajos.SOCKET_URL or not config.chiletrabajos_org_id:
    raise SystemExit("No se pudo verificar el canal privado de Chiletrabajos.")
revision = chiletrabajos.worker(SimpleNamespace(org_id=config.chiletrabajos_org_id), "/revision")
if revision.get("build") != worker_commit:
    raise SystemExit("La revisión activa de Chiletrabajos no coincide con la esperada.")
if require_idle == "true" and revision.get("occupied") is not False:
    raise SystemExit("Chiletrabajos está ocupado; vuelve a intentar la publicación.")
PYTHON
}
# Only a missing browser can defer an already held worker. Unexpected
# output, timeouts and all price or write failures abort the deployment.
classify_plan_check() {
    if [[ "$1" == 0 && "${2##*$'\n'}" == PLAN_SELECTED_CHECK=verified_zero ]]; then
        echo verified
    elif [[ "$1" == 1 && "$2" == "PLAN_SELECTED_CHECK=failed STAGE=browser" ]]; then
        echo browser_unavailable
    else
        return 1
    fi
}
preserve_worker() {
    systemctl is-active --quiet galant-chiletrabajos.service
    worker_invocation="$(systemctl show --property=InvocationID --value galant-chiletrabajos.service)"
    [[ "$worker_invocation" =~ ^[0-9a-f]{32}$ && "$worker_invocation" != 00000000000000000000000000000000 ]]
    verify_held_worker "$previous_ref"
    export GALANT_HELD_CHILETRABAJOS_COMMIT="$worker_ref"
}
if [[ "$scope" == javiera ]]; then
    git show "${target_ref}:scripts/check_javiera_release.py" | python3 - "$previous_ref" "$target_ref"
    if [[ -f /etc/galant/chiletrabajos-worker.env ]]; then
        preserve_worker
    elif systemctl is-active --quiet galant-chiletrabajos.service || [[ -n "$previous_held_worker" ]]; then
        echo "No se puede verificar la configuración activa de Chiletrabajos." >&2
        exit 1
    fi
elif [[ -f /etc/galant/chiletrabajos-worker.env ]] && systemctl is-active --quiet galant-chiletrabajos.service; then
    # A prior Javiera release left this worker on its old revision. Compare
    # against that revision so a later full release still runs the price gate.
    deployed_portal="$(git rev-parse "${worker_ref}:tools/chilebot-local/portal.js")"
    target_portal="$(git rev-parse "${target_ref}:tools/chilebot-local/portal.js")"
    if [[ "$deployed_portal" != "$target_portal" ]]; then
        plan_result="$(check_chiletrabajos_price)"
        if [[ "$plan_result" == browser_unavailable ]]; then
            # Only carry forward an existing pin across unrelated releases.
            [[ -n "$previous_held_worker" ]]
            git diff --quiet "$previous_ref" "$target_ref" -- tools/chilebot-local/ \
                tools/chiletrabajos-server/ apps/backend/app/network_chiletrabajos_api.py
            preserve_worker
            echo "::warning::Navegador no disponible. Chiletrabajos conserva su versión verificada. Sincronización pendiente."
        else
            [[ "$plan_result" == verified ]]
        fi
    fi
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
build_services=(api worker "${facebook_services[@]}" frontend "${calc_services[@]}" "${training_services[@]}")
# Image-only services must be pulled, not passed to the build list.
for service in "${max_power_services[@]}"; do
    if [[ "$service" == galancito-training-ollama ]]; then
        "${compose[@]}" pull "$service"
    else
        build_services+=("$service")
    fi
done
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" build "${build_services[@]}"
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
    "${compose[@]}" exec -T -e OLLAMA_HOST=http://127.0.0.1:11434 galancito-ollama ollama pull "$model"
    local_ai_services=(galancito-ollama)
fi
# Recheck main after the long build, before stopping writers.
# The deployment workflow passes this flag; local maintenance remains explicit.
if [[ "${GALANT_REQUIRE_MAIN_SHA:-no}" == yes ]]; then
    main_ref="$(git ls-remote origin refs/heads/main | awk 'NR == 1 {print $1}')"
    [[ "$main_ref" == "$target_ref" ]] || { echo "main avanzó durante la preparación; no migrar" >&2; exit 1; }
fi
if [[ -n "$worker_invocation" ]]; then
    verify_held_worker "$previous_ref" true
fi
runtime_changed=1
# Freeze writers before reprojecting legacy attendance. Old rows remain intact.
# On failure the EXIT trap restores the previous containers; no volumes are removed.
if [[ -n "$legacy_neural_container" && ! " ${max_power_services[*]} " =~ " cpu-4b-manager " ]]; then
    docker stop "$legacy_neural_container"
fi
"${compose[@]}" stop api worker "${facebook_services[@]}" "${training_services[@]}" "${max_power_services[@]}"
# Create and verify the database/files backup while application writers are stopped.
# Restaurar el respaldo en PostgreSQL aislado antes de modificar el esquema.
# Un fallo de respaldo/restauración aborta la actualización; rollback restaura
# únicamente el checkout previo (el volumen de datos no se altera).
backup_output="$(bash scripts/backup-preview.sh)"
printf '%s\n' "$backup_output"
backup_path="$(printf '%s\n' "$backup_output" | sed -n 's/^BACKUP_PATH=//p' | tail -1)"
if [[ -z "$backup_path" || ! -d "$backup_path" ]]; then
    echo "No existe directorio de respaldo verificable; despliegue cancelado" >&2
    exit 1
fi
bash scripts/verify-restore-preview.sh "$backup_path"
backup_sha256="$(sha256sum "$backup_path/postgres.dump" | cut -d' ' -f1)"
"${compose[@]}" run --rm --no-deps api python -m app.cli migrate-db --verified-backup-sha256 "$backup_sha256"
COMPOSE_PARALLEL_LIMIT=1 "${compose[@]}" up -d --no-build db "${calc_services[@]}" api worker "${facebook_services[@]}" frontend proxy "${training_services[@]}" "${max_power_services[@]}" "${local_ai_services[@]}"
# Fail the release if the actual running API cannot encrypt stored credentials.
"${compose[@]}" exec -T api python -c "from app.ai_gateway import encryption_ready; assert encryption_ready(), 'Cifrado IA sin inicializar'"
wait_for_health "$target_ref"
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
# Last transactional step. The private browser has a separate systemd unit.
# Only refresh a deployment that was already enabled by its administrator.
if [[ -n "$worker_invocation" ]]; then
    verify_held_worker "$target_ref"
    systemctl is-active --quiet galant-chiletrabajos.service
    [[ "$(systemctl show --property=InvocationID --value galant-chiletrabajos.service)" == "$worker_invocation" ]]
    echo "CHILETRABAJOS_SYNC=preserved COMMIT=$worker_ref"
elif [[ "$scope" == javiera ]]; then
    [[ ! -f /etc/galant/chiletrabajos-worker.env ]]
    if systemctl is-active --quiet galant-chiletrabajos.service; then
        echo "Chiletrabajos se activó durante la publicación de Javiera." >&2
        exit 1
    fi
    echo "CHILETRABAJOS_SYNC=not_active"
elif [[ -f /etc/galant/chiletrabajos-worker.env ]] && systemctl is-active --quiet galant-chiletrabajos.service; then
    bash scripts/enable-chiletrabajos.sh "$target_ref" "" sync
else
    echo "CHILETRABAJOS_SYNC=not_active"
fi
switched=0
trap - EXIT
echo "GALANT actualizado a ${target_ref}."
