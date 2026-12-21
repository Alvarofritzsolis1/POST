#!/usr/bin/env bash
# Run on the GALANT VPS as root. Never sends an offer.
set -Eeuo pipefail
umask 077
cd /opt/galant-post
# During an update the parent already owns this same open file description.
mode=${3:-false}
if [[ "$mode" == sync ]]; then
    [[ /proc/$$/fd/9 -ef /run/lock/galant-post-deploy.lock ]]
else
    exec 9>/run/lock/galant-post-deploy.lock
fi
flock -n 9 || { echo "Hay un despliegue en curso" >&2; exit 75; }
SOURCE_COMMIT=$(git rev-parse HEAD)
export SOURCE_COMMIT
[[ "$SOURCE_COMMIT" == "${1:-$SOURCE_COMMIT}" ]]
git diff --quiet HEAD -- scripts/enable-chiletrabajos.sh tools docker-compose*.yml
dc=(docker compose --env-file .env.preview --env-file .env.javiera20
    -f docker-compose.preview.yml -f docker-compose.javiera20.yml)
api_id=$("${dc[@]}" ps -q api)
test -n "$api_id"
test "$SOURCE_COMMIT" = "$("${dc[@]}" exec -T api python -c 'from app.version import SOURCE_COMMIT; print(SOURCE_COMMIT)')"
if [[ "$mode" != true ]]; then
    held_worker="$("${dc[@]}" exec -T api python -c 'from app.network_chiletrabajos_api import HELD_CHILETRABAJOS_COMMIT; print(HELD_CHILETRABAJOS_COMMIT)')"
    if [[ -n "$held_worker" ]]; then
        echo "Chiletrabajos conserva un worker validado; usa el despliegue completo para actualizarlo." >&2
        exit 1
    fi
fi
port=$(awk -F= '$1 == "PORT" {print $2; exit}' .env.preview)
port=${port:-18512}
[[ "$port" =~ ^[0-9]{1,5}$ ]]
health() {
    curl -fsS --max-time 5 "http://127.0.0.1:$port/api/v1/health" |
        python3 -c 'import json,sys,os
h=json.load(sys.stdin)
sys.exit(0 if h.get("status")=="ok" and h.get("commit")==os.environ["SOURCE_COMMIT"] else 1)'
}
health
api_gid=$("${dc[@]}" exec -T api id -g)
[[ "$api_gid" =~ ^[1-9][0-9]*$ ]]
config=/etc/galant/chiletrabajos-worker.env
selected=${2:-}
if [[ -f "$config" ]]; then
    saved=$(awk -F= '$1=="CHILETRABAJOS_ORG_ID"{print $2}' "$config")
    [[ -n "$saved" && ( -z "$selected" || "$selected" == "$saved" ) ]] ||
        { echo "El perfil ya pertenece a otra organización" >&2; exit 1; }
    selected=$saved
