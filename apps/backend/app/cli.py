"""Administración local de cuentas en una organización compartida."""
import argparse
from getpass import getpass

from sqlalchemy import func, select

from .db import Base, SessionLocal, engine
from .models import AuditEvent, Document, Organization, User, SecurityRateBucket
from . import platform_models
from . import ops_models, control_models, network_models, ine_models  # registrar tablas antes de crear esquema
from .ops_models import AuditPeriod, Contractor, ContractorWorksite, MonthlyDocument, OpsChange, Worker, WorkerAssignment, Worksite
from .control_models import ContributionControl, MonthlyActivity, ContractRegister, ContractAmendment, ProcessCalendar, WorkTask, OffboardingCase, RequirementApplicability
from .ops_api import DEFAULT_SITES, INITIAL_PERIOD, ensure_sites
from .security import hash_password
from .platform_models import BackupCheckpoint, SchemaVersion
from .version import VERSION
from .migrations import v0_6_0, v0_7_0, v8_1_0, v13_1_0, v16_0_0, v16_0_1, v16_6_0, v20_0_0, v20_1_0_facebook, v20_2_0_facebook_tests, v20_3_0_network_facebook_optin, v20_5_0_ine, v20_7_0_facebook_crm, v20_7_1_galancito, v20_7_4_galancito_followup
from . import v81_models, configuration_models, javiera_models, javiera_v166_models, javiera_workbook_models  # register additive tables
from . import facebook_crm_models  # isolated inbox data; no modifications to historical contractor records
from . import facebook_publication_models  # cache/queue without Page Access Token
from . import galancito_knowledge_models
from . import ai_models
from .migrations import v20_7_5_galancito_learning, v20_8_0_ai_control_center, v20_8_1_ai_collaboration, v20_8_7_global_lightning, v20_8_8_galancito_intake
from .migrations import javiera_quality_checks, javiera_studio_drafts, javiera_studio_formats, javiera_worksite_settings
from .migrations import galancito_training
from .migrations import v20_9_32_employee_count, resident_chat_notes, contractor_directory, directory_interests, network_zones
from .migrations import v20_9_0_galancito_links, v20_9_1_galancito_memory, v20_9_4_facebook_contact_sheet, v20_9_7_facebook_publications, v20_9_8_facebook_interactions, v20_9_9_network_candidates, v20_9_14_contact_email, v20_9_14_internal_conversation
from . import ai_quality_models  # registro de evaluaciones auditadas
from .migrations import account_permissions, network_candidate_review, network_publication_review, network_bne_publications, network_bne_drafts, network_bne_connections, network_bne_worksite_defaults, network_bne_tracking, network_bne_sync_state
from .migrations import v20_9_19_ai_quality_review, v20_9_21_real_defect_learning, v20_9_23_max_power, v20_9_27_social_posters, v20_9_31_network_quick_copy
from . import max_power_models  # Tablas persistentes de MAX POWER
from .ai_global_lightning import sync_org as sync_org_global_lightning


def record_verified_backup(db, sha256: str):
    import re
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise SystemExit("Se requiere SHA256 del respaldo tras verificar su restauración aislada")
    for org_id in db.scalars(select(Organization.id)).all():
        db.add(BackupCheckpoint(org_id=org_id, sha256=sha256))


