"""Build the documented BNE v2 payload before reserving a real send."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("America/Santiago")
LOCAL_FIELDS = {"version", "confirmed", "salary_clp", "weekly_hours",
                "draft_revision", "catalog_environment", "search_kind"}

def build_offer_payload(body, company_id, now=None):
    now = (now or datetime.now(ZONE)).astimezone(ZONE)
    start_date = body.fechaInicioPublicacion
    incorporation_date = body.fechaIncorporacion
    if start_date < now.date() or incorporation_date < start_date:
        raise ValueError("Revisa las fechas de publicación e incorporación.")
    start = datetime.combine(start_date, time(9), ZONE)
    if start_date == now.date():
        # Keep the confirmed calendar date; never send an already elapsed timestamp.
        start = max(start, now.replace(second=0, microsecond=0) + timedelta(minutes=2))
        if start.date() != start_date:
            raise ValueError("Ya no hay margen para publicar hoy. Selecciona la fecha siguiente.")
    incorporation = (start if incorporation_date == start_date else
                     datetime.combine(incorporation_date, time(9), ZONE))
    payload = body.model_dump(mode="json", exclude=LOCAL_FIELDS)
    payload["fechaInicioPublicacion"] = start.isoformat()
    payload["fechaIncorporacion"] = incorporation.isoformat()
    payload["tituloOferta"] = body.tituloOferta.strip()
    payload["descripcionOferta"] = body.descripcionOferta.strip() + (
        f"\nJornada ordinaria: {body.weekly_hours} horas semanales. "
        f"Remuneración bruta mensual: ${body.salary_clp} CLP.")
    if len(payload["descripcionOferta"]) > 2000:
        raise ValueError("La descripción final supera los 2000 caracteres de BNE.")
    payload.update(idEmpresario=company_id, practicaProfesional=False,
                   numeroInvitaciones=min(100, body.numeroPuestos * 10),
                   mostrarSalario=True,
                   idsTurnosTrabajo=[], titulaciones=[], idiomas=[],
                   permisosConducir=[], certificadosUcs=[], gruposEmpleo=[],
                   capacitaciones=[], preguntas=[])
    return payload

def payload_metadata(payload):
    """Allowlisted technical facts only: never store advert text or credentials here."""
    return {key: payload[key] for key in (
        "fechaInicioPublicacion", "fechaIncorporacion", "numeroPuestos",
        "numeroInvitaciones", "practicaProfesional", "mostrarSalario"
    )} | {"titulo_length": len(payload["tituloOferta"]),
          "descripcion_length": len(payload["descripcionOferta"]),
          "schema": "v2-rc12"}
