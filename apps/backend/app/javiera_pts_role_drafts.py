"""Propuestas de matriz PTS de 17 apartados. No reemplaza los 53 PTS nativos.
No autoriza actividad, exposición, equipo, aptitud ni condición de obra.
"""
from .javiera_irl_role_drafts import BASIS, ROLE_ROWS, role_key
from .javiera_role_scope_drafts import ROLE_SCOPE

REVISION = "PTS-MATRIZ-DRAFT-01"
PPE = {
"ALBANIL":"Protección de ojos frente a salpicaduras o fragmentos; guantes compatibles con mezcla alcalina y manipulación de unidades; protección auditiva y respiratoria según evaluación de corte y mezcla.",
"ALFOMBRERO":"Protección anticorte compatible con cuchillo y manejo de hojas; rodilleras según evaluación; guantes, ojos y protección respiratoria según adhesivo y ventilación.",
"ALUMINERO":"Protección anticorte apropiada para vidrio y perfiles; ojos y audición según mecanizado; protección contra caídas según el acceso y el plan.",
"CAMARERO":"Protección frente a salpicaduras y contacto biológico o químico según evaluación; sistema de recuperación si el permiso de ingreso lo exige. No usar un respirador filtrante para atmósfera deficiente en oxígeno.",
"CARPINTERIA EN TERMINACIONES":"Protección ocular, auditiva y respiratoria según corte y polvo; guantes para manipular material sin riesgo de atrapamiento; protección compatible con adhesivo real.",
"CARPINTERO":"Protección ocular, auditiva y respiratoria según polvo y ruido. Guantes adecuados al traslado; evitar cerca de partes giratorias cuando puedan atraparse; protección contra caídas según tarea.",
"CERAMISTA":"Protección ocular frente a corte y mezcla, guantes compatibles con material y producto, protección respiratoria según sílice y auditiva según ruido; rodilleras según evaluación.",
"ELECTRICO":"Equipos y vestuario de protección eléctrica seleccionados para energía, tensión y arco evaluados por personal competente; protección de ojos y herramientas aisladas según tarea.",
"ENFIERRADOR":"Protección de manos compatible con manipulación de acero sin atrapamiento, ocular y auditiva según equipos; sistema contra caídas si persiste riesgo de borde.",
"ESTRUCTURERO METALICO":"Protección ocular y auditiva según mecanizado, guantes compatibles con metal, protección contra caídas cuando corresponda; protección de soldadura solo bajo procedimiento específico.",
"GASFITER":"Protección ocular y de manos según herramienta, producto químico, fluido o temperatura; protección biológica según saneamiento. No presumir cartuchos para atmósferas peligrosas o deficientes en oxígeno.",
"HOJALATERO":"Guantes anticorte para planchas cuando sean compatibles, protección ocular y auditiva de corte; sistema contra caídas según evaluación de cubierta.",
"IMPERMEABILIZADOR":"Protección ocular y guantes compatibles con HDS real, protección respiratoria según contaminantes y riesgo, protección térmica si el sistema autorizado usa calor y protección contra caídas según acceso.",
"INSTALADOR DE EIFS":"Protección ocular y de manos para paneles y mezcla, respiratoria según polvo y HDS, protección contra caídas cuando persista exposición en fachada.",
"INSTALADOR DE PANDERETAS / VIBRADOS":"Protección de cabeza, pies y manos según manipulación de placas; ocular al cortar, alta visibilidad frente a maniobras cuando corresponda.",
"MOLDAJERO":"Protección ocular y auditiva según mecanizado, de manos según paneles o producto real, protección contra caídas según borde y acceso.",
"MUEBLISTA":"Protección ocular/auditiva según mecanizado, respiratoria según polvo o adhesivo real, guantes compatibles con manipulación y sin atrapamiento.",
"NIVELADOR DE PISOS":"Guantes resistentes al producto de mezcla real, protección ocular por salpicaduras, respiratoria según polvo y HDS, rodilleras cuando la evaluación lo indique.",
"OPERARIO DE HORMIGON":"Protección ocular y facial frente a salpicaduras, calzado y guantes compatibles con mezcla húmeda, protección auditiva según equipo y exposición.",
"OPERARIO DE OBRA GRUESA":"Protección según cada tarea auxiliar autorizada: cabeza, pies, ojos, manos, audición, polvo o alcalinidad del hormigón y protección contra caídas residual.",
"OPERARIO DE URBANIZACION":"Alta visibilidad según tránsito, protección de cabeza, pies, manos, ojos, audición y respiratoria según maquinaria y polvo; protección UV según exposición.",
"PAISAJISTA":"Protección ocular y facial ante proyección de equipos, audición según ruido, guantes y calzado para herramientas y suelo; protección química solo según HDS real.",
"PINTOR":"Protección de ojos, piel y respiratoria según composición, aplicación y exposición evaluada, no un único cartucho para todo producto. Protección contra caídas según acceso.",
"SOLDADOR":"Careta y filtro adecuados al proceso, ropa y guantes compatibles con calor y chispas, protección respiratoria según humo/gases y evaluación, ocular para preparación.",
"TECHADOR":"Calzado antideslizante, protección ocular y guantes compatibles con láminas; casco y sistema contra caídas según evaluación, protección UV y meteorológica cuando corresponda."
}


