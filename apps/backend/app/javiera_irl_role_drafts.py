"""Propuestas IRL por cargo, no MIPER aprobada ni permiso de trabajo.

Cada fila distingue actividad, fuente/condición peligrosa, evento o daño y
controles. Contrastar con las 53 actividades PTS, IPER de la faena, equipo
real y HDS. No se agregan tareas opcionales a modo de obligación; seleccionar
y adaptar solamente las efectivamente realizadas antes de aprobar.
"""
REVISION = "IRL-CARGO-DRAFT-01"
BASIS = (
    "DS 44 arts. 7, 9 y 15: https://www.bcn.cl/leychile/navegar?idNorma=1205298",
    "DS 594: https://www.bcn.cl/leychile/navegar?idNorma=167766",
    "DS 57: https://www.bcn.cl/leychile/navegar?idNorma=1155752",
    "Manejo manual de carga: https://www.dt.gob.cl/portal/1628/w3-article-99188.html",
    "ISP, uso de faja lumbar: https://www.ispch.cl/sites/default/files/NotaTecnicaFajaLumbar.pdf",
)

# Los textos son borradores de apoyo específicos, no verificaciones de una obra.
ROLE_ROWS = {
    "ALBANIL": (
        ("Replantear y acopiar bloques", "Bloques apilados inestables y carga física", "Golpes, aplastamiento y lesiones musculoesqueléticas", "Estibar en apoyo estable, separar circulación y usar ayudas mecánicas según la evaluación de carga."),
        ("Preparar mortero", "Polvo de cemento, mezcla alcalina y elementos móviles de mezcladora", "Inhalación, lesiones oculares, quemaduras cutáneas y atrapamiento", "Controlar polvo en origen y salpicaduras; verificar resguardos, desconectar para mantenimiento y consultar HDS del producto real."),
        ("Cortar unidades de albañilería", "Disco cortante, partículas y polvo de sílice respirable", "Cortes, lesiones oculares, hipoacusia y daño respiratorio", "Usar equipo apropiado con guarda y captación o corte húmedo compatible; proteger pieza y personas; seleccionar EPP según exposición."),
        ("Levantar muros y ejecutar estucos", "Paños sin estabilidad temporal, carga y plataformas elevadas", "Vuelco, aplastamiento, caída de altura y caída de objetos", "Verificar estabilidad y secuencia según diseño; proteger bordes, usar plataformas inspeccionadas y delimitar niveles inferiores."),
        ("Limpiar herramientas y frente", "Mortero fresco, residuos cortantes y superficies resbaladizas", "Contacto alcalino, heridas y caídas", "Retirar residuos sin levantar polvo, limpiar derrames y evitar contacto directo con mezcla; lavar según HDS.")
    ),
    "ALFOMBRERO": (
        ("Medir y trasladar rollos", "Rollos voluminosos, posturas forzadas y rutas estrechas", "Sobreesfuerzo, atrapamiento y tropiezo", "Organizar rutas y acopio y utilizar ayudas de traslado y apoyos según evaluación ergonómica."),
        ("Cortar alfombras y palmetas", "Cuchillas expuestas y soporte inestable", "Laceraciones de manos y piernas", "Cortar sobre base estable, con hoja apropiada y fuera de la trayectoria del cuerpo; retirar cuchillas a recipiente rígido."),
        ("Aplicar adhesivo", "Vapores y contacto con adhesivo efectivamente usado", "Irritación, intoxicación o incendio según producto", "Verificar HDS y ventilación, sustituir por opción menos peligrosa cuando proceda, controlar ignición y segregar el área."),
        ("Colocar y tensar revestimiento", "Trabajo prolongado a nivel de suelo y herramientas de tensión", "Dolor y lesión musculoesquelética, golpes y pellizcos", "Ajustar método, apoyos y postura; alternar etapas y usar herramientas y rodilleras según evaluación."),
        ("Realizar costuras y remates", "Superficies calientes si se usa plancha y restos de cuchillas", "Quemaduras y cortes", "Usar solo equipo de costura autorizado; mantener apoyo estable, desconectar antes de intervenir y dejar enfriar; retirar residuos.")
    ),
    "ALUMINERO": (
        ("Medir y verificar vanos", "Aberturas sin protección y base de montaje inestable", "Caída de altura y caída de objetos", "Revisar acceso, bordes y fijaciones; proteger aberturas y segregar área inferior."),
        ("Cortar y perforar perfiles", "Disco, viruta metálica, partes móviles y ruido", "Cortes, atrapamiento, lesiones oculares y auditivas", "Sujetar perfil y conservar resguardos; retirar energía para ajustes; controlar virutas y verificar exposición."),
        ("Transportar y posicionar vidrios", "Cantos afilados, paneles pesados y posible falla de agarre", "Laceraciones, aplastamiento y caída de vidrio", "Comprobar peso, estado y capacidad de ayudas de manipulación; asegurar estiba y restringir trayectorias de caída."),
        ("Fijar marcos y hojas", "Puntos de pinzamiento, anclajes deficientes y trabajo en fachada", "Atrapamiento, desprendimiento y caída", "Sostener piezas hasta fijación comprobada; usar medios de acceso y protección colectiva apropiados."),
        ("Sellar y probar funcionamiento", "Sellador, bordes y movimiento de hojas", "Contacto químico y lesiones de manos", "Consultar HDS real, ventilar y probar sin manos en zonas de cierre.")
    ),
    "CAMARERO": (
        ("Inspeccionar cámara y redes desde el exterior", "Aberturas, tránsito y servicios existentes", "Caída, atropello o contacto con redes", "Identificar servicios y proteger abertura; separar circulación y evaluar condiciones antes de ingresar."),
        ("Preparar excavación y soportes", "Suelo inestable, sobrecarga y agua", "Sepultamiento, atrapamiento o inundación", "No ingresar hasta que responsable competente verifique estabilidad, acceso, drenaje y protección perimetral."),
        ("Evaluar ingreso a cámara", "Atmósfera potencialmente deficiente en oxígeno, tóxica o inflamable", "Asfixia, intoxicación o explosión", "Evitar ingreso cuando pueda ejecutarse desde fuera; si procede, aplicar procedimiento autorizado de espacio confinado, medición, aislamiento, vigilancia y rescate; nunca rescate improvisado."),
        ("Conectar y mantener redes", "Aguas servidas, fluidos y elementos cortantes", "Infección, salpicaduras, heridas y exposición química", "Aislar aportes de fluidos; controlar contacto y salpicaduras, higiene y protección según evaluación y HDS real."),
        ("Cerrar y restituir superficie", "Tapa pesada, cargas suspendidas y abertura", "Aplastamiento, atrapamiento y caída", "Usar ayudas adecuadas; mantener barreras hasta cierre estable y comprobar estado final.")
    ),
    "CARPINTERIA EN TERMINACIONES": (
        ("Replantear vanos y acopiar molduras", "Piezas largas y hojas de puerta sin soporte", "Golpes, sobreesfuerzo y vuelco", "Usar apoyos estables y rutas libres; planificar ayuda para piezas pesadas."),
        ("Cortar y mecanizar terminaciones", "Sierras, formones y polvo de madera o placas", "Cortes, amputación, proyección y enfermedad respiratoria", "Fijar piezas y conservar resguardos; extracción localizada; no acercar manos o elementos susceptibles de atraparse a partes móviles."),
        ("Montar marcos y puertas", "Hoja sin fijar, puntos de pinzamiento y clavadora si se usa", "Atrapamiento, caída de hoja o heridas por fijación", "Apoyar hoja hasta cierre de fijaciones; revisar seguridad de herramienta, desconectar para ajustes y asegurar distancia de terceros."),
        ("Ajustar y sellar remates", "Polvo fino, adhesivo o sellador y postura prolongada", "Irritación, inhalación y lesión musculoesquelética", "Controlar polvo y ventilación según HDS; organizar apoyos y altura de trabajo."),
        ("Verificar extensiones y limpiar", "Conductores deteriorados, despuntes y fijaciones", "Descarga eléctrica, tropiezos y cortes", "Inspeccionar antes de uso, retirar equipos dañados y residuos; evitar barrido que disperse polvo.")
    ),
    "CARPINTERO": (
        ("Acopiar madera, paneles y fijaciones", "Apilamiento inestable, clavos y carga física", "Aplastamiento, punción y sobreesfuerzo", "Calzar acopios, retirar puntas y utilizar medios de traslado acordes con peso y dimensiones."),
        ("Cortar y mecanizar madera", "Discos, cuchillas, retroceso de piezas y polvo", "Amputación, golpe, lesiones oculares y daño respiratorio", "Verificar guardas, hoja y sujeción; usar métodos y ayudas del fabricante, extracción localizada y desconexión para cambios; evitar guantes junto a partes giratorias si existe atrapamiento."),
        ("Armar elementos y usar clavadora cuando corresponda", "Piezas inestables, línea de disparo y energía acumulada", "Golpes, atrapamientos y punciones", "Sujetar componentes, separar personas de la trayectoria y comprobar seguros; desconectar antes de intervención."),
        ("Montar componentes de madera o placas", "Elementos pesados, anclajes o soportes incompletos y bordes", "Vuelco, caída y aplastamiento", "Verificar diseño, medios de apoyo y estabilidad temporal; usar protección colectiva y no liberar piezas hasta fijación comprobada."),
        ("Aplicar adhesivos o sellantes autorizados", "Emisiones y contacto con productos identificados", "Irritación, intoxicación o incendio según HDS", "Confirmar HDS y ventilación; evitar fuentes de ignición cuando corresponda y seleccionar protección específica."),
        ("Inspeccionar EPP y extensiones", "Aislamiento deteriorado, cables en circulación y EPP defectuoso", "Contacto eléctrico, tropiezo y lesión no controlada", "Inspeccionar antes de cada uso, retirar elementos dañados, encauzar cables y recurrir a personal autorizado para reparación.")
    ),
    "CERAMISTA": (
        ("Acopiar y replantear palmetas", "Piezas pesadas, cantos y material en vías", "Aplastamiento, cortes, tropiezos y sobreesfuerzo", "Acopiar establemente y utilizar carros o apoyo según dimensiones; despejar tránsito."),
        ("Cortar cerámica o porcelanato", "Disco, fragmentos y sílice respirable", "Cortes, lesión ocular y daño respiratorio", "Preferir corte húmedo o extracción compatible validada; guardar resguardos, controlar exposición y evitar corte seco sin control."),
        ("Mezclar adhesivo y fragüe", "Polvo y mezclas irritantes o alcalinas, equipo eléctrico", "Irritación, quemaduras, atrapamiento y descarga", "Consultar HDS real, controlar emisiones, revisar equipo y aislar electricidad de humedad."),
        ("Colocar piezas y nivelar", "Postura arrodillada sostenida, bordes y mortero sobre piso", "Sobrecarga de rodillas y espalda, cortes o resbalones", "Organizar trabajo y apoyos, evitar posturas sostenidas y segregar superficies en ejecución."),
        ("Fraguar y entregar", "Contacto con producto y residuos cortopunzantes", "Irritación cutánea, heridas y caídas", "Aplicar HDS, retirar residuos en recipiente apropiado y liberar superficie solo cuando esté segura.")
    ),
    "ELECTRICO": (
        ("Identificar circuitos y autorizar intervención", "Fuentes eléctricas y energías no identificadas", "Energización imprevista, electrocución y arco", "Confirmar alcance y autorización; intervención por personal habilitado, aplicar consignación, verificar ausencia de tensión con instrumento comprobado."),
        ("Canalizar y perforar", "Servicios ocultos, perforadora, polvo y partículas", "Contacto con redes, lesión ocular, lesión respiratoria y ruido", "Verificar trazado y servicios antes de perforar; controlar polvo en origen, resguardos y cables."),
        ("Tender conductores y ajustar canalizaciones", "Tracción, aristas, carga y accesos elevados", "Cortes, sobreesfuerzo, caída de altura", "Organizar ayudas y soportes; asegurar accesos y protecciones colectivas según evaluación."),
        ("Conectar circuitos y tableros", "Partes activas cercanas, bloqueo insuficiente y conexiones defectuosas", "Choque eléctrico, quemadura por arco e incendio", "Mantener desenergizado conforme al procedimiento de energías peligrosas; delimitar partes próximas y no improvisar protecciones."),
        ("Verificar instalaciones y restituir servicio", "Energización controlada y posibles fallas", "Contacto eléctrico, arco o incendio", "Pruebas y restitución solo mediante responsable competente y plan autorizado; controlar acceso y registrar verificaciones.")
    ),
    "ENFIERRADOR": (
        ("Descargar y estibar acero", "Barras largas, rodamiento y cargas suspendidas", "Golpes, atrapamiento y aplastamiento", "Calzar acopios y segregar maniobras; usar medios de elevación adecuados y no ubicarse bajo cargas."),
        ("Cortar barras", "Cizalla, disco y extremos metálicos", "Amputación, proyección y laceraciones", "Verificar resguardos y dispositivos, sujetar barras y retirar energía para mantenimiento."),
        ("Doblar acero", "Partes móviles y barrido de barras", "Atrapamiento, golpe y aplastamiento", "Mantener manos y terceros fuera de movimiento y usar dobladora autorizada."),
        ("Armar y amarrar armaduras", "Puntas expuestas, alambre y postura sostenida", "Empalamiento, punciones y sobrecarga", "Proteger puntas con sistema eficaz según riesgo; establecer apoyos, accesos y medios de manipulación."),
        ("Posicionar armaduras y liberar frente", "Armadura inestable y borde de losa o excavación", "Caída, vuelco y atrapamiento", "Asegurar estabilidad y protección colectiva; coordinar maniobras y verificar antes de liberar.")
    ),
    "ESTRUCTURERO METALICO": (
        ("Revisar perfiles y secuencia de montaje", "Piezas pesadas, apoyos o diseño no verificados", "Vuelco y aplastamiento", "Verificar plan de montaje y estabilidad; mantener zona de exclusión."),
        ("Preparar uniones y mecanizar metal", "Herramientas de corte, virutas y puntos de atrapamiento", "Cortes, lesión ocular y atrapamiento", "Fijar pieza, conservar resguardos y desconectar para ajustes; controlar proyecciones y ruido."),
        ("Elevar y posicionar perfiles", "Carga suspendida, eslingas y elementos en movimiento", "Caída de carga, aplastamiento y golpes", "Aplicar plan de izaje autorizado, verificar accesorios y delimitar maniobra; ninguna persona bajo carga."),
        ("Fijar y alinear conexiones", "Uniones incompletas, bordes y puntos de pinzamiento", "Colapso, atrapamiento y caída de altura", "Mantener arriostramiento temporal y plataformas protegidas; verificar conexión y estabilidad antes de soltar."),
        ("Inspeccionar y liberar montaje", "Estabilidad incompleta y uniones pendientes", "Desprendimiento o colapso", "Liberar según aceptación técnica; si incluye soldadura, aplicar además el PTS específico de trabajo en caliente autorizado.")
    ),
    "GASFITER": (
        ("Identificar y aislar redes", "Fluidos, presión, redes activas y servicios ocultos", "Quemaduras, inundación, exposición o descarga", "Confirmar trazado, alcance y aislamiento; intervenciones de gas únicamente mediante personal habilitado según normativa aplicable."),
        ("Cortar y unir tuberías", "Cantos, herramientas, adhesivos o fuentes térmicas según material", "Cortes, quemaduras, inhalación o incendio", "Diferenciar unión de cobre y termofusión de plástico; aplicar método autorizado, HDS y control de ignición cuando proceda."),
        ("Instalar soportes y artefactos", "Piezas pesadas, soportes incompletos y zonas elevadas", "Sobreesfuerzo, atrapamiento y caída", "Usar ayudas y anclajes según diseño; proteger accesos y asegurar componentes antes de liberar."),
        ("Intervenir alcantarillado o cámaras si forma parte de la labor", "Aguas servidas, atmósfera potencialmente peligrosa y aberturas", "Infección, asfixia, intoxicación o caída", "Evitar ingreso si existe alternativa; para espacio confinado aplicar permiso, aislamiento, medición, vigía y rescate autorizados; ningún filtro suministra oxígeno."),
        ("Pruebas y reposición de servicio", "Presión de prueba, conexiones y posibles fugas", "Rotura, proyección, exposición a gas o inundación", "Ajustarse a plan autorizado y verificar equipos; delimitar el área, no ajustar bajo presión, registrar aceptación y coordinar reposición.")
    ),
    "HOJALATERO": (
        ("Medir y transportar planchas", "Cantos cortantes, piezas largas y viento", "Laceraciones, golpes y pérdida de control de la pieza", "Asegurar estiba, controlar ruta y usar apoyo adecuado; suspender si las condiciones impiden controlar la pieza."),
        ("Cortar y plegar", "Plegadoras, guillotinas y zonas de cizallamiento", "Atrapamiento, amputación y proyecciones", "Conservar resguardos, apoyar la pieza y mantener manos fuera de línea de corte; aislar energía para ajustes."),
        ("Instalar canaletas y tapajuntas", "Bordes de cubierta y soportes frágiles", "Caída de altura o a través de techumbre", "Verificar superficie resistente, acceso, protección colectiva y sistema anticaídas y rescate si procede."),
        ("Remachar, fijar y sellar", "Herramientas, piezas sin fijar y selladores realmente usados", "Lesión de manos, caída de material y contacto químico", "Sujetar componentes; delimitar área inferior y seguir HDS real."),
        ("Limpiar y entregar", "Retazos de chapa y materiales sueltos", "Cortes y caída de objetos", "Retirar retazos a contenedor seguro y comprobar fijaciones; si se usa calor, exigir procedimiento complementario antes de comenzar.")
    ),
    "IMPERMEABILIZADOR": (
        ("Identificar sistema y preparar soporte", "Superficie irregular, polvo y borde de losa", "Caídas, lesión respiratoria y golpes", "Verificar soporte y sistema indicado; controlar polvo y proteger bordes y accesos."),
        ("Preparar productos de impermeabilización", "Membranas, imprimantes o adhesivos según HDS real", "Contacto químico, inhalación e incendio según formulación", "Inventariar productos, revisar HDS y ventilación; priorizar opciones menos peligrosas compatibles."),
        ("Aplicar sistema sin llama si corresponde", "Superficie húmeda o adhesiva y productos líquidos", "Resbalón, irritación y exposición respiratoria", "Segregar superficie, controlar derrames y emisiones; seguir ficha técnica y HDS."),
        ("Aplicar sistema con calor solo si está autorizado", "Llama, superficie caliente, materiales combustibles y GLP si se usa", "Incendio, explosión y quemaduras", "Exigir procedimiento de trabajo en caliente, condiciones verificadas, control de combustibles y vigilancia; no iniciar sin autorización."),
        ("Probar y liberar impermeabilización", "Zona curando, bordes y residuos químicos", "Caída, contacto químico o resbalón", "Mantener restricciones hasta liberación técnica y retirar residuos conforme a HDS.")
    ),
    "INSTALADOR DE EIFS": (
        ("Comprobar fachada y medios de acceso", "Plataforma elevada, huecos y viento", "Caída de altura y caída de objetos", "Verificar andamios y accesos, barandas y protección inferior; detener ante condición meteorológica incompatible."),
        ("Manipular y cortar paneles", "Piezas livianas, herramienta de corte y EPS si el sistema lo utiliza", "Cortes, proyección, dispersión o ignición si existe fuente térmica", "Asegurar paneles y capturar residuos; usar método autorizado, separar ignición de materiales combustibles."),
        ("Mezclar y aplicar adhesivo", "Polvo de mortero, mezcla irritante y equipo eléctrico", "Lesión respiratoria, contacto cutáneo y descarga", "Controlar polvo y ventilación; usar HDS del material real, inspeccionar equipo y controlar humedad."),
        ("Fijar y revestir paneles en fachada", "Elementos aún sin fijación, recipientes y borde", "Caída de objetos, desprendimiento y caída de altura", "Respetar secuencia del fabricante y proyecto; estabilizar piezas y herramientas, segregar nivel inferior."),
        ("Terminar y retirar residuos", "Polvo, restos volátiles y superficies en curado", "Irritación, tropiezos y caída de material", "Recoger residuos sin dispersión y mantener medios de acceso y protecciones hasta liberar.")
    ),
    "INSTALADOR DE PANDERETAS / VIBRADOS": (
        ("Replantear y localizar servicios", "Redes enterradas y tránsito exterior", "Contacto con servicios, golpe o atropello", "Identificar servicios y delimitar área antes de excavar; separar vehículos."),
        ("Excavar bases y preparar fundaciones", "Suelo inestable, hoyos y herramientas", "Caída, sepultamiento y golpes", "Verificar estabilidad y barreras; no ingresar a excavación sin protección evaluada."),
        ("Posicionar postes", "Piezas prefabricadas pesadas y apoyos provisionales", "Vuelco, aplastamiento y atrapamiento", "Comprobar peso, apoyo y medios de manipulación; mantener sujeción temporal."),
        ("Elevar y colocar placas", "Carga suspendida, huecos y puntos de contacto", "Aplastamiento, caída de carga y pinzamiento", "Usar equipo de izaje apto y señalización; excluir personas de trayectoria y no guiar con manos en puntos de cierre."),
        ("Alinear y estabilizar cierres", "Paños sin fijación definitiva", "Vuelco o desprendimiento", "Mantener apuntalamiento y comprobar estabilidad según diseño antes de liberar; no dejar paños inestables.")
    ),
    "MOLDAJERO": (
        ("Recibir y acopiar paneles y puntales", "Piezas voluminosas, clavos y estiba inestable", "Golpes, punciones y aplastamiento", "Acopiar y calzar apropiadamente; planificar traslado con ayudas."),
        ("Montar moldajes y apuntalamientos", "Estructura provisional, uniones y borde sin protección", "Desplome, atrapamiento y caída", "Aplicar diseño y secuencia autorizados; instalar apoyos, arriostramientos y protecciones colectivas antes de cargar."),
        ("Inspeccionar previo a hormigonado", "Conectores, apuntalamientos o soportes deficientes", "Colapso y aplastamiento durante el vaciado", "Verificar capacidad, estabilidad y revisión del responsable competente; no liberar si falta un componente requerido."),
        ("Aplicar desmoldante si se utiliza", "Producto identificado y derrames", "Contacto químico, irritación y resbalones", "Revisar HDS real y aplicar método autorizado; controlar derrames y proteger piel y ojos según evaluación."),
        ("Descimbrar y retirar paneles", "Retiro prematuro, energía gravitatoria y piezas pesadas", "Colapso, atrapamiento y golpe", "No retirar apoyos sin autorización técnica; seguir secuencia aprobada y medios de sujeción, segregar nivel inferior.")
    ),
    "MUEBLISTA": (
        ("Recibir y mover módulos", "Muebles voluminosos y estiba sin estabilidad", "Vuelco, sobreesfuerzo y atrapamiento", "Mantener apoyos y rutas; usar ayudas de elevación acorde al peso y geometría."),
        ("Cortar o ajustar tableros", "Discos, cantos, polvo de MDF o madera", "Cortes, proyección y daño respiratorio", "Sujetar piezas y conservar guardas; controlar polvo con extracción, desconectar antes de ajustes."),
        ("Verificar muro y perforar anclajes", "Servicios ocultos y soporte no acreditado", "Contacto eléctrico, desprendimiento y lesión ocular", "Identificar redes y verificar capacidad de soporte y especificación de anclaje antes de taladrar."),
        ("Elevar y fijar módulos", "Carga sobre cabeza, módulo sin soporte y pinzamientos", "Aplastamiento y atrapamiento", "Usar apoyo de montaje y no liberar hasta fijación verificada; delimitar zona debajo."),
        ("Ajustar herrajes y aplicar sellantes si procede", "Puntos móviles y sustancias reales", "Pellizcos, irritación o contacto químico", "Probar apertura controladamente y seguir HDS de sellante; retirar embalajes y residuos.")
    ),
    "NIVELADOR DE PISOS": (
        ("Preparar y desbastar soporte", "Polvo respirable, disco y desniveles", "Lesión respiratoria, ocular, cortes y caídas", "Utilizar extracción o método compatible, proteger equipos y mantener apoyo seguro."),
        ("Dosificar y mezclar nivelante", "Sacos, polvo, mezcla irritante y mezclador", "Sobreesfuerzo, irritación, quemadura o atrapamiento", "Organizar ayudas de carga y control de polvo; verificar HDS real y resguardos."),
        ("Verter y distribuir material", "Piso resbaladizo y postura a nivel del suelo", "Caída, sobrecarga y contacto cutáneo", "Segregar tránsito, usar apoyos y método ergonómico; prevenir contacto prolongado."),
        ("Afino y curado", "Producto fresco, herramientas y cables en humedad", "Resbalón, descarga o irritación", "Revisar protección eléctrica, restringir ingreso y aplicar HDS del sistema real, incluidos epóxicos solo si se usan."),
        ("Limpiar y entregar superficie", "Restos de producto y acceso prematuro", "Contacto químico o caída", "Recoger residuos y liberar recinto al verificar estado y curado.")
    ),
    "OPERARIO DE HORMIGON": (
        ("Coordinar recepción y maniobras de camión", "Vehículos, puntos ciegos y rutas de descarga", "Atropello, colisión y aplastamiento", "Separar rutas, coordinar señalero y mantener zona de exclusión."),
        ("Revisar bombeo y líneas de descarga", "Mangueras presurizadas, acoples y obstrucciones", "Golpe por movimiento brusco, proyección o rotura", "Verificar equipo y uniones según procedimiento de bombeo; excluir trayectoria y no intervenir componentes presurizados."),
        ("Verter hormigón", "Moldaje no liberado, mezcla alcalina y borde de losa", "Colapso, caída y quemadura química", "Confirmar aceptación técnica y accesos protegidos; evitar contacto con mezcla y aplicar HDS real."),
        ("Vibrar y reglear", "Equipo vibratorio, ruido y humedad cercana a electricidad", "Lesión por vibración, hipoacusia, descarga y sobreesfuerzo", "Inspeccionar equipo, controlar duración y exposición, verificar protección eléctrica y facilidad de acceso; seleccionar EPP residual."),
        ("Limpiar y cerrar bombeo", "Presión residual, agua de lavado y cemento fresco", "Proyección, lesión ocular y contacto alcalino", "Aplicar procedimiento de descarga de energía autorizado; controlar residuos y prevenir contacto con mezcla.")
    ),
    "OPERARIO DE OBRA GRUESA": (
        ("Acopiar materiales y coordinar frentes", "Piezas pesadas, tránsito y acopios inestables", "Golpes, aplastamiento y atropello", "Segregar tránsito y estabilizar acopios; planificar ayudas de carga."),
        ("Preparar bases y apoyar excavaciones", "Suelo inestable, aberturas y servicios enterrados", "Sepultamiento, caída o contacto con redes", "Verificar trazado y protección de bordes; no ingresar sin evaluación y autorización."),
        ("Apoyar armado y moldaje según alcance", "Puntas, paneles y apoyos temporales", "Empalamiento, atrapamiento y colapso", "Proteger puntas y mantener apoyos; coordinar con enfierradores y moldajeros, no modificar estructuras provisionales sin autorización."),
        ("Apoyar hormigonado", "Hormigón fresco, equipo móvil y borde", "Quemadura, atropello, caída o aplastamiento", "Verificar liberación del frente, segregar maniobras y seguir procedimiento de hormigonado y HDS aplicable."),
        ("Ordenar y liberar frente", "Sobras cortopunzantes, polvo y elementos aún inestables", "Cortes, exposición respiratoria y golpes", "Retirar residuos sin dispersión; conservar restricciones hasta aceptación del responsable.")
    ),
    "OPERARIO DE URBANIZACION": (
        ("Localizar redes y demarcar zona", "Servicios enterrados y tránsito vial o maquinaria", "Contacto con energía, fuga, atropello", "Verificar trazado con responsable; segregar circulación de vehículos y peatones."),
        ("Excavar y estabilizar zanjas", "Taludes, sobrecargas, agua y aberturas", "Sepultamiento, caída e inundación", "Aplicar estabilidad evaluada y barreras; mantener cargas lejos de bordes según diseño; controlar acceso."),
        ("Instalar cámaras, ductos y soleras", "Piezas pesadas, zanjas y cargas suspendidas", "Aplastamiento, atrapamiento y caída", "Usar medios de manipulación, evitar ingreso bajo carga y mantener protección de excavación."),
        ("Rellenar y compactar", "Compactadores, equipos en movimiento y ruido", "Atrapamiento, atropello, vibración y daño auditivo", "Restringir maniobras, inspeccionar equipo y evaluar exposición a ruido y vibración."),
        ("Cortar y pavimentar", "Polvo de pavimento, herramientas y mezcla si se usa", "Lesión respiratoria, contacto químico, corte y golpe", "Controlar polvo en origen y resguardos; consultar HDS real de materiales y asegurar tránsito.")
    ),
    "PAISAJISTA": (
        ("Inspeccionar terreno y localizar riego", "Terreno irregular, servicios enterrados y tránsito", "Caída, golpe o contacto con redes", "Reconocer terreno, proteger zanjas y localizar instalaciones antes de cavar."),
        ("Mover sustratos y plantar", "Cargas, herramientas punzantes, espinas y organismos", "Sobreesfuerzo, punciones e irritación o lesión biológica", "Organizar ayudas y apoyos; utilizar herramientas y protección adecuada, higiene y control de exposiciones."),
        ("Instalar riego", "Zanjas superficiales, herramientas de corte y mangueras", "Tropiezos, cortes y sobrecarga", "Delimitar excavaciones, mantener mangueras ordenadas y controlar prueba del sistema."),
        ("Podar y desbrozar si integra el alcance", "Hojas cortantes, partes rotatorias, piedras y ruido", "Cortes, proyección a terceros y daño auditivo", "Inspeccionar guardas y zona, retirar objetos, mantener exclusión y detener para intervenir herramienta."),
        ("Usar equipos motorizados o agroquímicos solo cuando se autoricen", "Combustible, lubricante o producto fitosanitario realmente empleado", "Incendio, exposición química o intoxicación", "Identificar producto y HDS, limitar uso a personal autorizado y controlar ignición y exposición conforme a evaluación; no presumir productos.")
    ),
    "PINTOR": (
        ("Inspeccionar soporte y acceso", "Revestimiento desconocido, bordes y superficies inestables", "Exposición a agente peligroso no evaluado y caída", "Identificar materiales y suspender preparación si se sospecha riesgo no evaluado; verificar acceso protegido."),
        ("Lijar y preparar superficies", "Polvo y partículas de recubrimientos y sustrato", "Inhalación, lesión ocular e irritación", "Controlar polvo en origen, evitar dispersión y seleccionar protección según evaluación del material."),
        ("Mezclar recubrimientos y diluyentes", "Vapores, salpicaduras y posible inflamabilidad según HDS", "Irritación, intoxicación e incendio", "Consultar producto real y HDS, controlar ventilación e ignición y segregar material incompatible."),
        ("Aplicar pintura por método autorizado", "Vapores, superficies elevadas y equipo de pulverización presurizado si se utiliza", "Inhalación, caída, contacto químico y lesión por inyección a presión", "Priorizar ventilación y protección colectiva; usar equipo compatible con manual, aislar presión para limpieza y seleccionar protección respiratoria según exposición y HDS."),
        ("Limpiar equipo y gestionar residuos", "Producto remanente, envases contaminados y presión residual", "Exposición química, incendio y lesión por proyección", "Despresurizar según fabricante, identificar y separar residuos según clasificación aplicable; no confundir bodega de sustancias y almacenamiento de residuos.")
    ),
    "SOLDADOR": (
        ("Preparar piezas y autorización de trabajo en caliente", "Combustibles próximos, piezas inestables y fuentes de ignición", "Incendio y aplastamiento", "Verificar permiso y entorno, retirar combustibles, fijar piezas y delimitar el área; coordinar vigilancia."),
        ("Inspeccionar soldadora y conexiones", "Circuitos, cables dañados y retorno eléctrico", "Contacto eléctrico, arco y quemaduras", "Retirar equipos defectuosos, revisar conexiones por personal competente y no intervenir partes energizadas."),
        ("Soldar con proceso autorizado", "Radiación de arco, chispas y humos según metal, consumible y recubrimiento", "Quemadura, lesión ocular e inhalación de agentes peligrosos", "Controlar humos en origen y usar pantallas para terceros; seleccionar protección ocular, vestuario y respiratoria de acuerdo con evaluación y HDS."),
        ("Manipular gases solo si el proceso los requiere", "Cilindros presurizados y gases con peligros distintos", "Fuga, incendio, explosión o asfixia", "Identificar cada gas y HDS; asegurar cilindros y aplicar procedimiento compatible, ventilación y separación según peligros."),
        ("Retirar escoria e inspeccionar", "Metal caliente, partículas y posible fuego residual", "Quemadura, lesión ocular o incendio", "Aislar pieza hasta enfriamiento seguro, controlar proyecciones y realizar vigilancia posterior según permiso.")
    ),
    "TECHADOR": (
        ("Verificar accesos y estado de cubierta", "Bordes, aberturas, superficies frágiles y condiciones meteorológicas", "Caída desde o a través de cubierta", "No pisar superficies sin resistencia verificada; disponer plataformas o pasarelas diseñadas, protección colectiva y rescate si procede."),
        ("Elevar y acopiar cubierta", "Piezas largas, viento, carga suspendida y capacidad de cubierta", "Caída de material, arrastre o colapso", "Coordinar izaje, asegurar planchas y verificar soporte; detener cuando no sea posible mantener control."),
        ("Instalar y fijar planchas", "Bordes, herramientas y elementos sin fijación", "Caída de altura, laceración y caída de objetos", "Verificar medios de acceso y protección colectiva; mantener fijación progresiva, segregar nivel inferior."),
        ("Realizar remates y sellos", "Cantos, sellantes, viento y proximidad a redes eléctricas", "Cortes, contacto químico y eléctrico o caída", "Verificar distancias y aislamiento por responsable competente, consultar HDS y suspender ante condición insegura."),
        ("Revisar y liberar techumbre", "Retazos sueltos y zonas que aún no tienen protección permanente", "Proyección de objetos y caída", "Retirar residuos controladamente, conservar protección hasta aceptación y no retirar acceso seguro prematuramente.")
    ),
}

