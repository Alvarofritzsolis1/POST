"""Allowlisted aggregate read-only tools. No generated SQL or private row contents."""
import re
from sqlalchemy import select, func
from .galancito_triage import plain
from .ops_models import ContractorWorksite
from .platform_models import AttendanceWeek, ImportBatch
from .control_models import ContributionControl, WorkTask
from .ine_models import IneRow
from .javiera_models import JavieraDossier

def module_query(message):
    text = plain(message)
    # Only requests for counts or status. General explanations remain advice.
    if not re.search(r"\b(?:cuantos|cuantas|cantidad|numero|resumen|estado|recuento)\b", text):
        return None
    checks = (
        ("attendance", r"\b(?:semanas de asistencia|registros de asistencia|control de asistencia)\b"),
        ("contributions", r"\b(?:cotizaciones|pagos previsionales)\b"),
        ("ine", r"\b(?:registros ine|filas ine|filas del ine|registros del ine)\b"),
        ("javiera", r"\b(?:expedientes javiera|expedientes de javiera|dossiers javiera)\b"),
        ("administration", r"\b(?:tareas administrativas|tareas de gestion)\b"),
        ("imports", r"\b(?:importaciones|lotes de importacion)\b"),
    )
    found = [name for name, pattern in checks if re.search(pattern, text)]
    return found[0] if len(found) == 1 else "ambiguous" if found else None

def aggregate_module(db, user, module, site_ids, label, period, *, named=False, date_filter=False):
    if user.role != "admin":
        return "Esta consulta requiere permisos de administración.", "permission"
    if module == "ambiguous":
        return "Indica un módulo para consultar sus registros por separado.", "module_unavailable"
    org = user.org_id
    if module in {"javiera", "imports"} and (period or date_filter):
        return "Esta herramienta no admite filtros temporales para este módulo; no se devolverá un total sin el período solicitado.", "module_unavailable"
    if module == "imports":
        if named:
            return "El historial de importaciones se registra por organización, no por obra. No puedo verificar ese filtro.", "module_unavailable"
        count = db.scalar(select(func.count(ImportBatch.id)).where(ImportBatch.org_id == org)) or 0
        return f"Lotes de importación registrados en la organización: {count}. No equivale a filas importadas correctamente.", module
    if module == "javiera":
        count = db.scalar(select(func.count(JavieraDossier.id)).where(
            JavieraDossier.org_id == org, JavieraDossier.site_id.in_(site_ids))) or 0
        return f"Expedientes JAVIERA asociados a {label}: {count}. Excluye expedientes sin obra asignada; no certifica documentos.", module
    if date_filter and not period:
        return "Indica un mes y año para verificar el período; no se devolverá un total de otro período.", "module_unavailable"
    if module == "ine":
        model = IneRow
        query = select(func.count(model.id)).where(model.org_id == org, model.site_id.in_(site_ids))
        if period:
            query = query.where(model.period == period)
        count = db.scalar(query) or 0
        return (f"Filas INE asociadas a {label} ({period or 'todos los períodos'}): {count}. "
                "Excluye filas sin obra asignada; no equivale a cantidad de contratistas únicos."), module
    if module == "administration":
        model, column = WorkTask, WorkTask.status
        query = select(column, func.count(model.id)).where(model.org_id == org, model.worksite_id.in_(site_ids))
        title, note = "Tareas administrativas por estado", "No es una calificación de desempeño."
    else:
        model, column = (AttendanceWeek, AttendanceWeek.review_state) if module == "attendance" else (ContributionControl, ContributionControl.review_status)
        query = select(column, func.count(model.id)).join(ContractorWorksite, model.association_id == ContractorWorksite.id).where(
            model.org_id == org, ContractorWorksite.org_id == org, ContractorWorksite.worksite_id.in_(site_ids))
        title, note = (("Semanas de asistencia registradas por estado de revisión", "No equivale a días asistidos ni personas.")
                       if module == "attendance" else
                       ("Registros de cotizaciones por estado de revisión", "No acredita pago efectivo ni cumplimiento previsional."))
    if period:
        query = query.where(model.period == period)
    data = dict(db.execute(query.group_by(column)).all())
    details = ", ".join(f"{status}: {count}" for status, count in sorted(data.items())) or "sin registros"
    return f"{title} para {label} ({period or 'todos los períodos'}): {details}. {note}", module