def migrate(db):
    """Versioned, additive 0.6 migration; leaves all historical tables intact."""
    SchemaVersion.__table__.create(bind=db.connection(), checkfirst=True)
    # Additive table, independent of official version numbering.
    SecurityRateBucket.__table__.create(bind=db.connection(), checkfirst=True)
    if not db.get(SchemaVersion, v0_6_0.MIGRATION_ID):
        v0_6_0.upgrade(db.connection())
        db.add(SchemaVersion(version=v0_6_0.MIGRATION_ID))
    if not db.get(SchemaVersion, v0_7_0.MIGRATION_ID):
        v0_7_0.upgrade(db.connection())
        db.add(SchemaVersion(version=v0_7_0.MIGRATION_ID))
    if not db.get(SchemaVersion, v8_1_0.MIGRATION_ID):
        v8_1_0.upgrade(db)
        db.add(SchemaVersion(version=v8_1_0.MIGRATION_ID))

    if not db.get(SchemaVersion, v13_1_0.MIGRATION_ID):
        v13_1_0.upgrade(db)
        db.add(SchemaVersion(version=v13_1_0.MIGRATION_ID))

    if not db.get(SchemaVersion, v16_0_0.MIGRATION_ID):
        v16_0_0.upgrade(db.connection())
        db.add(SchemaVersion(version=v16_0_0.MIGRATION_ID))

    if not db.get(SchemaVersion, v16_0_1.MIGRATION_ID):
        v16_0_1.upgrade(db.connection())
        db.add(SchemaVersion(version=v16_0_1.MIGRATION_ID))

    if not db.get(SchemaVersion, v16_6_0.MIGRATION_ID):
        v16_6_0.upgrade(db.connection())
        db.add(SchemaVersion(version=v16_6_0.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_0_0.MIGRATION_ID):
        v20_0_0.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_0_0.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_1_0_facebook.MIGRATION_ID):
        v20_1_0_facebook.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_1_0_facebook.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_2_0_facebook_tests.MIGRATION_ID):
        v20_2_0_facebook_tests.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_2_0_facebook_tests.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_3_0_network_facebook_optin.MIGRATION_ID):
        v20_3_0_network_facebook_optin.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_3_0_network_facebook_optin.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_5_0_ine.MIGRATION_ID):
        v20_5_0_ine.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_5_0_ine.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_7_0_facebook_crm.MIGRATION_ID):
        v20_7_0_facebook_crm.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_7_0_facebook_crm.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_7_1_galancito.MIGRATION_ID):
        v20_7_1_galancito.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_7_1_galancito.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_7_4_galancito_followup.MIGRATION_ID):
        v20_7_4_galancito_followup.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_7_4_galancito_followup.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_7_5_galancito_learning.MIGRATION_ID):
        v20_7_5_galancito_learning.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_7_5_galancito_learning.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_8_0_ai_control_center.MIGRATION_ID):
        v20_8_0_ai_control_center.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_8_0_ai_control_center.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_8_1_ai_collaboration.MIGRATION_ID):
        v20_8_1_ai_collaboration.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_8_1_ai_collaboration.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_8_7_global_lightning.MIGRATION_ID):
        v20_8_7_global_lightning.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_8_7_global_lightning.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_8_8_galancito_intake.MIGRATION_ID):
        v20_8_8_galancito_intake.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_8_8_galancito_intake.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_9_0_galancito_links.MIGRATION_ID):
        v20_9_0_galancito_links.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_0_galancito_links.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_1_galancito_memory.MIGRATION_ID):
        v20_9_1_galancito_memory.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_1_galancito_memory.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_4_facebook_contact_sheet.MIGRATION_ID):
        v20_9_4_facebook_contact_sheet.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_4_facebook_contact_sheet.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_7_facebook_publications.MIGRATION_ID):
        v20_9_7_facebook_publications.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_7_facebook_publications.MIGRATION_ID))
    if not db.get(SchemaVersion, galancito_training.MIGRATION_ID):
        galancito_training.upgrade(db.connection())
        db.add(SchemaVersion(version=galancito_training.MIGRATION_ID))

    if not db.get(SchemaVersion, v20_9_8_facebook_interactions.MIGRATION_ID):
        v20_9_8_facebook_interactions.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_8_facebook_interactions.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_9_network_candidates.MIGRATION_ID):
        v20_9_9_network_candidates.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_9_network_candidates.MIGRATION_ID))
    if not db.get(SchemaVersion, resident_chat_notes.MIGRATION_ID):
        resident_chat_notes.upgrade(db.connection())
        db.add(SchemaVersion(version=resident_chat_notes.MIGRATION_ID))
    if not db.get(SchemaVersion, contractor_directory.MIGRATION_ID):
        contractor_directory.upgrade(db.connection())
        db.add(SchemaVersion(version=contractor_directory.MIGRATION_ID))
    if not db.get(SchemaVersion, directory_interests.MIGRATION_ID):
        directory_interests.upgrade(db.connection())
        db.add(SchemaVersion(version=directory_interests.MIGRATION_ID))
    if not db.get(SchemaVersion, network_zones.MIGRATION_ID):
        network_zones.upgrade(db.connection())
        db.add(SchemaVersion(version=network_zones.MIGRATION_ID))
    # Idempotent CRM column reconciliation. Historical schema-version snapshots
    # stay unchanged; this ensures optional contact fields are present even on
    # installations where the CRM version marker already exists.
    v20_9_14_contact_email.upgrade(db.connection())
    if not db.get(SchemaVersion, v20_9_14_internal_conversation.MIGRATION_ID):
        v20_9_14_internal_conversation.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_14_internal_conversation.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_19_ai_quality_review.MIGRATION_ID):
        v20_9_19_ai_quality_review.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_19_ai_quality_review.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_21_real_defect_learning.MIGRATION_ID):
        v20_9_21_real_defect_learning.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_21_real_defect_learning.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_23_max_power.MIGRATION_ID):
        v20_9_23_max_power.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_23_max_power.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_27_social_posters.MIGRATION_ID):
        v20_9_27_social_posters.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_27_social_posters.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_31_network_quick_copy.MIGRATION_ID):
        v20_9_31_network_quick_copy.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_31_network_quick_copy.MIGRATION_ID))
    if not db.get(SchemaVersion, network_publication_review.MIGRATION_ID):
        network_publication_review.upgrade(db.connection())
        db.add(SchemaVersion(version=network_publication_review.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_publications.MIGRATION_ID):
        network_bne_publications.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_publications.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_drafts.MIGRATION_ID):
        network_bne_drafts.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_drafts.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_connections.MIGRATION_ID):
        network_bne_connections.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_connections.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_worksite_defaults.MIGRATION_ID):
        network_bne_worksite_defaults.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_worksite_defaults.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_tracking.MIGRATION_ID):
        network_bne_tracking.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_tracking.MIGRATION_ID))
    if not db.get(SchemaVersion, network_bne_sync_state.MIGRATION_ID):
        network_bne_sync_state.upgrade(db.connection())
        db.add(SchemaVersion(version=network_bne_sync_state.MIGRATION_ID))
    if not db.get(SchemaVersion, network_candidate_review.MIGRATION_ID):
        network_candidate_review.upgrade(db.connection())
        db.add(SchemaVersion(version=network_candidate_review.MIGRATION_ID))
    if not db.get(SchemaVersion, v20_9_32_employee_count.MIGRATION_ID):
        v20_9_32_employee_count.upgrade(db.connection())
        db.add(SchemaVersion(version=v20_9_32_employee_count.MIGRATION_ID))
    if not db.get(SchemaVersion, javiera_studio_drafts.MIGRATION_ID):
        javiera_studio_drafts.upgrade(db.connection())
        db.add(SchemaVersion(version=javiera_studio_drafts.MIGRATION_ID))
    if not db.get(SchemaVersion, javiera_studio_formats.MIGRATION_ID):
        javiera_studio_formats.upgrade(db.connection())
        db.add(SchemaVersion(version=javiera_studio_formats.MIGRATION_ID))
    if not db.get(SchemaVersion, javiera_worksite_settings.MIGRATION_ID):
        javiera_worksite_settings.upgrade(db.connection())
        db.add(SchemaVersion(version=javiera_worksite_settings.MIGRATION_ID))
    if not db.get(SchemaVersion, javiera_quality_checks.MIGRATION_ID):
        javiera_quality_checks.upgrade(db.connection())
        db.add(SchemaVersion(version=javiera_quality_checks.MIGRATION_ID))
    if not db.get(SchemaVersion, account_permissions.MIGRATION_ID):
        account_permissions.upgrade(db.connection())
        db.add(SchemaVersion(version=account_permissions.MIGRATION_ID))