# Riesgos comunes legítimos: conservar separados y confirmar exposición real.
COMMON_REVIEW_ROWS = (
    ("Circular y coordinar con otras partidas", "Desniveles, materiales, interferencias y tránsito concurrente según el frente", "Caídas, golpes y exposición a trabajos de terceros", "Inspeccionar vías y coordinar segregación y simultaneidad; adaptar medidas al lugar."),
    ("Organizar jornada y manipulación de cargas", "Exigencia física, repetición, tiempo y organización de tareas", "Sobrecarga musculoesquelética y riesgos psicosociales", "Evaluar factores ergonómicos y psicosociales, planificar ayudas y pausas y comunicar condiciones; respetar límites y factores agravantes de manejo manual."),
    ("Interrumpir y responder ante emergencia", "Incendio, sismo u otra emergencia identificada en el plan de obra", "Lesiones por exposición o evacuación insegura", "Confirmar alarma, rutas, punto de encuentro y responsables; detener actividad y aplicar plan vigente sin improvisar rescates.")
)


def role_key(cargo: str) -> str:
    import unicodedata
    import re
    value = unicodedata.normalize("NFD", (cargo or "").strip().upper())
    value = re.sub(r"\s+", " ", "".join(c for c in value if unicodedata.category(c) != "Mn"))
    return {"ELETRICO": "ELECTRICO", "GASFITERIA": "GASFITER",
            "GASFINTERIA": "GASFITER", "ALBANILERIA": "ALBANIL"}.get(value, value)


def proposal_for(cargo: str) -> dict | None:
    role = role_key(cargo)
    if role not in ROLE_ROWS:
        return None
    rows = ROLE_ROWS[role] + COMMON_REVIEW_ROWS
    return {"revision": REVISION, "status": "draft_requires_site_validation",
            "role": role, "basis": list(BASIS),
            "sections": ["\n".join(f"{label}: {value}" for label, value in
                          zip(("Tarea", "Peligro", "Riesgo", "Medidas"), row)) for row in rows],
            "requirements": ["Contrastar tareas y exclusiones con el PTS y la MIPER de obra.",
                             "Verificar equipos, controles efectivos, emergencias y sustancias/HDS reales.",
                             "No aprobar por el solo hecho de cargar esta propuesta."]}
