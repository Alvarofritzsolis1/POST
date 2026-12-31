"""Activity-specific references. The checked-in role profiles remain unchanged.

Each activity has a separately authored method and activity-specific conditions. These
are technical proposals for a contractor, never evidence of controls in place.
"""
from .javiera_pts_methods import METHODS, CONDITIONS
from .javiera_pts_release_checks import CHECKS
from .javiera_role_identity import role_key
from copy import deepcopy

# Zero-based indexes of applicable stages in the established four-stage profile.
ACTIVITIES = {
    "ALBANIL": (("Preparación y corte de materiales", (0, 1)), ("Levante y terminación de paños", (0, 2, 3))),
    "GASFITER": (("Instalación y unión de tuberías", (0, 1, 2)), ("Pruebas y reposición de servicio sanitario", (3,))),
    "PINTOR": (("Preparación de superficies y productos", (0, 1)), ("Aplicación de pintura y terminación", (0, 2, 3))),
    "CARPINTERO": (("Corte y mecanizado de madera", (0, 1, 3)), ("Armado y fijación de carpintería", (0, 2, 3))),
    "ENFIERRADOR": (("Descarga, corte y doblado de acero", (0, 1)), ("Armado y amarre de armaduras", (0, 2, 3))),
    "TECHADOR": (("Izaje y acopio de cubierta", (0, 1)), ("Instalación de cubierta y remates", (0, 2, 3))),
    "CERAMISTA": (("Preparación de superficie y corte de cerámica", (0, 1)), ("Colocación, fragüe y entrega", (0, 2, 3))),
    "OPERARIO DE HORMIGON": (("Recepción, conducción y descarga de hormigón", (0, 1)), ("Vaciado, vibrado y terminación", (0, 2, 3))),
    "MOLDAJERO": (("Preparación y montaje de moldajes", (0, 1)), ("Inspección previa al hormigonado", (0, 2)), ("Desmolde y desapuntalamiento", (0, 3))),
    "ALUMINERO": (("Mecanizado de perfiles y preparación de vanos", (0, 1)), ("Instalación de ventanas y manipulación de vidrio", (1, 2, 3))),
    "OPERARIO DE URBANIZACION": (("Excavación y preparación de terreno", (0, 1)), ("Instalación de cámaras y soleras", (0, 2)), ("Relleno y pavimentación", (0, 3))),
    "IMPERMEABILIZADOR": (("Preparación del soporte e insumos", (0, 1)), ("Aplicación de impermeabilización y entrega", (0, 2, 3))),
    "ESTRUCTURERO METALICO": (("Prearmado e izaje de estructura metálica", (0, 1)), ("Montaje, conexión y fijación definitiva", (0, 2, 3))),
    "NIVELADOR DE PISOS": (("Preparación de soporte y mezcla", (0, 1)), ("Vertido, afinado y liberación de piso", (0, 2, 3))),
    "ALFOMBRERO": (("Traslado y corte de revestimiento", (0, 1)), ("Colocación de alfombra y remates", (0, 2, 3))),
    "HOJALATERO": (("Corte y plegado de hojalatería", (0, 1)), ("Instalación y sellado de hojalatería", (0, 2, 3))),
    "ELECTRICO": (("Canalización y tendido eléctrico", (0, 1)), ("Conexión, pruebas y entrega eléctrica", (0, 2, 3))),
    "INSTALADOR DE EIFS": (("Preparación de fachada y componentes EIFS", (0, 1)), ("Instalación EIFS y revestimiento", (0, 2, 3))),
    "CAMARERO": (("Instalación e inspección exterior de cámaras", (0, 1, 3)), ("Evaluación previa de ingreso a cámara", (0, 2))),
    "INSTALADOR DE PANDERETAS / VIBRADOS": (("Excavación y posicionamiento de postes", (0, 1)), ("Instalación de placas y terminación", (0, 2, 3))),
    "CARPINTERIA EN TERMINACIONES": (("Replanteo y corte de terminaciones", (0, 1)), ("Instalación y ajuste de puertas, marcos y terminaciones", (0, 2, 3))),
    "MUEBLISTA": (("Acopio, ajuste y preparación de muebles", (0, 1)), ("Instalación, anclaje y entrega de muebles", (0, 2, 3))),
    "PAISAJISTA": (("Preparación de suelo y riego", (0, 1)), ("Plantación y mantención de áreas verdes", (0, 2, 3))),
    "OPERARIO DE OBRA GRUESA": (("Acopio y apoyo de armado", (0, 1)), ("Apoyo en hormigonado y cierre del frente", (0, 2, 3))),
    "SOLDADOR": (("Preparación de equipos y piezas", (0, 1)), ("Soldadura y vigilancia posterior", (0, 2, 3))),
}
# These explicit variants do not assume that the system is present in every site.
SIP = "Instalación de paneles SIP"
EXTRA = {
    "CARPINTERO": {
        SIP: {
            "scope": "Instalación de paneles SIP en viviendas cuando el proyecto especifique este sistema. Excluye modificaciones estructurales no autorizadas, trabajos en altura sin protección y elevación sin método aprobado.",
            "prerequisites": "Confirmar planos de montaje, manual del sistema, peso y dimensiones, medios de traslado, estabilidad temporal, acceso y segregación. Verificar fijaciones, herramientas y control de polvo. No iniciar si falta un control crítico.",
            "stages": [
                ["Recepción y acopio de paneles", "Vuelco, atrapamiento, golpes y sobreesfuerzo.", "Almacenar según el fabricante en apoyo estable; delimitar la zona, emplear medios de manipulación adecuados y evitar maniobras bajo cargas.", "Supervisión verifica estabilidad, rutas y equipos de manipulación."],
                ["Presentación y estabilización", "Vuelco del panel, caída de altura y atrapamiento entre elementos.", "Aplicar el plano de montaje aprobado y estabilización temporal; mantener zona excluida y accesos protegidos. No retirar apoyos sin autorización técnica.", "Verificar fijaciones temporales y protección colectiva antes de liberar la maniobra."],
                ["Ajustes, fijación y cierre", "Cortes, polvo de madera, proyección y pérdida de estabilidad.", "Realizar ajustes autorizados con herramienta resguardada y captación de polvo; verificar uniones conforme al proyecto, retirar residuos sin dispersarlos.", "Responsable competente comprueba anclajes y estabilidad antes de entregar."],
            ],
            "resources": "Medios de manipulación aprobados, apoyos temporales, plataformas protegidas y herramientas con captación de polvo. Protección ocular, auditiva, de manos y respiratoria según evaluación; resguardar frente a caídas cuando corresponda.",
            "stop": "Detener si el elemento pierde estabilidad, faltan fijaciones o accesos protegidos, existen interferencias o cambian las condiciones previstas. No improvisar apuntalamientos ni reanudar sin evaluación competente.",
            "legal_basis": "Consultar el manual técnico del sistema de paneles especificado y los planos aprobados del proyecto. No modificar elementos estructurales sin autorización técnica.",
        }
    }
}

