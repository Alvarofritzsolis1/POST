"""Guardrails for safe GALANT manual + commit-gated auto deployments."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
manual = (ROOT / ".github/workflows/galant-deploy-manual.yml").read_text(encoding="utf-8")
auto = (ROOT / ".github/workflows/deploy-preview.yml").read_text(encoding="utf-8")
updater = (ROOT / "scripts/update-preview.sh").read_text(encoding="utf-8")

# The ordinary CI cannot deploy; a manual workflow reuses all its tests.
assert "  workflow_call:" in ci, "CI must be callable from the manual workflow"
assert not re.search(r"(?m)^  deploy-vps:", ci), "Push/PR CI cannot contain a deploy job"
assert not re.search(r"(?m)^  desplegar:", ci), "Push/PR CI cannot contain a deploy job"

header = manual.split("\npermissions:", 1)[0]
assert re.search(r"(?m)^on:\s*$", header), "Manual workflow has no on: section"
assert re.search(r"(?m)^  workflow_dispatch:\s*$", header), "Only a manual event is allowed"
assert not re.search(r"(?m)^  (push|pull_request|schedule|workflow_call):", header), (
    "A production deployment must never run automatically"
)
assert "uses: ./.github/workflows/ci.yml" in manual
assert "needs: pruebas" in manual
assert "github.ref == 'refs/heads/main'" in manual
assert "github.event_name == 'workflow_dispatch'" in manual
assert "environment:" in manual and "GALANT-VPS" in manual
assert "cancel-in-progress: false" in manual
assert "StrictHostKeyChecking=yes" in manual and "IdentitiesOnly=yes" in manual
assert "VPS_SSH_KEY" in manual and "VPS_KNOWN_HOSTS" in manual
assert 'git ls-remote origin refs/heads/main' in manual
assert "GALANT_DEPLOY_DIR=/opt/galant-post bash" in manual

for control in ("backup-preview.sh", "verify-restore-preview.sh",
                "migrate-db --verified-backup-sha256", 'trap rollback EXIT',
                'wait_for_health "$target_ref"'):
    assert control in updater, f"Missing deployment safety control: {control}"

# El camino automático NO debe modificar el contrato del botón manual.
# Solo un nuevo commit de main con versiones sincronizadas y sin retroceso
# puede acceder a secretos de GALANT-VPS, una vez que la CI reutilizable termina.
auto_header = auto.split("\npermissions:", 1)[0]
assert re.search(r"(?m)^on:\s*$", auto_header)
assert re.search(r"(?m)^  push:\s*$", auto_header)
assert re.search(r"(?m)^    branches: \[main\]$", auto_header)
assert not re.search(r"(?m)^  (pull_request|workflow_run|workflow_dispatch|schedule):", auto_header)
assert "needs: comprobar_version" in auto
assert "scripts/check_auto_release.py" in auto
assert "github.event.before" in auto and "github.sha" in auto
assert "uses: ./.github/workflows/ci.yml" in auto
assert "needs: [comprobar_version, pruebas]" in auto
assert "needs.comprobar_version.outputs.deploy == 'true'" in auto
assert "needs.pruebas.result == 'success'" in auto
assert "needs.comprobar_version.outputs.manual_required == 'false'" in auto
auto_ci = auto.split("\n  pruebas:", 1)[1].split("\n  promover:", 1)[0]
assert "manual_required" not in auto_ci, "Release option changes must still run all CI"
assert 'git diff --quiet "$BEFORE_SHA" "$TARGET_SHA" -- .github/workflows/galant-deploy-manual.yml' in auto
assert "github.ref == 'refs/heads/main'" in auto
assert "environment:" in auto and "name: GALANT-VPS" in auto
assert "group: galant-post-vps-preview" in auto and "cancel-in-progress: false" in auto
assert "VPS_SSH_KEY" in auto and "VPS_KNOWN_HOSTS" in auto
assert "StrictHostKeyChecking=yes" in auto and "IdentitiesOnly=yes" in auto
assert "git ls-remote origin refs/heads/main" in auto
assert "scripts/update-preview.sh" in auto
assert "GALANT_DEPLOY_DIR=/opt/galant-post bash" in auto
assert "POST_AUTODEPLOY_ENABLED" not in auto
assert "POST_DEPLOY_SSH_KEY" not in auto

# Activar el laboratorio solo en el ciclo de instalación/actualización validado.
installer = (ROOT / "scripts/install-preview.sh").read_text(encoding="utf-8")
assert "--profile training" in updater and "--profile training" in installer
assert "training_services=(galancito-trainer)" in updater
assert "max_power_services=(max-power-controller galancito-training-ollama cpu-lora-manager)" in updater
assert 'manager_id="$("${compose[@]}" ps --quiet cpu-lora-manager)"' in updater
assert 'manager_health' in updater and '[[ "$manager_health" == "healthy" ]]' in updater
assert "docker.sock" not in updater  # Never give the CPU model Docker control
assert '"${compose[@]}" stop "${max_power_services[@]}"' in updater
assert '"${compose[@]}" stop "${training_services[@]}"' in updater
assert any(line.startswith('COMPOSE_PARALLEL_LIMIT=1') and 'up -d --no-build db' in line
           and '"${training_services[@]}"' in line for line in updater.splitlines())
assert 'stop api worker "${facebook_services[@]}" "${training_services[@]}" "${max_power_services[@]}"' in updater
assert 'frontend proxy "${previous_training[@]}" "${previous_max_power[@]}"' in updater
assert updater.index('wait_for_health "$target_ref"') < updater.index('--training-worker-only')
assert installer.index('app.cli init-db') < installer.index('up -d --no-build galancito-trainer')
assert '--training-worker-only' in installer

print("GALANT: despliegue manual intacto y automático con commit/versiones/CI/SSH/rollback verificados.")

# Deployment reliability: neither workflow may skip CI or host verification.
for flow in (auto, manual):
    assert "timeout-minutes: 90" in flow
    assert "ServerAliveInterval=30" in flow
    assert "mktemp /tmp/galant-post-update.XXXXXXXX" in flow
    assert "GALANT_REQUIRE_MAIN_SHA=yes" in flow
assert "flock -n 9" in updater
assert 'wait_for_health "$previous_ref"' in updater
assert 'build "${build_services[@]}"' in updater
assert updater.index('stop api worker "') < updater.index('backup_output=') < updater.index('migrate-db --verified-backup-sha256 "$backup_sha256"')
assert 'if (( ! runtime_changed ))' in updater


# The opt-in Javiera route still passes through the main-only deploy job and
# shared rollback.
assert 'default: full' in manual and 'DEPLOY_SCOPE: ${{ inputs.scope }}' in manual
assert 'bash "$bootstrap_script" "$target_ref" "$scope"' in manual
assert 'scope="${2:-full}"' in updater
assert updater.index('scripts/check_javiera_release.py') < updater.index('git checkout --detach "$target_ref"')

# Neither release route may bypass the tested archive or rebuild on the VPS.
for flow in (auto, manual):
    assert 'bash scripts/load_candidate.sh backend frontend cpu-lora cpu-2b' in flow
    assert 'bash scripts/publish_candidate.sh' in flow
    assert 'export GALANT_IMAGE_MANIFEST="$2"' in flow
    assert flow.index('publish_candidate.sh') < flow.index('ssh -i ')
    promoter, deployer = flow.split("\n  promover:", 1)[1].split("\n  desplegar:", 1)
    assert "packages: write" in promoter and "packages: read" in deployer
    assert "packages: write" not in deployer and "VPS_SSH_KEY" not in promoter
    assert "GALANT_REGISTRY_TOKEN" not in flow
    assert "needs.promover.result == 'success'" in deployer
    assert "needs.promover.outputs.manifest" in deployer
    assert "REGISTRY_READ_TOKEN:" in deployer and "github.token" in deployer
    assert r"printf '%s\n'" in deployer and '"$REGISTRY_READ_TOKEN"' in deployer
    assert "GALANT_REGISTRY_CONFIG" in deployer and "--password-stdin" in deployer
    assert "unset registry_token" in deployer and "rm -rf" in deployer
    assert "needs.promover.outputs.transport" in deployer
    assert "GALANT_CANDIDATE_DIR" in deployer and "trap cleanup_candidate EXIT" in deployer
    assert "backend.tar.zst frontend.tar.zst cpu-lora.tar.zst cpu-2b.tar.zst" in deployer
    assert "tar -x" in deployer and "StrictHostKeyChecking=yes" in deployer
rollback = updater.split("rollback() {", 1)[1].split("trap rollback EXIT", 1)[0]
assert "up -d --no-build --pull never" in rollback and "--build" not in rollback
assert "previous.json" in rollback and "snapshot_images" in updater
assert updater.index("candidate_images.py prepare") < updater.index('stop api worker "')
assert updater.index("candidate_images.py verify") < updater.rindex("switched=0")
assert "up -d --build" not in ci and "down --volumes" not in ci
assert 'python -m coverage run' in ci and 'scripts/ci_shards.py combine' in ci