def pts_proposal(cargo: str, existing: list[str] | None):
    key = role_key(cargo)
    if key not in ROLE_ROWS:
        return None
    name, profile, place, environment, housekeeping, tools = ROLE_SCOPE[key]
    rows = ROLE_ROWS[key]
    tasks = "\n".join(f"{i}. {r[0]}." for i, r in enumerate(rows, 1))
    risks = "\n".join(f"{i}. {r[0]} — Peligro: {r[1]}. Riesgo: {r[2]}." for i, r in enumerate(rows, 1))
    controls = "\n".join(f"{i}. {r[0]} — {r[3]}" for i, r in enumerate(rows, 1))
    sub = "\n".join(f"• {r[0]}" for r in rows)
    glossary = ("MIPER/IPER: matriz de identificación de peligros y evaluación de riesgos.\n"
                "HDS: hoja de datos de seguridad del producto efectivamente usado.\n"
                "EPP: elemento de protección personal para riesgo residual.\n"
                "Liberación: comprobación y autorización de la persona competente antes de iniciar o reanudar.")
    # Los 22 glosarios específicos actuales son útiles. Las tres versiones
    # históricas extensas incluyen errores o información médico-editorial.
    if existing and len(existing) == 17 and key not in {"ALBANIL", "GASFITER", "PINTOR"}:
        glossary = existing[16].strip() + "\n\n" + glossary
    return {"revision": REVISION, "status": "draft_requires_site_validation", "role": key,
            "basis": list(BASIS), "requirements": ["Validar secuencia, actividades y controles en la faena.",
                                                    "Conservar los PTS por actividad y sus requisitos independientes.",
                                                    "No aprobar sin HDS reales y evaluación aplicable."],
            "sections": [
                f"Establecer requisitos de trabajo seguro para las labores de {name.lower()} efectivamente asignadas, mediante la identificación de peligros, controles en la fuente, verificación y respuesta ante emergencias.",
                "Empleador: proporcionar recursos y verificar implementación de controles. Supervisión: delimitar alcance, coordinar interferencias, inspeccionar y autorizar inicio/reanudación. Trabajador: revisar equipos y aplicar el método autorizado, interrumpir ante peligro grave o inminente. Prevención: asesorar y verificar la evaluación aplicable. Registrar la instrucción antes de iniciar.",
                profile, tasks, place, tools,
                "Seleccionar y comprobar EPP adecuado al riesgo residual, compatibilidad, talla y estado antes de usar; no sustituye protección colectiva. " + PPE[key],
                "Actividades del alcance que deben confirmarse antes de ejecutar:\n" + sub,
                risks,
                environment + " Evaluar interferencias, condiciones ambientales, exposición real, evacuación y cambios de frente.",
                "Antes de iniciar: confirmar alcance, MIPER, autorizaciones, estado de equipos y protecciones; no intervenir energía sin procedimiento.\n" + controls + "\nAl terminar: verificar cierre seguro de la actividad, retirar residuos y comunicar anomalías.",
                housekeeping + " Coordinar simultaneidad, accesos, segregación y condiciones meteorológicas del frente; detener si controles críticos faltan. Confirmar plan de emergencia, alarma, ruta, punto de encuentro y responsable; no improvisar rescate.",
                "Asignar labores según competencias y evaluación ocupacional cuando corresponda. Adaptar tareas y controles a las capacidades individuales; mantener confidencialidad, sin exclusiones automáticas por diagnósticos.",
                "Si existe caída a distinto nivel, evaluar y proteger primero accesos, bordes y aberturas. Usar sistema anticaídas compatible y rescate planificado cuando la evaluación lo exija. Suspender si no se controla la exposición.",
                "No presumir altura geográfica. Si la obra presenta exposición a hipobaria, evaluar condiciones, protocolo y vigilancia aplicables antes de iniciar.",
                "Verificar competencia, carga física, postura y condiciones de herramientas, condiciones ambientales y sustancias reales. No ejecutar tareas ajenas al alcance autorizado ni reanudar sin control comprobado.",
                glossary,
            ]}
