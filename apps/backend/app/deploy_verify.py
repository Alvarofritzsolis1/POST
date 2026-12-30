"""Post-deploy checks with synthetic bytes only; no production records are written."""
import argparse
from datetime import timedelta
import json
from pathlib import Path
import tempfile
from time import sleep
from urllib.error import HTTPError
from urllib.request import urlopen

import fitz
from sqlalchemy import inspect

from .config import settings
from .db import SessionLocal, engine
from .galancito_memory import aware
from .galancito_training import WORKER_STALE_SECONDS
from .galancito_training_models import TrainingWorker
from .javiera_irl_dpr import PRODUCT
from .javiera_studio import SECTIONS, import_reference, render_document
from .javiera_formats import initial, integrate
from .javiera_studio_catalog import catalog_reference
from .migrations.v20_0_0 import MIGRATION_ID
from .migrations.v20_8_0_ai_control_center import MIGRATION_ID as AI_MIGRATION_ID
from .migrations.v20_8_1_ai_collaboration import MIGRATION_ID as AI_REVIEW_MIGRATION_ID
from .migrations.v20_8_8_galancito_intake import MIGRATION_ID as GALANCITO_INTAKE_MIGRATION_ID
from .migrations.v20_9_21_real_defect_learning import MIGRATION_ID as REAL_LEARNING_MIGRATION_ID
from .models import utcnow
from .platform_models import SchemaVersion
from .version import SOURCE_COMMIT, VERSION


def verify_training_worker(expected_commit: str):
    for _ in range(30):
        with SessionLocal() as db:
            worker = db.get(TrainingWorker, 1)
            if (worker and worker.resources.get("worker_commit") == expected_commit
                    and aware(worker.updated_at) > utcnow() - timedelta(seconds=WORKER_STALE_SECONDS)):
                return
        sleep(2)
    raise RuntimeError("El servicio de entrenamiento no registró actividad del commit solicitado")


def verify(expected_commit: str):
    if SOURCE_COMMIT != expected_commit:
        raise RuntimeError("El contenedor no corresponde al commit solicitado")
    if len(settings().app_secret) < 48:
        raise RuntimeError("La clave de sesión no cumple la longitud requerida")
    tables = set(inspect(engine).get_table_names())
    expected_tables = {
        "javiera_workbooks", "javiera_workbook_heads", "javiera_workbook_validations",
        "javiera_resets", "javiera_archives",
        "ai_connections", "ai_orchestration", "ai_usage",
        "ai_response_reviews", "ai_real_practice_trials",
    }
    if not expected_tables <= tables:
        raise RuntimeError("Faltan tablas de GALANT (JAVIERA o Centro IA)")
    columns = {column["name"] for column in inspect(engine).get_columns("ai_orchestration")}
    if "review_enabled" not in columns:
        raise RuntimeError("El Centro IA no tiene la migración de colaboración")
    # Verify the conversational CRM fields before exposing the new UI to users.
    if "facebook_leads" not in tables:
        raise RuntimeError("Falta la tabla de contactos de Facebook")
    lead_columns = {column["name"] for column in inspect(engine).get_columns("facebook_leads")}
    if not {"interest_type", "team_available", "work_area", "name_opt_out"} <= lead_columns:
        raise RuntimeError("Falta aplicar la migración de fichas Galancito")
    with SessionLocal() as db:
        for required in (MIGRATION_ID, AI_MIGRATION_ID, AI_REVIEW_MIGRATION_ID,
                         GALANCITO_INTAKE_MIGRATION_ID, REAL_LEARNING_MIGRATION_ID):
            if not db.get(SchemaVersion, required):
                raise RuntimeError("Falta una migración verificada: " + required)
    private = Path(settings().document_dir)
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=private) as stream:
        stream.write(b"galant-private-storage-check")
        stream.seek(0)
        if stream.read() != b"galant-private-storage-check":
            raise RuntimeError("El almacenamiento privado no permite lectura y escritura")
    for path in ("/api/v1/javiera/studio/catalog", "/api/v1/javiera/v166/dossiers",
                 "/api/v1/admin/ai/bootstrap",
                 "/api/v1/admin/ai/real-learning/plan"):
        try:
            with urlopen("http://127.0.0.1:8000" + path, timeout=5):
                raise RuntimeError("Una ruta privada permite acceso anónimo")
        except HTTPError as error:
            if error.code != 401:
                raise RuntimeError("Respuesta inesperada de autenticación") from None
    verify_native_pdf()
    return {"version": VERSION, "commit": SOURCE_COMMIT, "migration": MIGRATION_ID,
            "ai_migration": AI_MIGRATION_ID, "ai_review_migration": AI_REVIEW_MIGRATION_ID,
            "real_learning_migration": REAL_LEARNING_MIGRATION_ID,
            "private_storage": "ok", "anonymous_access": "blocked",
            "native_pdf": "ok"}


def verify_native_pdf():
    sample = initial("irl", {"worker": {"name": "GALANT QA"}, "unused": "PRIVATE_INPUT_MUST_NOT_BE_EXPORTED"})
    sample.values["role"] = "ESTRUCTURERO METÁLICO"
    integrate(sample, "irl", import_reference("irl", sample.values["role"], catalog_reference()))
    product = next(block for block in sample.blocks if block.section == SECTIONS["irl"][3])
    product.text = "\n".join(
        f"{label}:\nDato sintético QA-{index:02d}"
        for index, label in enumerate(PRODUCT, 1)
    )
    raw = render_document("irl", sample, folio="QA")
    with fitz.open(stream=raw, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
        if len(document) != 11 or "Antecedentes de la faena" in text or "NORMAS GENERALES DE SEGURIDAD" not in text or "DPR-IRL-03" not in text or "GALANT QA" not in text or "Folio QA" not in text or "BORRADOR" in text:
            raise RuntimeError("El PDF nativo no contiene los datos esperados")
        if any(f"QA-{index:02d}" not in text for index in range(1, len(PRODUCT) + 1)):
            raise RuntimeError("El PDF nativo omitió datos de la ficha de seguridad")
        if "PRIVATE_INPUT_MUST_NOT_BE_EXPORTED" in text:
            raise RuntimeError("Se imprimió un campo ajeno al documento")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--training-worker-only", action="store_true")
    args = parser.parse_args()
    if args.training_worker_only:
        verify_training_worker(args.expected_commit)
        print("Servicio de entrenamiento verificado")
    else:
        print(json.dumps(verify(args.expected_commit), ensure_ascii=False))