def find_admin(db, email: str) -> User:
    admin = db.scalar(select(User).where(User.email == email.strip().lower()))
    if admin is None or not admin.enabled or admin.role != "admin":
        raise SystemExit("El correo de referencia no corresponde a un administrador habilitado")
    return admin


def check_empty_organization(db, org_id: str, user_id: str) -> None:
    """No transferir silenciosamente información entre organizaciones."""
    others = db.scalar(select(func.count(User.id)).where(User.org_id == org_id, User.id != user_id))
    if others:
        raise SystemExit("Organización de origen con otros usuarios: requiere migración administrada")
    for model in (Document, Contractor, ContractorWorksite, Worker, WorkerAssignment, OpsChange, MonthlyDocument, ContributionControl, MonthlyActivity, ContractRegister, ContractAmendment, ProcessCalendar, WorkTask, OffboardingCase, RequirementApplicability):
        if db.scalar(select(model.id).where(model.org_id == org_id).limit(1)):
            raise SystemExit("La organización de origen tiene registros: no se moverán ni perderán datos. Requiere migración supervisada")
    # Se permiten únicamente las tres obras y períodos iniciales creados por init-db.
    sites = db.scalars(select(Worksite).where(Worksite.org_id == org_id)).all()
    if any(site.name not in DEFAULT_SITES for site in sites):
        raise SystemExit("La organización de origen tiene obras personalizadas; requiere migración supervisada")
    periods = db.scalars(select(AuditPeriod).where(AuditPeriod.org_id == org_id)).all()
    if any(p.period != INITIAL_PERIOD for p in periods):
        raise SystemExit("La organización de origen tiene períodos personalizados; requiere migración supervisada")


