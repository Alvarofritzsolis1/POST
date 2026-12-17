#!/usr/bin/env bash
# Run on the GALANT VPS as root. Never sends an offer.
set -Eeuo pipefail
umask 077
cd /opt/galant-post
exec 9>/run/lock/galant-post-deploy.lock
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
# Only accept a private IPv4 gateway of a bridge attached to the running API.
gateway=$(docker inspect "$api_id" --format '{{json .NetworkSettings.Networks}}' |
    python3 -c 'import ipaddress,json,sys
for net in json.load(sys.stdin).values():
    if not net.get("Gateway"): continue
    ip=ipaddress.ip_address(net["Gateway"])
    if any(ip in ipaddress.ip_network(c) for c in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        print(ip)
        break
else: sys.exit("No se encontró una puerta de enlace privada para la API")')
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
install -d -m 0755 "$root"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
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
install -d -m 0700 /etc/galant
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
install -d -m 0755 "$release/tools/"{chiletrabajos-server,chilebot-local}
install -m 0644 tools/chiletrabajos-server/{worker,listing}.mjs "$release/tools/chiletrabajos-server/"
install -m 0644 tools/chilebot-local/{cdp.mjs,portal.js,session.js} "$release/tools/chilebot-local/"
chmod 0755 "$release" "$release/tools"
trap rollback EXIT
printf 'CHILETRABAJOS_WORKER_TOKEN=%s\nCHILETRABAJOS_ORG_ID=%s\nCHILETRABAJOS_BIND=%s\nCHILETRABAJOS_CHROMIUM=%s\n' \
    "$token" "$org" "$gateway" "$chrome" > "$config"
chmod 600 "$config"
sed "s|/opt/galant-post|$release|g;s|/usr/bin/node|$node|;s/^After=network-online.target$/After=network-online.target docker.service/" \
    tools/chiletrabajos-server/chiletrabajos-worker.service > "$unit"
chmod 644 "$unit"
systemctl daemon-reload
systemctl restart "$service"
# Test the browser before touching the API. Never log login images or tokens.
python3 - "$config" "$gateway" <<'PY'
import json, sys, time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
token = dict(line.split("=", 1) for line in Path(sys.argv[1]).read_text().splitlines())["CHILETRABAJOS_WORKER_TOKEN"]
req = Request("http://" + sys.argv[2] + ":8767/login/open", data=b"{}", headers={"Authorization": "Bearer " + token})
for attempt in range(3):
    time.sleep(2)
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=30) as response:
            result = json.load(response)
        if result["state"] == "connected" or (result["state"] == "login" and result.get("image")):
            break
    except OSError:
        pass
else:
    sys.exit("El navegador no abrió Chiletrabajos. La configuración de la API sigue intacta.")
PY
install -m 0600 .env.preview "$backup"
api_changed=1
python3 - "$config" "$gateway" <<'PY'
import os, sys, tempfile
from pathlib import Path
path = Path(".env.preview")
config = dict(line.split("=", 1) for line in Path(sys.argv[1]).read_text().splitlines())
values = {key: config[key] for key in ("CHILETRABAJOS_WORKER_TOKEN", "CHILETRABAJOS_ORG_ID")}
values["CHILETRABAJOS_WORKER_URL"] = "http://" + sys.argv[2] + ":8767"
lines = [line for line in path.read_text().splitlines() if line.partition("=")[0].strip() not in values]
with tempfile.NamedTemporaryFile(mode="w", dir=".", prefix=".env.preview.", delete=False) as tmp:
    tmp.write("\n".join(lines + [k + "=" + v for k, v in values.items()]) + "\n")
os.replace(tmp.name, path)
PY
"${dc[@]}" up -d --no-deps --no-build --wait --wait-timeout 120 api
health
"${dc[@]}" exec -T api python -c '
from app.config import settings
from app.network_chiletrabajos_api import worker
from types import SimpleNamespace
c=settings()
if not (c.javiera_calc_secret and c.javiera_calc_url):
    raise SystemExit("Falta la configuración de Javiera")
r=worker(SimpleNamespace(org_id=c.chiletrabajos_org_id),"/login/open",{},timeout=24)
if r.get("state")!="connected" and not (r.get("state")=="login" and r.get("image")):
    raise SystemExit("No se verificó la pantalla de empleador")
print("CHILETRABAJOS_CONNECTION="+r["state"])
'
systemctl enable "$service"
echo "GALANT_HEALTH=ok COMMIT=$SOURCE_COMMIT"
