# syntax=docker/dockerfile:1
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng \
    postgresql-client libglib2.0-0 libreoffice-calc python3-uno fonts-dejavu-core \
    fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY apps/backend/requirements.txt ./requirements.txt
# Remove unused ImageMath from Pillow 13.0.0 before committing this layer.
RUN --mount=type=secret,id=proxy_ca,required=false <<'INSTALL'
set -eu
    if [ -s /run/secrets/proxy_ca ]; then \
      PIP_CERT=/run/secrets/proxy_ca pip install --no-cache-dir -r requirements.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi
python - <<'PY'
from importlib.util import find_spec
from pathlib import Path
import PIL

if PIL.__version__ == "13.0.0":
    extension = find_spec("PIL._imagingmath")
    if extension is None or not extension.origin:
        raise SystemExit("Unexpected Pillow build")
    Path(extension.origin).unlink()
    if find_spec("PIL._imagingmath") is not None:
        raise SystemExit("ImageMath extension still installed")
PY
INSTALL
COPY apps/backend/app ./app
ARG SOURCE_COMMIT=unknown
ARG GALANT_HELD_CHILETRABAJOS_COMMIT=""
RUN <<'SETUP'
set -eu
python - <<'PYTHON'
import os
from pathlib import Path
import re

source_commit = os.environ["SOURCE_COMMIT"]
held_commit = os.environ["GALANT_HELD_CHILETRABAJOS_COMMIT"]
if held_commit and not re.fullmatch("[0-9a-f]{40}", held_commit):
    raise SystemExit("Invalid Chiletrabajos worker commit")
Path("app/build_revision.py").write_text(
    f"SOURCE_COMMIT = {source_commit!r}\n"
    f"HELD_CHILETRABAJOS_COMMIT = {held_commit!r}\n",
    encoding="utf-8",
)
PYTHON
# git checkout de despliegue utiliza umask 077: el contexto puede contener
# archivos 0600 y directorios 0700. COPY preserva esos permisos.
# Dejar el código legible (no escribible) para UID 10001 sin relajar permisos
# de secretos ni modificar el checkout o volúmenes del VPS.
chmod -R a+rX /srv/app
useradd --uid 10001 --create-home --shell /usr/sbin/nologin galant
mkdir -p /2b-control && chown 10001:10001 /2b-control
SETUP
LABEL org.galant.held-chiletrabajos-commit="${GALANT_HELD_CHILETRABAJOS_COMMIT}"
USER galant
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