# Independent methods for the two audited steel activities. Do not reuse cutting
# equipment or machine instructions in the assembly-only procedure.
STEEL = {
    "Descarga, corte y doblado de acero": {
        "scope": "Recepción, acopio, corte y doblado de barras de acero en un área habilitada. No incluye armado de jaulas, montaje en altura ni maniobras de izaje sin procedimiento específico.",
        "prerequisites": "Confirmar área, planillas de acero, maquinaria autorizada y sus manuales, capacidad de acopios, método de descarga y coordinación de tránsito. Si hay izaje, aplicar su procedimiento específico.",
        "resources": "Calces y soportes estables, medios de traslado autorizados, cortadora y dobladora con resguardos, mandos y detención de emergencia. Casco, calzado de seguridad y protección ocular según evaluación; protección auditiva según exposición; guantes resistentes al corte para manipulación de barras, compatibles con el manual y nunca donde exista riesgo de arrastre.",
        "stop": "Detener ante carga inestable, personas dentro de la zona de maniobra, resguardo ausente, cable dañado, mando defectuoso o barra sin apoyo. No intervenir equipos energizados ni reanudar sin verificar la corrección.",
        "stages": [
            ["Preparación del área", "Atropello, tropiezo e interferencias.", "Delimitar accesos; verificar superficie firme, iluminación y espacio para el recorrido completo de las barras. Coordinar tránsito con la supervisión.", "Supervisión confirma segregación y rutas despejadas."],
            ["Recepción y descarga", "Aplastamiento, caída de carga, movimiento de paquetes.", "Verificar estabilidad antes de liberar sujeciones. Si se emplea izaje, utilizar personal, equipo y plan autorizados; mantener personas fuera de la trayectoria y bajo ninguna carga suspendida.", "Responsable de la maniobra confirma área excluida y estabilidad antes de liberar."],
            ["Almacenamiento seguro", "Rodadura, golpes y sobreesfuerzo.", "Depositar en soportes adecuados con calces y sin invadir accesos. Mantener extremos protegidos en zonas de tránsito. Utilizar ayudas mecánicas según peso, longitud y evaluación.", "Comprobar apoyos, estabilidad y pasillos."],
            ["Inspección de cortadora y dobladora", "Corte, atrapamiento, electricidad y amputación.", "Operador autorizado verifica manual, resguardos, mandos, parada y alimentación en condición segura. No operar con defectos; retirar de servicio y comunicar.", "Registrar inspección y autorización de equipos."],
            ["Corte", "Proyección de partículas, amputación, ruido y golpes.", "Aplicar el método del fabricante y usar el equipo apropiado al diámetro. Mantener manos fuera del punto de operación, barra apoyada y terceros fuera de la proyección. No retirar resguardos.", "Confirmar protección, apoyo y zona de exclusión durante la operación."],
            ["Doblado", "Atrapamiento, giro y golpe por barras.", "Aplicar límites del fabricante y apoyar la barra en toda la trayectoria prevista. Excluir a terceros del radio de movimiento. Ante atasco, detener y aislar energías según procedimiento autorizado.", "Comprobar zona de giro y estado del equipo antes de continuar."],
            ["Cierre y entrega", "Cortes en residuos, puesta en marcha inesperada y acopio inestable.", "Detener equipos mediante el método aprobado; retirar residuos sin exposición a partes móviles. Acopiar piezas elaboradas con estabilidad y avisar defectos.", "Supervisor registra anomalías y verifica acopios, equipos detenidos y área limpia."],
        ],
    },
    "Armado y amarre de armaduras": {
        "scope": "Presentación, armado, amarre, estabilización e inspección de armaduras en el frente habilitado. Excluye corte y doblado de acero, izaje y altura sin sus procedimientos específicos.",
        "prerequisites": "Verificar planos y secuencia de montaje, zonas de acopio y paso, apoyos y estabilidad temporal, protección de extremos y superficies de trabajo. Coordinar interferencias con moldajes y otras cuadrillas.",
        "resources": "Banco o apoyos estables, herramientas manuales de amarre, separadores, protecciones de extremos aptas para el riesgo de empalamiento y plataformas autorizadas. Casco, calzado, protección ocular y guantes adecuados contra cortes y punciones. Protección de caída según evaluación y procedimiento autorizado.",
        "stop": "Detener ante armadura sin estabilizar, extremo peligroso sin protección, apoyo o acceso intervenido, interferencia con izaje o riesgo de caída sin controlar. No liberar sujeciones sin autorización competente.",
        "stages": [
            ["Habilitación del frente", "Caídas, empalamiento, interferencias y golpes.", "Inspeccionar accesos y plataformas; proteger barras expuestas y delimitar área. Confirmar planos y apoyos previstos para cada armadura.", "Supervisión verifica protecciones y secuencia autorizada."],
            ["Presentación de barras", "Sobreesfuerzo, golpes, atrapamiento y punciones.", "Trasladar con método y ayudas acordes a peso y longitud; coordinar movimientos y mantener los apoyos estables. No usar barras como pasarela.", "Verificar acopio, rutas y apoyos."],
            ["Armado y estabilización", "Vuelco, aplastamiento y empalamiento.", "Aplicar planos y sistema de estabilidad temporal autorizado. No liberar medios de sujeción hasta verificar estabilidad. Si existe izaje, aplicar el procedimiento específico.", "Responsable competente comprueba estabilidad antes de liberar apoyos o aparejos."],
            ["Amarre", "Cortes, punciones, posturas forzadas y caída.", "Utilizar herramientas de amarre en buen estado; controlar extremos de alambre. Mantener acceso seguro y organizar la tarea para limitar posturas forzadas y movimientos repetitivos.", "Supervisión verifica estabilidad, acceso e integridad de herramientas."],
            ["Inspección y entrega", "Caídas, pérdida de estabilidad e interferencia con moldajes.", "Revisar protecciones, apoyos, separadores y acceso conforme al proyecto; coordinar liberación con la partida siguiente. No retirar apoyos ni transitar por zonas no autorizadas.", "Registrar liberación, anomalías y restricciones pendientes."],
        ],
    },
}
EXTRA.setdefault("ENFIERRADOR", {}).update(STEEL)

