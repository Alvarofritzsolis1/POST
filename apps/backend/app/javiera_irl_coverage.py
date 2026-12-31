"""Crosswalk between IRL draft rows and the 53 native PTS activities.

Coverage is of the catalog, not a measured or approved site MIPER. Common
conditions are reviewed separately, not presented as foreign job duties.
"""
import re
import unicodedata

# One exposure per common row, conditional wherever the workfront can vary.
COMMON_REVIEW_ROWS = (
    ("Transitar por vías de trabajo", "Residuos, cables, desniveles o superficies resbaladizas", "Caída al mismo nivel", "Inspeccionar vías, mantener pasillos despejados, retirar derrames, resolver desniveles y verificar iluminación; corregir o aislar antes de circular."),
    ("Coincidir con equipos móviles si existe tránsito vehicular", "Vehículos, maquinaria y puntos ciegos", "Atropello o aplastamiento", "Verificar rutas segregadas, cruces y coordinación de maniobras; detener si se pierde separación o visibilidad. No ingresar a la zona de operación sin autorización."),
    ("Trabajar junto a otras partidas si hay simultaneidad", "Materiales o herramientas capaces de caer o proyectarse desde frentes vecinos", "Golpe por objeto", "Coordinar simultaneidad y proteger o segregar zonas superiores e inferiores; no permanecer bajo cargas ni liberar acceso hasta comprobar barreras."),
    ("Manipular cargas cuando la tarea lo requiera", "Peso, dimensiones, frecuencia, alcance y agarre de la carga", "Lesión musculoesquelética por esfuerzo", "Evitar manipulación innecesaria; evaluar el conjunto de factores y usar ayudas mecánicas o rediseñar el traslado. Verificar rutas y cumplimiento de límites legales aplicables; no usar faja como sustituto de controles."),
    ("Ejecutar labores con repetición, fuerza o posturas sostenidas", "Exigencia biomecánica y recuperación insuficiente", "Trastorno musculoesquelético relacionado con el trabajo", "Evaluar exposición según el protocolo aplicable, adaptar altura, herramientas y método, alternar tareas y comprobar recuperación y eficacia de las medidas."),
    ("Organizar jornada y coordinación de trabajo", "Sobrecarga, conflictos de rol, escaso apoyo o exigencias incompatibles", "Daño a la salud mental por factores psicosociales", "Evaluar factores según protocolo aplicable, definir funciones y prioridades, organizar descansos y canales de apoyo; comunicar problemas sin represalias y verificar correcciones."),
    ("Interactuar con personas durante el trabajo", "Conductas de acoso, violencia o amenazas de terceros", "Daño físico o psicológico", "Informar protocolo de prevención y canales confidenciales de denuncia y apoyo; aplicar medidas organizacionales, protección inmediata y procedimientos del empleador, sin revictimización."),
    ("Permanecer en ambientes térmicamente exigentes cuando exista exposición", "Calor o frío ambiental, esfuerzo, viento o humedad", "Estrés térmico", "Evaluar condiciones y carga de trabajo, ajustar horarios, recuperación, refugio y vestuario, facilitar hidratación y vigilar síntomas; detener y activar atención ante signos de alarma."),
    ("Evacuar ante incendio u otra emergencia de la faena", "Humo, fuego, pérdida de visibilidad o ruta obstructiva", "Quemaduras, intoxicación o lesión durante evacuación", "Confirmar alarma, vías, punto de encuentro y responsables; mantener rutas libres, dar aviso y evacuar según plan. No combatir ni rescatar sin entrenamiento, medios y autorización."),
    ("Protegerse y evacuar ante sismo según plan", "Movimiento sísmico, caída de elementos y daño estructural", "Golpe, atrapamiento o lesión durante evacuación", "Conocer zonas seguras y procedimiento de la obra; alejarse de elementos inestables cuando sea seguro, seguir instrucciones del plan y no reingresar sin autorización."),
)