def main():
    parser = argparse.ArgumentParser(description="Herramientas administrativas GALANT POST")
    cmds = parser.add_subparsers(dest="action", required=True)
    cmds.add_parser("init-db")
    upgrade = cmds.add_parser("migrate-db", help="Migración aditiva tras restauración de prueba")
    upgrade.add_argument("--verified-backup-sha256", required=True)
    verified = cmds.add_parser("register-verified-backup", help="Habilitar reconciliación tras verificar restauración")
    verified.add_argument("--verified-backup-sha256", required=True)
    admin = cmds.add_parser("create-admin", help="Crear empresa NUEVA y su administrador inicial")
    admin.add_argument("--email", required=True)
    admin.add_argument("--organization", default="Mi organización")
    for command in ("create-user", "link-user"):
        cmd = cmds.add_parser(command, help="Crear o vincular usuario a empresa EXISTENTE")
        cmd.add_argument("--email", required=True)
        cmd.add_argument("--admin-email", required=True, help="Administrador de la empresa que compartirá sus contratistas")
        cmd.add_argument("--role", choices=("admin", "administrative", "resident", "doc_reviewer", "ine_supervisor", "preventionist"), default="administrative")
        if command == "link-user":
            cmd.add_argument("--apply", action="store_true")
            cmd.add_argument("--backup", help="pg_dump custom validado con pg_restore --list")
    diag = cmds.add_parser("diagnose-user")
    diag.add_argument("--email", required=True)
    args = parser.parse_args()
    if args.action == "register-verified-backup":
        with SessionLocal.begin() as db:
            record_verified_backup(db, args.verified_backup_sha256)
        print("Respaldo verificado registrado para las organizaciones")
        return
    if args.action == "migrate-db":
        with SessionLocal.begin() as db:
            migrate(db)
            record_verified_backup(db, args.verified_backup_sha256)
        with SessionLocal() as db:
            org_ids = db.scalars(select(Organization.id)).all()
        for org_id in org_ids:
            with SessionLocal() as db:
                ensure_sites(db, org_id)
        print(f"Esquema {VERSION} migrado sin eliminar datos")
        return
    if args.action == "diagnose-user":
        import json
        with SessionLocal() as db:
            target = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if target is None:
                raise SystemExit("Cuenta no encontrada")
            org = db.get(Organization, target.org_id)
            records = {}
            for table in Base.metadata.sorted_tables:
                if "org_id" in table.c:
                    records[table.name] = db.scalar(select(func.count()).select_from(table).where(table.c.org_id == org.id))
            print(json.dumps({"email": target.email, "user_id": target.id, "org_id": org.id, "organization": org.name, "records": records}, ensure_ascii=False))
        return

    if args.action == "init-db":
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            org_ids = db.scalars(select(Organization.id)).all()
        for org_id in org_ids:
            with SessionLocal() as db:
                ensure_sites(db, org_id)
        with SessionLocal.begin() as db:
            migrate(db)
        print("Tablas inicializadas (sin borrar datos)")
        return

    email = args.email.strip().lower()
    if args.action == "link-user":
        with SessionLocal.begin() as db:
            admin = find_admin(db, args.admin_email)
            target = db.scalar(select(User).where(User.email == email))
            if target is None:
                raise SystemExit("La cuenta no existe. Usa create-user para crearla")
            if target.id == admin.id:
                raise SystemExit("No puedes reasignar la cuenta del administrador de referencia")
            old_access = (target.org_id, target.role)
            if target.org_id != admin.org_id:
                db.scalar(select(Organization).where(Organization.id == target.org_id).with_for_update())
                check_empty_organization(db, target.org_id, target.id)
                for table in Base.metadata.sorted_tables:
                    if "org_id" in table.c and table.name not in {"users", "worksites", "audit_periods", "audit_events"}:
                        if db.scalar(select(func.count()).select_from(table).where(table.c.org_id == target.org_id)):
                            raise SystemExit("La organización contiene datos; requiere migración supervisada")
                if not args.apply:
                    print("Plan: vincular cuenta vacía. Repetir con --apply --backup RUTA tras verificar restauración")
                    return
                import hashlib
                import subprocess
                from pathlib import Path
                path = Path(args.backup or "")
                if not path.is_file() or path.stat().st_size == 0:
                    raise SystemExit("Se requiere respaldo pg_dump custom no vacío")
                subprocess.run(["pg_restore", "--list", str(path)], check=True, stdout=subprocess.DEVNULL)
                with path.open("rb") as backup_stream:
                    backup_hash = hashlib.file_digest(backup_stream, "sha256").hexdigest()
                old_org = target.org_id
                target.org_id = admin.org_id
                from .ops_api import audit_change
                audit_change(db, admin, "user", target.id, {"organization_link": {"from": old_org, "to": admin.org_id, "backup_sha256": backup_hash}})
            target.role = args.role
            if old_access != (target.org_id, target.role):
                from .network_accounts import revoke_sessions
                revoke_sessions(db, target)
        print("Usuario vinculado a la misma organización. Debe cerrar sesión y volver a ingresar")
        return

    pw = getpass("Contraseña (mínimo 12 caracteres): ")
    if pw != getpass("Confirmar contraseña: "):
        raise SystemExit("Las contraseñas son diferentes")
    hashed = hash_password(pw)
    with SessionLocal.begin() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("Ese correo ya existe. Para una cuenta vacía usa link-user")
        if args.action == "create-admin":
            if db.scalar(select(Organization.id).where(Organization.name == args.organization)):
                raise SystemExit("Ya existe esa organización; usa create-user --admin-email para compartir datos")
            org = Organization(name=args.organization)
            db.add(org)
            db.flush()
            db.add(User(email=email, org_id=org.id, role="admin", password_hash=hashed))
            db.flush()
            sync_org_global_lightning(db, org.id)
            org_id = org.id
        else:
            existing_admin = find_admin(db, args.admin_email)
            org_id = existing_admin.org_id
            db.add(User(email=email, org_id=org_id, role=args.role, password_hash=hashed))
    with SessionLocal() as db:
        ensure_sites(db, org_id)
    print("Cuenta creada dentro de empresa existente" if args.action == "create-user"
          else "Empresa y administrador inicial creados. Usa create-user para agregar colaboradores")


if __name__ == "__main__":
    main()


