"""Additional exposure-specific IRL rows; not a site-specific risk assessment."""
# Task, hazard/source, event or health effect, control with a verification point.
DETAILS = {
"ALBANIL": (
 ("Cortar ladrillos y bloques con sílice", "Polvo respirable de sílice cristalina al cortar", "Exposición respiratoria a sílice", "Preferir piezas dimensionadas; usar corte húmedo o captación eficaz conforme al equipo y evaluación; comprobar control de polvo antes de cortar y suspender si falla. Evaluar exposición y vigilancia aplicable."),
 ("Manipular mortero húmedo", "Cemento alcalino en contacto con piel", "Dermatitis o quemadura química", "Usar herramientas que eviten contacto directo, guantes compatibles y lavado accesible; retirar ropa contaminada y seguir primeros auxilios de la HDS real.")),
"ALFOMBRERO": (
 ("Ajustar revestimiento de rodillas", "Presión sostenida en rodillas y postura de tronco", "Trastorno musculoesquelético", "Alternar posiciones y tareas, elevar apoyo de corte y evaluar rodilleras; comprobar duración y recuperación con supervisión."),
 ("Usar adhesivo de revestimiento", "Vapores del adhesivo efectivamente especificado", "Exposición inhalatoria", "Preferir sistema de menor emisión compatible, disponer ventilación eficaz y revisar HDS antes de abrir; no aplicar si no se controla la exposición.")),
"ALUMINERO": (
 ("Mover vidrio desde caballete", "Panel de vidrio sin retención o soporte", "Aplastamiento por vuelco", "Comprobar capacidad, retención y recorrido; usar medios de manipulación aptos y mantener manos fuera de pinzamientos; no liberar hasta asegurar soporte."),
 ("Sellar encuentro de ventana", "Sellante fresco sobre piel y ojos", "Irritación o sensibilización", "Identificar producto y HDS; aplicar con dosificador y ventilación, comprobar guantes compatibles y lavado; retirar derrames según ficha.")),
"CAMARERO": (
 ("Inspeccionar abertura sin ingresar", "Abertura de cámara sin barrera resistente", "Caída a distinto nivel", "Proteger perímetro antes de retirar tapa; trabajar desde zona segura y restituir resguardo cuando se abandone. Verificar barrera antes de abrir tránsito."),
 ("Evaluar eventual espacio confinado desde exterior", "Atmósfera con oxígeno insuficiente o contaminantes", "Asfixia o intoxicación", "Priorizar inspección exterior; no ingresar sin aislamiento, protocolo específico, mediciones apropiadas, permiso, vigía y rescate comprobados. Si no se acredita, prohibir ingreso.")),
"CARPINTERIA EN TERMINACIONES": (
 ("Presentar hoja de puerta", "Hoja vertical sin soporte", "Atrapamiento de dedos", "Usar soporte estable y ayudas según peso; fijar hoja antes de probar recorrido y verificar separación de personas."),
 ("Mecanizar placas de terminación", "Polvo respirable de madera y tablero", "Exposición respiratoria", "Cortar con captación en origen, mantener extracción y evitar barrido seco; comprobar funcionamiento antes de mecanizar.")),
"CARPINTERO": (
 ("Ajustar o desbloquear equipo de corte", "Energía residual o arranque inesperado de sierra", "Contacto con hoja y amputación", "Detener, aislar y comprobar estado de energía segura según manual antes de intervenir; no operar sin resguardos restituidos."),
 ("Cortar tableros y madera", "Polvo respirable de madera", "Exposición respiratoria", "Preferir mecanizado con captación eficaz y limpiar mediante aspiración apropiada; verificar extracción antes de cortar y evaluar exposición."),
 ("Estabilizar paneles de tabiquería o SIP si asignados", "Panel en posición vertical sin soporte validado", "Aplastamiento por vuelco", "Confirmar planos, método y estabilización temporal; no liberar ayudas ni retirar apoyos antes de aceptación competente.")),
"CERAMISTA": (
 ("Cortar porcelanato", "Polvo respirable de sílice", "Exposición a sílice cristalina", "Preferir corte húmedo o captación eficaz y zona segregada; comprobar control antes de iniciar y no barrer residuos secos."),
 ("Manipular adhesivo cementicio y fragüe", "Mezcla alcalina húmeda", "Lesión cutánea u ocular por contacto", "Evitar contacto mediante herramientas y protección compatible; disponer lavado, revisar HDS específica y retirar material contaminado.")),
"ELECTRICO": (
 ("Comprobar aislamiento antes de conectar", "Fuente eléctrica alternativa o retorno no identificado", "Electrocución", "Identificar todas las fuentes y consignar según procedimiento; verificar ausencia de tensión con instrumento apropiado comprobado antes y después por personal habilitado."),
 ("Perforar para canalizaciones", "Redes eléctricas o de otro servicio ocultas", "Contacto eléctrico accidental", "Verificar planos y detección de servicios, delimitar y obtener autorización; suspender si el trazado o estado no se acredita.")),
"ENFIERRADOR": (
 ("Circular junto a extremos de armadura", "Barras salientes en zona de caída", "Empalamiento", "Eliminar exposición mediante desvíos y barreras; instalar protección eficaz diseñada para el riesgo; verificar extremos y accesos antes de liberar frente."),
 ("Desatascar cortadora o dobladora", "Energía peligrosa almacenada en máquina", "Atrapamiento durante intervención", "Detener y aislar energías conforme al fabricante; verificar condición segura y no retirar resguardos durante operación.")),
"ESTRUCTURERO METALICO": (
 ("Soltar aparejos después de posicionar perfil", "Conexión provisional sin estabilidad verificada", "Colapso de elemento estructural", "Mantener sujeción y arriostramiento según ingeniería; responsable competente comprueba estabilidad y conexiones antes de liberar aparejos."),
 ("Alinear uniones", "Punto de pinzamiento entre perfiles", "Aplastamiento de manos", "Utilizar útiles de alineación autorizados y coordinar movimientos; no introducir manos entre piezas capaces de desplazarse.")),
"GASFITER": (
 ("Abrir red de agua existente", "Fluido presurizado o caliente no aislado", "Quemadura o lesión por descarga", "Identificar y aislar fuentes; verificar descarga segura y temperatura conforme al método antes de intervenir; detener si el aislamiento no se acredita."),
 ("Manipular uniones de alcantarillado existentes", "Contacto con aguas servidas", "Exposición a agentes biológicos", "Evitar contacto directo, segregar residuos, disponer higiene y protección según evaluación; descontaminar herramientas y evitar comer en el frente.")),
"HOJALATERO": (
 ("Trasladar y presentar planchas", "Bordes metálicos sin desbarbar", "Herida cortante", "Proteger cantos, usar soporte y guantes compatibles; gestionar retazos y verificar que las manos no queden en línea de corte."),
 ("Instalar remates expuestos al viento", "Efecto vela de lámina liviana", "Pérdida de equilibrio por arrastre", "Planificar tamaño y manipulación con medios adecuados; suspender si se pierde control de la lámina o se superan límites del plan.")),
"IMPERMEABILIZADOR": (
 ("Preparar soporte con equipo de desbaste", "Polvo respirable del sustrato mineral", "Exposición a sílice si está presente", "Confirmar composición y usar captación o control húmedo compatible; comprobar extracción y limitar exposición de terceros."),
 ("Aplicar sistema con calor solo si está especificado", "Fuente de ignición junto a material combustible", "Incendio", "Preferir sistema sin llama cuando sea técnicamente viable; si se autoriza calor, aplicar permiso de trabajo en caliente, retirar combustibles, vigilar y comprobar cierre.")),
"INSTALADOR DE EIFS": (
 ("Trabajar sobre plataforma de fachada", "Borde y acceso sin protección colectiva", "Caída a distinto nivel", "Comprobar plataforma autorizada, accesos, barandas y segregación inferior; no modificar andamios ni iniciar con protecciones ausentes."),
 ("Cortar aislante y manipular componentes", "Fragmentos y polvo del aislante real", "Exposición ocular o respiratoria", "Usar método de corte compatible con captación cuando corresponda; recolectar residuos sin dispersarlos y verificar equipo y ficha del producto.")),
"INSTALADOR DE PANDERETAS / VIBRADOS": (
 ("Posicionar placa prefabricada", "Placa vertical sostenida sin fijación", "Aplastamiento por caída de placa", "Verificar método y soportes de montaje; mantener zona excluida y no liberar elemento hasta que los apoyos y fijaciones queden comprobados."),
 ("Excavar para postes", "Servicios enterrados no localizados", "Contacto con servicio peligroso", "Confirmar planos y localización autorizada antes de excavar; suspender ante servicio desconocido o cambio de terreno.")),
"MOLDAJERO": (
 ("Inspeccionar puntales y conexiones antes de vaciado", "Sistema provisional incompleto o deformado", "Colapso durante hormigonado", "Contrastar diseño, capacidad, bases, uniones y secuencia; responsable competente deja registro de liberación o bloqueo antes de vaciar."),
 ("Retirar soportes en desmolde", "Carga estructural sin resistencia o secuencia acreditadas", "Colapso por desapuntalamiento", "No retirar puntales sin autorización técnica y evidencia de condición prevista; mantener exclusión y secuencia aprobada.")),
"MUEBLISTA": (
 ("Anclar módulos de mobiliario", "Mueble alto sin anclaje o soporte competente", "Vuelco y aplastamiento", "Verificar sustrato, anclajes especificados y ausencia de servicios; sostener hasta fijación y comprobar estabilidad antes de entregar."),
 ("Perforar y ajustar tableros", "Polvo respirable del material mecanizado", "Exposición respiratoria", "Utilizar captación compatible y zona de corte, evitar dispersión por aire comprimido; verificar limpieza y extracción.")),
"NIVELADOR DE PISOS": (
 ("Vaciar material autonivelante", "Mezcla húmeda alcalina o irritante según composición", "Contacto cutáneo u ocular", "Dosificar y transportar con recipientes adecuados, limitar salpicaduras, comprobar HDS y protección compatible."),
 ("Liberar zona después de afinado", "Superficie húmeda sin señalización", "Caída al mismo nivel", "Segregar tránsito hasta cumplir condiciones de curado y apertura; comprobar barrera y entregar a supervisión.")),
"OPERARIO DE HORMIGON": (
 ("Recibir hormigón desde bomba", "Manguera o conducción presurizada", "Golpe por movimiento o falla de conducción", "Coordinar operador autorizado y método de bombeo; excluir trayectoria de manguera y no desconectar mientras haya presión. Detener ante fugas o movimiento anormal."),
 ("Manipular hormigón fresco", "Contacto prolongado de piel con pasta alcalina", "Quemadura química", "Evitar contacto mediante método de colocación, botas y guantes compatibles; retirar ropa mojada y disponer lavado conforme a HDS.")),
"OPERARIO DE OBRA GRUESA": (
 ("Acopiar materiales de apoyo", "Acopio inestable junto a circulación", "Aplastamiento por caída de objetos", "Confirmar superficie y capacidad; calzar materiales, respetar rutas y retirar de servicio acopios inseguros."),
 ("Participar en vaciado como apoyo", "Proximidad a trayectoria de manguera presurizada", "Golpe por desplazamiento de conducción", "Mantener zona de exclusión y coordinación con operador; no operar bomba ni intervenir equipos fuera de competencia.")),
"OPERARIO DE URBANIZACION": (
 ("Trabajar junto a excavación autorizada", "Talud o paredes sin estabilidad acreditada", "Sepultamiento", "Evaluar suelo, cargas próximas y sistema de protección por personal competente; no ingresar al área expuesta sin método y protección verificados."),
 ("Compactar junto a maquinaria móvil", "Interacción de peatón con equipo móvil", "Atropello", "Separar rutas, coordinar señalización y mantener contacto previsto; detener movimiento si se pierde segregación o visibilidad.")),
"PAISAJISTA": (
 ("Usar desbrozadora autorizada", "Proyección de objetos desde herramienta", "Lesión ocular", "Retirar objetos del área, verificar resguardo y distancias del fabricante; detener si ingresan terceros a zona de operación."),
 ("Aplicar insumo de jardinería si está autorizado", "Producto químico no identificado", "Exposición química", "No utilizar sin identificación, HDS, etiqueta y evaluación específica; preferir método de menor peligro y controlar acceso y deriva.")),
"PINTOR": (
 ("Lijar pintura o soporte existente", "Polvo de recubrimiento de composición desconocida", "Exposición respiratoria a contaminantes", "Identificar sustrato antes de lijar, evaluar contaminantes y usar control en origen; suspender ante composición desconocida con riesgo no evaluado."),
 ("Aplicar recubrimiento en recinto", "Vapores del producto y ventilación insuficiente", "Exposición inhalatoria", "Seleccionar producto de menor emisión cuando sea viable, comprobar ventilación, HDS y evaluación antes de aplicar; no usar un filtro genérico.")),
"SOLDADOR": (
 ("Soldar recubrimientos o metales identificados", "Humos de soldadura dependientes de metal y consumible", "Exposición respiratoria a humos metálicos", "Identificar material y consumible, retirar recubrimientos solo con método autorizado y usar extracción localizada; comprobar captación y evaluar exposición."),
 ("Soldar cerca de personas no participantes", "Radiación del arco", "Lesión ocular por radiación", "Instalar pantallas que protejan a terceros y verificar zona excluida; seleccionar filtro compatible con proceso mediante evaluación.")),
"TECHADOR": (
 ("Acceder a superficie de cubierta", "Plancha frágil o abertura no protegida", "Caída a través de cubierta", "Comprobar resistencia en documentación y terreno, utilizar accesos y pasarelas diseñados, cubrir o proteger aberturas; detener si no hay protección."),
 ("Montar planchas en exposición a viento", "Efecto vela de cubierta sin fijar", "Arrastre y pérdida de equilibrio", "Verificar límites del método y estabilidad de planchas, asegurar fijación progresiva; suspender si no se controla la pieza.")),
}
OUTDOOR = {
 "ALBANIL", "ALUMINERO", "CAMARERO", "CARPINTERO", "CERAMISTA", "ELECTRICO",
 "ENFIERRADOR", "ESTRUCTURERO METALICO", "GASFITER", "HOJALATERO",
 "IMPERMEABILIZADOR", "INSTALADOR DE EIFS", "INSTALADOR DE PANDERETAS / VIBRADOS",
 "MOLDAJERO", "OPERARIO DE HORMIGON", "OPERARIO DE OBRA GRUESA",
 "OPERARIO DE URBANIZACION", "PAISAJISTA", "PINTOR", "SOLDADOR", "TECHADOR",
}
UV_ROW = ("Realizar labores a la intemperie cuando exista exposición solar", "Radiación ultravioleta solar directa", "Daño cutáneo y ocular por exposición UV", "Evaluar exposición e índice UV según DS 594; planificar sombra y organización de jornada, informar índice y utilizar vestuario y protección solar adecuados; comprobar disponibilidad y aplicación antes de iniciar.")