fi
org=$("${dc[@]}" exec -T api python -c '
import sys
from sqlalchemy import select
from app.config import settings
from app.db import SessionLocal
from app.models import Organization
configured=settings().chiletrabajos_org_id
selected=sys.argv[1] or configured
with SessionLocal() as db:
    ids=list(db.scalars(select(Organization.id)))
    if not selected and len(ids)==1:
        selected=ids[0]
    if selected not in ids or (configured and configured!=selected):
        raise SystemExit("Indica la organización autorizada para Chiletrabajos. No se cambió la API.")
    print(selected)
' "$selected")
[[ "$org" =~ ^[A-Za-z0-9-]{1,100}$ ]]

root=/opt/galant-chiletrabajos
install_tools() {
    local release=$1
    install -d -m 0755 "$release/tools/"{chiletrabajos-server,chilebot-local}
    install -m 0644 tools/chiletrabajos-server/{worker,listing,submission}.mjs "$release/tools/chiletrabajos-server/"
    install -m 0644 tools/chilebot-local/{cdp.mjs,portal.js,session.js} "$release/tools/chilebot-local/"
    chmod 0755 "$release" "$release/tools"
}
if [[ "$mode" == true ]]; then
    # Read the two employer pages in temporary tabs of the existing browser.
    # No secrets, HTML, screenshots or account values go to the runner.
    test -f "$config"
    systemctl is-active --quiet galant-chiletrabajos.service
    node=/usr/bin/node
    if [[ -x "$root/node-v22.24.0" ]]; then node="$root/node-v22.24.0"; fi
    check_dir=$(mktemp -d "$root/check.XXXXXXXX")
    trap 'rm -rf -- "$check_dir"' EXIT
    install_tools "$check_dir"
    cd "$check_dir"
    runuser -u galant-chiletrabajos -- env CHILETRABAJOS_DATA_DIR=/var/lib/galant-chiletrabajos \
        "$node" tools/chiletrabajos-server/worker.mjs --check-portal
    exit 0
fi
install -d -m 0755 "$root"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
if [[ "$mode" == sync ]]; then
    # Never install packages, select a new organization, start a disabled
    # service or rewrite API settings as part of a normal GALANT update.
    test -f "$config"
    systemctl is-active --quiet galant-chiletrabajos.service
    node=/usr/bin/node
    if [[ -x "$root/node-v22.24.0" ]]; then node="$root/node-v22.24.0"; fi
    chrome=$(awk -F= '$1=="CHILETRABAJOS_CHROMIUM"{print $2}' "$config")
    [[ "$chrome" == /usr/bin/google-chrome-stable || "$chrome" == /usr/bin/chromium ]]
    test -x "$chrome"
    "$node" --check tools/chiletrabajos-server/worker.mjs
    "$node" --check tools/chiletrabajos-server/submission.mjs
    "${dc[@]}" exec -T api python - "$org" <<'PYTHON'
import sys
from types import SimpleNamespace
from app.network_chiletrabajos_api import settings, worker, SOCKET_URL
cfg = settings()
if cfg.chiletrabajos_worker_url != SOCKET_URL or cfg.chiletrabajos_org_id != sys.argv[1]:
    raise SystemExit("El canal o la organización de Chiletrabajos no coinciden")
if worker(SimpleNamespace(org_id=sys.argv[1]), "/revision").get("occupied"):
    raise SystemExit("Chiletrabajos está ocupado. Se conserva el servicio anterior.")
PYTHON
else
# Ubuntu 24.04 ships Node 18 and a Chromium snap. Keep Node private and
# use a sandboxed native browser. Verify upstream archives before installing.
. /etc/os-release
arch=$(dpkg --print-architecture)
node=/usr/bin/node
if [[ ! -x "$node" ]] || ! "$node" -e 'if(!globalThis.WebSocket || +process.versions.node.split(".")[0]<22) process.exit(1)'; then
    node="$root/node-v22.24.0"
    if [[ ! -x "$node" ]]; then
        case "$arch" in
            amd64) cpu=x64; digest=d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2 ;;
            arm64) cpu=arm64; digest=2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152 ;;
            *) echo "Instala Node.js 22 o superior para $arch" >&2; exit 1 ;;
        esac
        archive=node-v22.24.0-linux-$cpu
        curl -fsS --retry 3 --max-time 120 "https://nodejs.org/dist/v22.24.0/$archive.tar.xz" -o "$stage/node.tar.xz"
        echo "$digest  $stage/node.tar.xz" | sha256sum -c -
        tar -xJf "$stage/node.tar.xz" -C "$stage" "$archive/bin/node"
        install -m 0755 "$stage/$archive/bin/node" "$node"
    fi
fi
"$node" --version
packages=()
[[ -x /usr/bin/xvfb-run && -x /usr/bin/Xvfb ]] || packages+=(xvfb)
[[ -x /usr/bin/xauth ]] || packages+=(xauth)
if [[ -x /usr/bin/google-chrome-stable ]]; then
    chrome=/usr/bin/google-chrome-stable