def activity_catalog():
    return {role: list(dict.fromkeys([name for name, _ in entries] + list(EXTRA.get(role, {}))))
            for role, entries in ACTIVITIES.items()}

def _with_release(role, name, profile):
    result = deepcopy(profile)
    check, stop, close = CHECKS[name]
    result["scope"] += " Etapas incluidas: " + "; ".join(stage[0] for stage in result["stages"]) + ". Las demás actividades del cargo requieren su propio procedimiento."
    result["prerequisites"] += " Control crítico a comprobar: " + check + "."
    result["stop"] += " Bloqueo específico: " + stop + "."
    result["stages"] = [list(stage) for stage in result["stages"]]
    result["stages"][0][3] += " Antes de liberar el frente: " + check + "."
    result["stages"][-1][3] += " Evidencia de cierre a registrar: " + close + "."
    return result


def activity_profile(role, activity):
    role = role_key(role)
    key = activity.strip().casefold()
    for name, variant in EXTRA.get(role, {}).items():
        if key == name.casefold():
            return _with_release(role, name, variant)
    for name, _ in ACTIVITIES.get(role, ()):
        if key == name.casefold():
            prerequisites, resources, stop = CONDITIONS[name]
            result = {
                "scope": f"{name}. Comprende únicamente las etapas indicadas. No habilita labores fuera de este alcance ni sustituye permisos o procedimientos complementarios.",
                "prerequisites": prerequisites + ". La supervisión verifica el frente, la evaluación de riesgos y las autorizaciones aplicables antes de iniciar.",
                "resources": resources + ". Seleccionar EPP conforme a los riesgos residuales, HDS y método de trabajo; verificar compatibilidad y estado antes del uso.",
                "stop": "Suspender ante: " + stop + ". Aislar cuando corresponda, informar a la supervisión y no reanudar hasta corregir y verificar las condiciones.",
                "stages": METHODS[name],
            }
            if role == "MOLDAJERO":
                result["legal_basis"] = ("Para moldajes de aluminio verificar el sistema exacto, los planos, el manual del fabricante y los criterios de liberación aprobados. No presumir un sistema comercial determinado.")
            return _with_release(role, name, result)
    return None

