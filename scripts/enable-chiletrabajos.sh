#!/usr/bin/env bash
# Run on the GALANT VPS as root. Never sends an offer.
set -Eeuo pipefail
umask 077
cd /opt/galant-post
exec 9>/run/lock/galant-post-deploy.lock
flock -n 9
dc=(docker compose --env-file .env.preview -f docker-compose.preview.yml)
api_id=$("${dc[@]}" ps -q api)
test -n "$api_id"
export SOURCE_COMMIT=$("${dc[@]}" exec -T api python -c 'from app.version import SOURCE_COMMIT; print(SOURCE_COMMIT)')
test "$SOURCE_COMMIT" = "$(git rev-parse HEAD)"
network=''
while IFS= read -r candidate; do
    if [[ $(docker network inspect "$candidate" --format '{{.Internal}}') == false ]]; then
        network=$candidate
        break
    fi
done < <(docker inspect "$api_id" --format '{{range $name, $details := .NetworkSettings.Networks}}{{println $name}}{{end}}')
test -n "$network"
install -d -m 0700 /etc/galant
config=/etc/galant/chiletrabajos-worker.env
if [[ ! -f "$config" ]]; then
    org=$("${dc[@]}" exec -T api python -c '
from sqlalchemy import select
from app.db import SessionLocal
from app.models import Organization
with SessionLocal() as db:
    ids=list(db.scalars(select(Organization.id)))
    if len(ids)!=1:
        raise SystemExit("Selecciona explícitamente la organización antes de habilitar Chiletrabajos")
    print(ids[0])
')
    token=$(openssl rand -hex 32)
    printf 'CHILETRABAJOS_WORKER_TOKEN=%s\nCHILETRABAJOS_ORG_ID=%s\n' "$token" "$org" > "$config"
fi
chmod 600 "$config"
python3 - "$config" <<'PY'
from pathlib import Path
import re, sys
values=dict(line.split("=",1) for line in Path(sys.argv[1]).read_text().splitlines())
assert re.fullmatch(r"[0-9a-f]{64}",values["CHILETRABAJOS_WORKER_TOKEN"])
assert re.fullmatch(r"[A-Za-z0-9-]{1,100}",values["CHILETRABAJOS_ORG_ID"])
PY
# Use the host sandbox, since default Docker isolation blocks Chromium namespaces.
if ! command -v node >/dev/null || ! node -e 'if(Number(process.versions.node.split(".")[0])<22)process.exit(1)'; then
    echo "Se requiere Node.js 22 o superior en el VPS" >&2
    exit 1
fi
if ! command -v chromium >/dev/null || ! command -v xvfb-run >/dev/null; then
    . /etc/os-release
    if [[ "$ID" != debian ]]; then
        echo "Instala Chromium con sandbox y Xvfb para esta distribución antes de continuar" >&2
        exit 1
    fi
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove chromium chromium-sandbox xvfb xauth
fi
gateway=$(docker network inspect "$network" --format '{{(index .IPAM.Config 0).Gateway}}')
test -n "$gateway"
getent passwd galant-chiletrabajos >/dev/null || useradd --system --create-home galant-chiletrabajos
install -d -m 0755 /opt/galant-chiletrabajos/tools
cp -R tools/chiletrabajos-server tools/chilebot-local /opt/galant-chiletrabajos/tools/
chmod -R a+rX /opt/galant-chiletrabajos/tools
python3 - "$config" "$gateway" <<'CONFIG'
from pathlib import Path
import sys
path=Path(sys.argv[1])
lines=[line for line in path.read_text().splitlines() if not line.startswith("CHILETRABAJOS_BIND=")]
path.write_text("\n".join(lines+["CHILETRABAJOS_BIND="+sys.argv[2]])+"\n")
CONFIG
sed 's|WorkingDirectory=/opt/galant-post|WorkingDirectory=/opt/galant-chiletrabajos|;s|/opt/galant-post/tools/|/opt/galant-chiletrabajos/tools/|' \
    tools/chiletrabajos-server/chiletrabajos-worker.service > /etc/systemd/system/galant-chiletrabajos.service
systemctl daemon-reload
systemctl enable --now galant-chiletrabajos.service
systemctl restart galant-chiletrabajos.service
# Keep the shared token in root-only files and pass no secret through logs.
python3 - "$config" "$gateway" <<'PY'
import os
from pathlib import Path
import sys
path=Path(".env.preview")
original=path.read_text()
values=dict(line.split("=",1) for line in Path(sys.argv[1]).read_text().splitlines())
values.pop("CHILETRABAJOS_BIND", None)
values["CHILETRABAJOS_WORKER_URL"]="http://"+sys.argv[2]+":8767"
lines=original.splitlines()
for name,value in values.items():
    lines=[line for line in lines if not line.startswith(name+"=")]
    lines.append(name+"="+value)
backup=Path("/etc/galant/chiletrabajos-before.env")
backup.write_text(original)
backup.chmod(0o600)
temporary=path.with_suffix(".preview.tmp")
temporary.write_text("\n".join(lines)+"\n")
temporary.chmod(0o600)
os.replace(temporary,path)
PY
"${dc[@]}" up -d --no-deps --no-build api
for attempt in {1..30}; do
    if "${dc[@]}" exec -T api python -c '
from app.config import settings
from app.network_chiletrabajos_api import worker
from types import SimpleNamespace
c=settings()
r=worker(SimpleNamespace(org_id=c.chiletrabajos_org_id),"/login/open",{},timeout=24)
assert r["state"] in ("connected","login")
print("CHILETRABAJOS_CONNECTION="+r["state"])
'; then exit 0; fi
    sleep 2
done
cp /etc/galant/chiletrabajos-before.env .env.preview
chmod 600 .env.preview
"${dc[@]}" up -d --no-deps --no-build api
exit 1
