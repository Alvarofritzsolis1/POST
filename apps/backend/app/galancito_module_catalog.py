"""Release-scoped inventory of the 16 navigation sections in App.tsx.
Informational only: never grants access to data or actions.
"""
import re
from .galancito_triage import plain

MODULES = (
    ("home", "Inicio", "Indicadores y resumen operativo", ("inicio", "tablero", "dashboard")),
    ("network", "Red de Obras", "Necesidades, candidatos, seguimiento y publicaciones", ("red de obras", "necesidades", "postulantes", "facebook", "messenger")),
    ("javiera", "Proyecto JAVIERA", "Automatización documental y sus reglas", ("javiera",)),
    ("contractors", "Contratistas", "Fichas y asociaciones de contratistas a obras", ("contratistas", "contratista")),
    ("workers", "Trabajadores", "Fichas y asignaciones laborales", ("trabajadores", "trabajador")),
    ("contract_alerts", "Alertas contractuales", "Revisión de alertas contractuales", ("alertas contractuales", "vencimiento de contratos")),
    ("attendance", "Control de asistencia", "Consulta y control de asistencia", ("asistencia",)),
    ("ine", "INE · Contratistas activos", "Control mensual de contratistas activos", ("ine",)),
    ("evaluations", "Evaluación administrativa", "Seguimiento de evaluaciones administrativas", ("evaluacion administrativa",)),
    ("documents", "Control documental", "Revisión de documentación y estados", ("control documental", "documentacion", "documentos")),
    ("contributions", "Cotizaciones y pagos", "Revisión de cotizaciones y pagos registrados", ("cotizaciones", "pagos")),
    ("imports", "Importación masiva", "Importación de registros mediante archivos", ("importacion", "importar")),
    ("administration", "Gestión administrativa", "Gestión de procesos administrativos", ("gestion administrativa",)),
    ("reports", "Informes", "Consulta de informes", ("informes", "reportes")),
    ("settings", "Configuración", "Ajustes de la plataforma", ("configuracion", "ajustes")),
    ("ai_admin", "Inteligencia artificial", "Administración de herramientas de IA y práctica", ("inteligencia artificial", "galancito", "max power")),
)

def accessible_modules(role):
    if role == "admin":
        return MODULES
    if role == "resident":
        return tuple(row for row in MODULES if row[0] == "network")
    return ()

def module_context(role, message="", *, max_chars=820):
    query = plain(message)
    def score(row):
        return sum(bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", query)) for term in row[3])
    ranked = sorted(accessible_modules(role), key=score, reverse=True)
    lines = []
    for row in ranked:
        _, label, purpose, _ = row
        item = label + (": " + purpose if score(row) else "")
        if len("; ".join([*lines, item])) <= max_chars:
            lines.append(item)
    return "; ".join(lines)

def module_guide(role, message):
    query = plain(message)
    if not re.search(r"\b(?:que modulos|cuales son los modulos|lista de modulos|para que sirve el modulo|que hace el modulo|donde encuentro el modulo)\b", query):
        return None
    allowed = accessible_modules(role)
    if not allowed:
        return "Este perfil no tiene acceso al asistente interno."
    if re.search(r"\b(?:que modulos|cuales son los modulos|lista de modulos)\b", query):
        return "Módulos de navegación de tu perfil: " + "; ".join(row[1] for row in allowed) + ". Las consultas de datos tienen permisos adicionales."
    matches = [row for row in MODULES if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", query) for term in row[3])]
    if len(matches) != 1:
        return "Indica el nombre de un módulo para explicarte su función."
    row = matches[0]
    if row not in allowed:
        return "Ese apartado no está disponible para tu perfil."
    return row[1] + ": " + row[2] + ". Es orientación de navegación, no consulta de registros ni autorización para modificarlos."