elif [[ "$ID" == debian ]]; then
    chrome=/usr/bin/chromium
    [[ -x "$chrome" && -x /usr/lib/chromium/chrome-sandbox ]] || packages+=(chromium chromium-sandbox)
elif [[ "$ID" == ubuntu && "$arch" == amd64 ]]; then
    chrome=/usr/bin/google-chrome-stable
    deb=google-chrome-stable_159.0.8154.107-1_amd64.deb
    curl -fsS --retry 3 --max-time 240 "https://dl.google.com/linux/chrome/deb/pool/main/g/google-chrome-stable/$deb" -o "$stage/$deb"
    echo "eba0cc859cf5a41516fc74caffcfda5630da3a44cb89742500fd172424685fb2  $stage/$deb" | sha256sum -c -
    packages+=("$stage/$deb")
else
    echo "Instala Chrome estable con sandbox para $ID $arch" >&2
    exit 1
fi
if (( ${#packages[@]} )); then
    apt-get -qq update
    DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l apt-get install -y --no-remove --no-install-recommends "${packages[@]}"
fi
"$chrome" --version
getent passwd galant-chiletrabajos >/dev/null || useradd --system --user-group --create-home --shell /usr/sbin/nologin galant-chiletrabajos
# The setgid directory gives each new socket the API group, even after reboot.
# Only the worker can create files. The API mounts this one directory read-only.
install -d -o galant-chiletrabajos -g "$api_gid" -m 2710 "$root/ipc"
chmod 2710 "$root/ipc"
install -d -m 0700 /etc/galant
fi
service=galant-chiletrabajos.service
unit=/etc/systemd/system/$service
backup=/etc/galant/chiletrabajos-before.env
token=$(openssl rand -hex 32)
if [[ -f "$config" ]]; then
    token=$(awk -F= '$1=="CHILETRABAJOS_WORKER_TOKEN"{print $2}' "$config")
    [[ "$token" =~ ^[0-9a-f]{64}$ ]]
    cp "$config" "$stage/config"
fi
[[ ! -f "$unit" ]] || cp "$unit" "$stage/unit"
active=0
systemctl is-active --quiet "$service" && active=1
api_changed=0
rollback() {
    local status=$?
    trap - EXIT
    set +e
    if (( status )); then
        echo "Activación incompleta. Restaurando la configuración anterior." >&2
        systemctl stop "$service"
        if [[ -f "$stage/config" ]]; then install -m 0600 "$stage/config" "$config"; else rm -f "$config"; fi
        if [[ -f "$stage/unit" ]]; then install -m 0644 "$stage/unit" "$unit"; else systemctl disable "$service"; rm -f "$unit"; fi
        systemctl daemon-reload
        if (( active )); then systemctl start "$service"; fi
        if (( api_changed )); then
            install -m 0600 "$backup" .env.preview
            "${dc[@]}" up -d --no-deps --no-build --wait --wait-timeout 120 api && health ||
                echo "ERROR: revisar la recuperación de la API" >&2
        fi
    fi
    rm -rf -- "$stage"
    exit "$status"
}
# A new unit points to a complete revision. Never replace the persistent profile.
release="$root/$SOURCE_COMMIT"
install_tools "$release"
# Preserve the duplicate protection independently of the browser profile.
attempts=/var/lib/galant-chiletrabajos/attempts
if [[ -d "$attempts" ]]; then
    install -d -m 0700 "$root/backups"
    backup_attempts=$(mktemp "$root/backups/attempts.XXXXXXXX.tar.gz")
    tar -czf "$backup_attempts" -C "$attempts" .
    tar -tzf "$backup_attempts" >/dev/null
fi
trap rollback EXIT
if [[ "$mode" != sync ]]; then
    printf 'CHILETRABAJOS_WORKER_TOKEN=%s\nCHILETRABAJOS_ORG_ID=%s\nCHILETRABAJOS_SOCKET=%s\nCHILETRABAJOS_CHROMIUM=%s\n' \
        "$token" "$org" "$root/ipc/worker.sock" "$chrome" > "$config"
    chmod 600 "$config"
fi
sed "s|/opt/galant-post|$release|g;s|/usr/bin/node|$node|;s/^After=network-online.target$/After=network-online.target docker.service/" \
    tools/chiletrabajos-server/chiletrabajos-worker.service > "$unit"
chmod 644 "$unit"
systemctl daemon-reload
systemctl restart "$service"
# Use the actual API container and UID before changing the live environment.
# Only this probe process gets the candidate configuration via stdin.
probe='
import sys
from app.config import settings
from app.network_chiletrabajos_api import worker, SOCKET_URL
from app.version import SOURCE_COMMIT
from types import SimpleNamespace
c=settings()
if sys.argv[1]=="preflight":
    c.chiletrabajos_org_id=sys.stdin.readline().strip()
    c.chiletrabajos_worker_token=sys.stdin.readline().strip()
    c.chiletrabajos_worker_url=SOCKET_URL
if not (c.javiera_calc_secret and c.javiera_calc_url):
    raise SystemExit("Falta la configuración de Javiera")
if c.chiletrabajos_worker_url!=SOCKET_URL:
    raise SystemExit("Falta el canal local de Chiletrabajos")
u=SimpleNamespace(org_id=c.chiletrabajos_org_id)
live=worker(u,"/revision")
if live.get("build")!=SOURCE_COMMIT or SOURCE_COMMIT=="unbuilt":
    raise SystemExit("El proceso activo de Chiletrabajos no corresponde a la API")
print("CHILETRABAJOS_WORKER_COMMIT="+SOURCE_COMMIT)
status=worker(u,"/status")
if status.get("state") not in ("connected","not_connected"):
    raise SystemExit("Estado de conexión desconocido")
r=worker(u,"/login/open",{},timeout=24)
if r.get("state")!="connected" and not (r.get("state")=="login" and r.get("image")):
    raise SystemExit("No se verificó la pantalla de empleador")
print("CHILETRABAJOS_"+sys.argv[1].upper()+"="+r["state"])
'
for attempt in {1..3}; do
    sleep 2
    if printf '%s\n' "$org" "$token" | "${dc[@]}" exec -T api python -c "$probe" preflight; then
        break
    fi
    if (( attempt == 3 )); then echo "No se cambió la API" >&2; exit 1; fi
done
if [[ "$mode" == sync ]]; then
    health
    "${dc[@]}" exec -T api python -c "$probe" connection
    echo "CHILETRABAJOS_SYNC=ok COMMIT=$SOURCE_COMMIT"
    exit 0
fi
install -m 0600 .env.preview "$backup"
api_changed=1
python3 - "$config" <<'PY'
import os, sys, tempfile
from pathlib import Path
path = Path(".env.preview")
config = dict(line.split("=", 1) for line in Path(sys.argv[1]).read_text().splitlines())
values = {key: config[key] for key in ("CHILETRABAJOS_WORKER_TOKEN", "CHILETRABAJOS_ORG_ID")}
values["CHILETRABAJOS_WORKER_URL"] = "unix:///run/chiletrabajos/worker.sock"
lines = [line for line in path.read_text().splitlines() if line.partition("=")[0].strip() not in values]
with tempfile.NamedTemporaryFile(mode="w", dir=".", prefix=".env.preview.", delete=False) as tmp:
    tmp.write("\n".join(lines + [k + "=" + v for k, v in values.items()]) + "\n")
os.replace(tmp.name, path)
PY
"${dc[@]}" up -d --no-deps --no-build --wait --wait-timeout 120 api
health
"${dc[@]}" exec -T api python -c "$probe" connection
systemctl enable "$service"
echo "GALANT_HEALTH=ok COMMIT=$SOURCE_COMMIT"
