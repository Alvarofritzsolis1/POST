"""Activity-specific references. The checked-in role profiles remain unchanged.

An activity uses only the relevant stages of the original role profile. These
are technical proposals for a contractor, never evidence of controls in place.
"""
from .javiera_pts_profiles import technical_profile
from .javiera_studio import studio_role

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
            "legal_basis": "Contexto constructivo: Galilea 40 años, https://www.galilea.cl/wp-content/uploads/2025/04/GALILEA-40-Digital-2.pdf. Las instrucciones y planos del fabricante del panel específico prevalecen para el montaje.",
        }
    }
}

def activity_catalog():
    return {role: [name for name, _ in entries] + list(EXTRA.get(role, {}))
            for role, entries in ACTIVITIES.items()}

def activity_profile(role, activity):
    role = studio_role(role)
    key = activity.strip().casefold()
    for name, variant in EXTRA.get(role, {}).items():
        if key == name.casefold():
            return variant
    base = technical_profile(role)
    if not base:
        return None
    for name, stages in ACTIVITIES.get(role, ()):
        if key == name.casefold():
            result = dict(base, scope=f"Actividad específica: {name}. Incluye las etapas descritas; excluye las demás operaciones del oficio salvo evaluación y procedimiento aplicable.",
                          stages=[base["stages"][i] for i in stages])
            if role == "MOLDAJERO":
                result["legal_basis"] = ("Contexto habitacional: Galilea 40 años, https://www.galilea.cl/wp-content/uploads/2025/04/GALILEA-40-Digital-2.pdf. "
                    "Para moldajes de aluminio verificar sistema exacto, plano, manual y criterios de liberación aprobados; no asumir PERI UNO en toda obra.")
            return result
    return None