# Explicit indices refer only to the fixed role-specific rows (base + details).
# The final role-specific gap row is assigned explicitly below; UV and common conditions are checked separately.
ACTIVITY_ROW_LINKS = {
    "ALBANIL": ((1,2,3,6,7),(4,5,7)),
    "ALFOMBRERO": ((1,2),(3,4,5,6,7)),
    "ALUMINERO": ((1,2),(1,3,4,5,6,7)),
    "CAMARERO": ((1,2,4,5,6),(1,3,6,7)),
    "CARPINTERIA EN TERMINACIONES": ((1,2,5,7),(3,4,5,6)),
    "CARPINTERO": ((1,2,6,7,8),(1,3,4,5,6),(1,2,3,4,5,6,9)),
    "CERAMISTA": ((1,2,3,6),(3,4,5,7)),
    "ELECTRICO": ((1,2,3,6,7),(1,4,5,6)),
    "ENFIERRADOR": ((1,2,3,7),(1,4,5,6)),
    "ESTRUCTURERO METALICO": ((1,2,3,6),(3,4,5,6,7)),
    "GASFITER": ((1,2,3,4,6,7),(1,5,6)),
    "HOJALATERO": ((1,2,6),(1,3,4,5,6,7)),
    "IMPERMEABILIZADOR": ((1,2,6),(2,3,4,5,7)),
    "INSTALADOR DE EIFS": ((1,2,3,6,7),(1,3,4,5,6)),
    "INSTALADOR DE PANDERETAS / VIBRADOS": ((1,2,3,7),(3,4,5,6)),
    "MOLDAJERO": ((1,2,4),(2,3,6),(1,5,7)),
    "MUEBLISTA": ((1,2,7),(3,4,5,6)),
    "NIVELADOR DE PISOS": ((1,2),(2,3,4,5,6,7)),
    "OPERARIO DE HORMIGON": ((1,2,6),(2,3,4,5,7)),
    "OPERARIO DE OBRA GRUESA": ((1,2,3,6),(4,5,7)),
    "OPERARIO DE URBANIZACION": ((1,2,6),(2,3,6),(1,4,5,7)),
    "PAISAJISTA": ((1,2,3),(2,4,5,6,7)),
    "PINTOR": ((1,2,3,6),(3,4,5,7)),
    "SOLDADOR": ((1,2,4),(1,2,3,4,5,6,7)),
    "TECHADOR": ((1,2,6,7),(1,3,4,5,6,7)),
}

# PTS positions to which the final, exposure-specific role row applies.
GAP_ACTIVITY_POSITIONS = {
    "ALBANIL": (0,), "ALFOMBRERO": (1,), "ALUMINERO": (1,), "CAMARERO": (0,1),
    "CARPINTERIA EN TERMINACIONES": (1,), "CARPINTERO": (0,2), "CERAMISTA": (0,),
    "ELECTRICO": (1,), "ENFIERRADOR": (0,), "ESTRUCTURERO METALICO": (1,),
    "GASFITER": (1,), "HOJALATERO": (0,1), "IMPERMEABILIZADOR": (1,),
    "INSTALADOR DE EIFS": (0,1), "INSTALADOR DE PANDERETAS / VIBRADOS": (0,1),
    "MOLDAJERO": (0,2), "MUEBLISTA": (0,1), "NIVELADOR DE PISOS": (0,1),
    "OPERARIO DE HORMIGON": (1,), "OPERARIO DE OBRA GRUESA": (0,1),
    "OPERARIO DE URBANIZACION": (2,), "PAISAJISTA": (0,1), "PINTOR": (1,),
    "SOLDADOR": (1,), "TECHADOR": (0,1),
}


def activity_coverage(role, base_rows):
    from .javiera_pts_role_drafts import ACTIVITY_NAMES
    names = ACTIVITY_NAMES[role]
    links = tuple(indices + ((len(base_rows),) if position in GAP_ACTIVITY_POSITIONS[role] else ())
                  for position, indices in enumerate(ACTIVITY_ROW_LINKS[role]))
    if len(names) != len(links) or {i for indices in links for i in indices} != set(range(1, len(base_rows)+1)):
        raise ValueError(f"IRL/PTS crosswalk incompleto: {role}")
    return [{"activity": name, "tasks": [base_rows[i-1][0] for i in indices]}
            for name, indices in zip(names, links)]


def _task_key(value):
    normalized = unicodedata.normalize("NFD", str(value or "").casefold())
    normalized = re.sub(r"\s+", " ", "".join(c for c in normalized if unicodedata.category(c) != "Mn")).strip()
    return re.sub(r"^fila\s+\d+\s*[·:-]\s*", "", normalized)


def missing_coverage_tasks(required_tasks, rows):
    present = {_task_key(row[0]) for row in rows if len(row) == 4 and all(str(v or "").strip() for v in row)}
    return [task for task in required_tasks if _task_key(task) not in present]
