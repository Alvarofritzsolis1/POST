"""Propuestas por actividad; requieren adaptación y validación de la empresa.
Cada etapa contiene tarea, peligro, control y evidencia de verificación.
No constituyen autorización de trabajo ni sustituyen diseños o manuales.
"""
METHODS = {
"Preparación y corte de materiales": [
("Acopio y replanteo","Caída de bloques y sobreesfuerzo","Estabilizar acopios y usar ayudas acordes al peso; separar pasos y área de corte.","Acopios estables y rutas libres."),
("Preparación de mortero","Polvo de cemento, contacto alcalino y atrapamiento","Controlar emisiones en origen; aplicar HDS, resguardos y procedimiento de mezcladora.","HDS disponibles y equipo inspeccionado."),
("Corte de unidades","Sílice respirable, proyección y cortes","Usar equipo compatible con captación o método húmedo autorizado; sujetar la pieza sin exponer manos.","Control de polvo operativo y pieza estable.")],
"Levante y terminación de paños": [
("Preparación de base","Caída al mismo nivel y derrumbe","Confirmar replanteo, soporte y secuencia aprobados; delimitar y proteger accesos.","Base y método liberados."),
("Levante y colocación","Vuelco de muro, caída de materiales y sobreesfuerzo","Aplicar estabilidad temporal según proyecto; no cargar paños ni trabajar bajo elementos inestables; usar plataforma protegida.","Estabilidad y plataforma verificadas."),
("Terminación y entrega","Contacto con mortero y caída de objetos","Retirar excedentes con herramienta adecuada, conservar restricciones hasta liberación técnica.","Paño estable y área entregada.")],
"Instalación y unión de tuberías": [
("Identificación y aislamiento","Contacto con fluidos, presión y servicios ocultos","Identificar redes y aislar según método autorizado; confirmar interferencias antes de perforar.","Aislamiento y trazado comprobados."),
("Corte y unión","Cortes, vapores y quemaduras","Usar herramientas compatibles, ventilación y HDS; controlar fuentes de ignición si aplica.","Material y método de unión aprobados."),
("Tendido y soportación","Atrapamiento, caída de piezas y posturas forzadas","Utilizar soportes según planos y ayudas para tramos largos; coordinar instalación sobre terceros.","Soportes y conexiones inspeccionados.")],
"Pruebas y reposición de servicio sanitario": [
("Preparación de prueba","Liberación de presión y conexiones deficientes","Verificar plan, límites y equipos de prueba definidos por responsable competente; delimitar zona.","Plan y componentes comprobados."),
("Prueba controlada","Rotura, proyección y contacto con fluidos","Mantener personal fuera de trayectoria de posibles fallas; no ajustar conexiones presurizadas.","Registro de prueba y anomalías."),
("Reposición","Fugas e inundación","Despresurizar o restituir según método autorizado, comprobar estanqueidad y coordinar usuarios.","Liberación y comunicación registradas.")],
"Preparación de superficies y productos": [
("Inspección del soporte","Polvo peligroso, caída y deterioro desconocido","Identificar revestimientos y sustancias antes de lijar; suspender si se sospecha material peligroso no evaluado.","Soporte y evaluación confirmados."),
("Lijado y limpieza","Inhalación y proyección","Captar polvo en origen; evitar dispersarlo; utilizar plataformas seguras.","Extracción y accesos verificados."),
("Mezcla y dosificación","Vapores, salpicaduras e incendio","Consultar HDS, ventilar y controlar ignición; mantener recipientes identificados.","Producto compatible y ventilación operativa.")],
"Aplicación de pintura y terminación": [
("Habilitación del recinto","Vapores, incendio y caída","Segregar y ventilar conforme a HDS; proteger accesos, superficies y fuentes de ignición.","Ventilación y zona controladas."),
("Aplicación","Contacto químico, inhalación y posturas forzadas","Aplicar método autorizado y equipos compatibles; respetar evaluación de exposición y protección residual.","Controles y condiciones de aplicación verificados."),
("Secado y entrega","Exposición de terceros y residuos inflamables","Mantener restricciones hasta condición segura según producto; gestionar envases y residuos según HDS.","Liberación del recinto registrada.")],
"Corte y mecanizado de madera": [
("Preparación de piezas","Astillas, golpes y sobreesfuerzo","Inspeccionar piezas, retirar elementos incompatibles y disponer soportes estables.","Material y apoyos verificados."),
("Mecanizado","Amputación, retroceso, polvo y ruido","Usar máquina autorizada con resguardos y extracción; aplicar manual y mantener manos fuera del punto de operación.","Resguardos y extracción comprobados."),
("Cierre de estación","Arranque inesperado y polvo combustible","Detener y aislar para intervención según procedimiento; limpiar sin dispersar polvo.","Equipo seguro y residuos retirados.")],
"Armado y fijación de carpintería": [
("Presentación","Caída de componentes y atrapamiento","Comprobar medidas y apoyo temporal; usar ayudas para piezas voluminosas.","Piezas estabilizadas."),
("Fijación","Perforación de servicios, proyección y vuelco","Confirmar soporte e interferencias; aplicar fijaciones previstas, sin retirar apoyos prematuramente.","Anclajes y estabilidad revisados."),
("Entrega","Aristas, piezas sueltas y caídas","Comprobar firmeza y terminaciones; retirar residuos y limitar acceso si hay pendientes.","Entrega con restricciones registradas.")],
"Izaje y acopio de cubierta": [
("Planificación de maniobra","Caída de carga y condiciones meteorológicas","Confirmar procedimiento de izaje, capacidad, viento permitido y zona excluida con responsable competente.","Autorización de maniobra y clima."),
("Recepción de cubierta","Aplastamiento y desplazamiento por viento","Aplicar plan aprobado; no permanecer bajo carga; asegurar material en apoyo previsto.","Carga apoyada y fijada antes de liberar."),
("Acopio temporal","Sobrecarga y caída de material","Verificar capacidad y ubicación autorizadas; asegurar paquetes y mantener accesos protegidos.","Acopio liberado por responsable.")],
"Instalación de cubierta y remates": [
("Acceso al techo","Caída de altura y superficie frágil","Identificar zonas frágiles y protección colectiva; aplicar sistema de acceso y rescate aprobado.","Acceso y rescate verificados."),
("Presentación y fijación","Caída, atrapamiento y desprendimiento por viento","Aplicar montaje del fabricante, proteger bordes y evitar manipular material cuando cambien condiciones permitidas.","Fijación y protección comprobadas."),
("Remates y retiro","Cortes y caída de objetos","Mantener segregación inferior; asegurar herramientas y revisar cierre sin retirar protecciones antes de autorización.","Cubierta y frente liberados.")],
"Preparación de superficie y corte de cerámica": [
("Revisión del soporte","Tropiezos, polvo y superficies dañadas","Delimitar y confirmar método de preparación compatible; controlar polvo en origen.","Soporte y ruta liberados."),
("Dimensionado","Cortes y sobreesfuerzo","Manipular piezas sobre apoyos y usar ayudas según dimensiones.","Piezas estables."),
("Corte","Sílice, proyección y electricidad","Usar máquina compatible con control de polvo y protección eléctrica adecuada al método; conservar resguardos.","Equipo y control de exposición revisados.")],
"Colocación, fragüe y entrega": [
("Preparación de adhesivo","Polvo, contacto químico y atrapamiento","Aplicar HDS y control de polvo; usar mezclador en estado seguro.","Producto y equipo comprobados."),
("Colocación y fragüe","Posturas forzadas, cortes y contacto alcalino","Organizar puestos y pausas según evaluación; apoyar piezas, proteger piel y segregar superficie fresca.","Área segregada y método verificado."),
("Liberación","Resbalones, aristas y exposición de terceros","Respetar condiciones de curado y retirar residuos; verificar piezas sueltas.","Piso habilitado por responsable.")],
"Recepción, conducción y descarga de hormigón": [
("Recepción de equipo","Atropello y vuelco","Coordinar tránsito y estabilización según plan de descarga; excluir peatones.","Ruta y ubicación autorizadas."),
("Preparación de conducción","Rotura de línea, presión y atrapamiento","Verificar instalación por personal autorizado, conexiones y soportes según fabricante; no intervenir línea presurizada.","Inspección de conducción registrada."),
("Descarga","Golpe por manguera y contacto alcalino","Mantener comunicación con operador, delimitar trayectoria y cumplir método aprobado.","Zona controlada y comunicación efectiva.")],
"Vaciado, vibrado y terminación": [
("Liberación previa","Colapso de moldaje y caída","Confirmar aprobación del moldaje, estabilidad, accesos y ritmo definido por responsable técnico.","Acta o registro de liberación."),
("Vaciado y vibrado","Contacto alcalino, electricidad y pérdida de estabilidad","Respetar secuencia aprobada, mantener acceso seguro y revisar vibrador; detener si se deforma el moldaje.","Supervisión controla deformaciones y equipo."),
("Terminación y cierre","Caída, contacto con hormigón y superficie húmeda","Proteger aberturas y restringir paso hasta liberación; limpiar equipos según método autorizado.","Frente y restricciones registrados.")],
"Preparación y montaje de moldajes": [
("Selección y revisión","Falla de componentes y golpes","Identificar sistema exacto y planos, retirar piezas defectuosas; no mezclar componentes incompatibles.","Sistema y componentes identificados."),
("Montaje y apuntalamiento","Colapso, caída y atrapamiento","Aplicar secuencia, arriostramiento y apoyos conforme a diseño aprobado; proteger accesos.","Estabilidad temporal revisada."),
("Ajuste y entrega","Pérdida de estabilidad y caída de objetos","Verificar uniones, apoyos y protección colectiva sin modificar diseño.","Inspección de montaje registrada.")],
"Inspección previa al hormigonado": [
("Revisión documental","Falla estructural por cambios no autorizados","Confirmar planos, manual del sistema y requisitos de vaciado; identificar desviaciones.","Documentos y responsables identificados."),
("Inspección del frente","Colapso, caída y atrapamiento","Revisar apoyos, arriostramiento, uniones y accesos contra pauta aprobada sin ingresar a zona inestable.","Hallazgos y evidencias registrados."),
("Liberación o bloqueo","Inicio de vaciado sin controles","Mantener bloqueo ante desviaciones; solo responsable competente autoriza conforme a criterios del proyecto.","Liberación documentada o bloqueo vigente.")],
"Desmolde y desapuntalamiento": [
("Autorización previa","Colapso por retiro prematuro","Confirmar resistencia y secuencia de retiro mediante responsable técnico; no estimar por tiempo transcurrido.","Autorización y criterios registrados."),
("Retiro controlado","Caída de paneles y pérdida de estabilidad","Segregar y aplicar secuencia prevista, medios de manipulación y apoyos remanentes; no improvisar.","Área excluida y apoyos verificados."),
("Acopio y cierre","Vuelco, cortes y caída","Acopiar paneles en apoyos estables e inspeccionar estructura y restricciones pendientes.","Entrega y acopio registrados.")],
"Mecanizado de perfiles y preparación de vanos": [
("Replanteo","Caída desde vano y contacto con servicios","Identificar interferencias y proteger aberturas antes de medir o perforar.","Vano controlado."),
("Mecanizado","Proyección, atrapamiento y cortes","Sujetar perfil, usar equipo resguardado y compatible; retirar rebabas de modo seguro.","Equipo y apoyo verificados."),
("Preparación del vano","Caída de materiales y polvo","Controlar perforaciones y residuos, mantener protección colectiva y señalizar entrega.","Vano inspeccionado.")],
"Instalación de ventanas y manipulación de vidrio": [
("Recepción de vidrio","Rotura, cortes y aplastamiento","Transportar y almacenar con medios adecuados al peso y dimensiones, soportes estables y zona segregada.","Vidrio y medios inspeccionados."),
("Presentación","Caída de altura y desprendimiento","Proteger vano y zona inferior; seguir método aprobado, sin liberar dispositivo hasta estabilidad.","Estabilidad de conjunto comprobada."),
("Fijación y prueba","Caída de hoja y cortes","Aplicar anclajes especificados y verificar funcionamiento sin exponer terceros.","Ventana liberada y defectos registrados.")],
"Excavación y preparación de terreno": [
("Revisión previa","Servicios enterrados y colapso","Localizar instalaciones y definir solución de estabilidad, accesos y segregación según terreno.","Permiso y método aprobados."),
("Excavación","Derrumbe, atropello y caída","Mantener protección prevista, maquinaria y cargas fuera de zona definida; impedir acceso no autorizado.","Inspección competente tras cambios."),
("Entrega","Inundación y caída a excavación","Proteger bordes, revisar agua y estabilidad; bloquear ante deterioro.","Estado y restricciones registrados.")],
"Instalación de cámaras y soleras": [
("Recepción y replanteo","Aplastamiento y caída en excavación","Verificar excavación liberada, apoyos y medios de manejo del elemento.","Base y zona segregada."),
("Posicionamiento","Caída de carga y atrapamiento","Aplicar método de manipulación aprobado; evitar exposición bajo carga y entre piezas.","Elemento estable antes de liberar."),
("Ajuste y protección","Caída en abertura y contacto con mortero","Proteger aberturas y verificar alineación sin desestabilizar elementos.","Instalación y protecciones comprobadas.")],
"Relleno y pavimentación": [
("Preparación de frente","Atropello y daño a redes","Confirmar liberación de instalaciones y segregar maquinaria y peatones.","Frente y redes verificados."),
("Relleno y compactación","Golpes, vibración, polvo y atrapamiento","Aplicar secuencia aprobada, control de polvo y rutas separadas; respetar límites de equipo.","Equipo y capas controlados."),
("Pavimentación y entrega","Superficie insegura y contacto térmico si aplica","Usar método y controles compatibles con material; restringir tránsito hasta liberación.","Superficie y señalización verificadas.")],
"Preparación del soporte e insumos": [
("Inspección y saneamiento","Caída, polvo y humedad","Identificar soporte, accesos y protección de bordes; controlar preparación en origen.","Soporte y accesos aprobados."),
("Preparación de producto","Vapores, contacto e incompatibilidad","Aplicar HDS y fabricante, identificar recipientes y controlar ignición.","Material y ventilación comprobados."),
("Entrega de superficie","Contaminación y caída","Verificar condición exigida por sistema y conservar protección del área.","Soporte listo y protegido.")],
"Aplicación de impermeabilización y entrega": [
("Habilitación","Caídas, incendio y exposición química","Controlar bordes, ventilación y fuentes de ignición; método caliente solo con permiso y controles específicos.","Método y permisos comprobados."),
("Aplicación","Quemaduras, vapores y resbalones","Aplicar instrucciones del producto y controles de exposición; mantener área segregada.","Condiciones y adherencia verificadas."),
("Inspección y cierre","Fugas y exposición de terceros","Revisar continuidad conforme a método aprobado, gestionar residuos y conservar restricciones de curado.","Entrega y observaciones documentadas.")],
"Prearmado e izaje de estructura metálica": [
("Preparación del prearmado","Vuelco, cortes y atrapamiento","Comprobar planos y soportes; mantener piezas estables y separar tránsito.","Apoyos y piezas verificados."),
("Plan de maniobra","Caída de carga y choque","Confirmar capacidad, aparejos, personal, condiciones y zona excluida conforme al plan.","Plan y equipos autorizados."),
("Izaje y presentación","Aplastamiento y pérdida de estabilidad","Aplicar plan, evitar exposición bajo carga y mantener sujeción hasta estabilidad prevista.","Responsable confirma estabilidad antes de liberar.")],
"Montaje, conexión y fijación definitiva": [
("Preparación del montaje","Caída y estructura inestable","Confirmar secuencia, estabilización temporal, acceso y protección contra caídas.","Frente y apoyos aprobados."),
("Conexión","Atrapamiento, caída de objetos y colapso","Aplicar conexiones previstas, no retirar estabilizadores sin autorización; mantener segregación.","Uniones temporales revisadas."),
("Fijación y liberación","Falla estructural","Verificar fijaciones y criterios del proyecto por responsable competente; registrar desviaciones.","Liberación técnica documentada.")],
"Preparación de soporte y mezcla": [
("Inspección","Polvo, irregularidades y aberturas","Confirmar soporte compatible, control de polvo y protección de huecos.","Superficie aprobada."),
("Dosificación y mezcla","Polvo alcalino, atrapamiento y salpicadura","Aplicar HDS, extracción y equipo compatible con resguardos.","Mezclador y producto inspeccionados."),
("Traslado","Sobreesfuerzo y derrames","Usar medios acordes a peso y trayecto; eliminar derrames sin exposición.","Ruta y mezcla habilitadas.")],
"Vertido, afinado y liberación de piso": [
("Habilitación","Caídas y contacto con terceros","Delimitar frente y proteger aberturas; coordinar rutas y secuencia.","Frente segregado."),
("Vertido y afinado","Contacto alcalino, posturas y resbalones","Aplicar método de vertido previsto y controles de contacto, organizar trabajo y mantener acceso seguro.","Método y superficie controlados."),
("Curado y liberación","Daño de piso y caída","Mantener restricción hasta condiciones del fabricante y revisión del responsable.","Liberación registrada.")],
"Traslado y corte de revestimiento": [
("Recepción","Sobreesfuerzo y aplastamiento","Verificar peso de rollos, estabilidad y ayuda mecánica cuando corresponda.","Ruta y acopio controlados."),
("Preparación","Tropiezo y polvo","Inspeccionar soporte, retirar residuos y segregar área.","Superficie liberada."),
("Corte","Heridas y posturas forzadas","Usar herramienta adecuada sobre apoyo estable; mantener manos fuera de trayectoria.","Piezas y herramienta verificadas.")],
"Colocación de alfombra y remates": [
("Preparación de adhesivo","Vapores e incendio","Consultar HDS, ventilar y controlar ignición.","Ventilación y producto verificados."),
("Colocación","Cortes, postura y contacto químico","Usar herramienta compatible, organizar tarea y evitar exposición de terceros.","Fijación y controles comprobados."),
("Remates y apertura","Tropiezos y vapores residuales","Verificar bordes y adhesión; liberar según curado y ventilación indicados.","Área habilitada y limpia.")],
"Corte y plegado de hojalatería": [
("Acopio y trazado","Cortes y caída de planchas","Apoyar y estabilizar planchas; proteger aristas y usar ayudas.","Material estable."),
("Corte","Amputación, proyección y ruido","Usar equipo compatible y resguardado según manual, sin introducir manos en punto de operación.","Resguardos y mandos revisados."),
("Plegado y acopio","Atrapamiento y giro de planchas","Excluir terceros de trayectoria, sostener material según método y acopiar piezas estables.","Zona de plegado y acopio liberados.")],
"Instalación y sellado de hojalatería": [
("Preparación del acceso","Caída de altura y cortes","Confirmar plataforma, bordes protegidos y zona inferior segregada.","Acceso aprobado."),
("Presentación y fijación","Desprendimiento por viento y caída","Aplicar fijaciones previstas, asegurar piezas durante montaje y detener ante clima fuera de límites.","Fijación y estabilidad comprobadas."),
("Sellado y entrega","Contacto químico y aristas","Aplicar HDS, revisar remates sin exposición y conservar protección hasta término.","Entrega registrada.")],
"Canalización y tendido eléctrico": [
("Identificación y consignación","Contacto eléctrico y energización inesperada","Personal autorizado identifica circuitos y aplica aislamiento, bloqueo y verificación de ausencia según procedimiento.","Consignación documentada."),
("Canalización","Perforación de servicios y caída","Verificar interferencias, fijaciones y acceso protegido; controlar polvo.","Trazado y soporte verificados."),
("Tendido","Atrapamiento, cortes y esfuerzo","Usar medios compatibles, proteger extremos y respetar radios y condiciones del fabricante.","Conductores identificados y protegidos.")],
"Conexión, pruebas y entrega eléctrica": [
("Preparación","Contacto eléctrico y arco","Personal competente confirma consignación y plan de pruebas; no realizar trabajo energizado fuera de procedimiento autorizado.","Aislamiento y plan aprobados."),
("Conexión y prueba","Error de conexión, choque y arco eléctrico","Aplicar proyecto, equipos de medición apropiados y condiciones de prueba controladas por responsable autorizado.","Resultados y desviaciones registrados."),
("Entrega y energización","Acceso a partes activas y energización inesperada","Verificar protecciones y avisar afectados; energizar solo conforme a autorización y segregación.","Liberación y comunicación documentadas.")],
"Preparación de fachada y componentes EIFS": [
("Revisión de fachada","Caída y soporte deteriorado","Confirmar estado del soporte, plataforma y protección de terceros.","Accesos y soporte aprobados."),
("Corte de componentes","Polvo, cortes e incendio según material","Aplicar método compatible, control de partículas y fuentes de ignición.","Herramienta y material verificados."),
("Mezcla y acopio","Contacto alcalino y caída de material","Aplicar HDS, asegurar acopios y no sobrecargar plataformas.","Insumos y cargas revisados.")],
"Instalación EIFS y revestimiento": [
("Habilitación de frente","Caída y desprendimiento","Comprobar plataforma y zona inferior; confirmar sistema y detalles del fabricante.","Protección y diseño verificados."),
("Colocación y fijación","Caída de paneles, contacto químico","Aplicar método, adhesivo y fijaciones compatibles; mantener estabilidad y controlar exposición.","Fijación y continuidad revisadas."),
("Revestimiento y entrega","Caída de materiales y contacto","Aplicar malla y terminación conforme a sistema; mantener exclusión hasta revisión.","Entrega técnica registrada.")],
"Instalación e inspección exterior de cámaras": [
("Apertura desde exterior","Caída, atrapamiento y atmósfera peligrosa","Segregar abertura y usar método de apertura seguro; no ingresar sin procedimiento específico.","Protección de abertura verificada."),
("Instalación o inspección","Caída de carga y contacto biológico","Aplicar medios de manipulación y controles de exposición; inspeccionar desde exterior sin introducirse.","Elemento estable y ausencia de ingreso."),
("Restitución","Caída de terceros y tapa inestable","Cerrar y comprobar apoyo y estabilidad de tapa conforme a diseño.","Cierre y registro confirmados.")],
"Evaluación previa de ingreso a cámara": [
("Evaluación sin ingreso","Asfixia, intoxicación e inundación","Tratar como posible espacio confinado; identificar fuentes, aislamiento y alternativas sin ingreso.","Evaluación competente registrada."),
("Verificación de condiciones","Atmósfera peligrosa y rescate imposible","Responsable competente evalúa medición, ventilación, aislamiento, vigía y rescate específico; no improvisar ingreso.","Permiso y recursos evaluados; si faltan, bloquear."),
("Decisión","Ingreso no autorizado","Este PTS solo evalúa: no habilita ingreso. Si procede, aplicar procedimiento independiente y permiso de espacio confinado.","Decisión de no ingreso o derivación registrada.")],
"Excavación y posicionamiento de postes": [
("Replanteo","Servicios ocultos y caídas","Identificar redes y condiciones de excavación, delimitar según método.","Ubicación y servicios verificados."),
("Excavación","Derrumbe y maquinaria","Aplicar método aprobado y protección de aberturas; separar tránsito.","Excavación revisada."),
("Posicionamiento","Vuelco y atrapamiento","Usar medios de manejo previstos y estabilización temporal hasta condición autorizada.","Poste estable y apoyo verificado.")],
"Instalación de placas y terminación": [
("Preparación","Vuelco de postes y caída de placas","Comprobar estabilidad y condición de apoyos antes de montar.","Postes liberados."),
("Montaje","Aplastamiento y atrapamiento","Aplicar método de manejo aprobado, mantener personas fuera de trayectoria y asegurar piezas.","Placa estable antes de liberar."),
("Terminación","Vuelco y aristas","Revisar fijación, alineación y restricciones según diseño; no retirar apoyos prematuramente.","Cierre y estabilidad registrados.")],
"Replanteo y corte de terminaciones": [
("Medición y acopio","Golpes y tropiezos","Confirmar medidas, apoyar piezas y despejar circulación.","Material preparado."),
("Corte de ajuste","Cortes, polvo y proyección","Usar equipo resguardado y extracción acorde al material; sujetar piezas.","Equipo y captación revisados."),
("Preparación de entrega","Aristas y piezas inestables","Eliminar rebabas con método seguro y agrupar piezas estables.","Piezas identificadas.")],
"Instalación y ajuste de puertas, marcos y terminaciones": [
("Presentación","Caída de hoja y atrapamiento","Usar ayudas y soportes; verificar vano y dimensiones.","Piezas estabilizadas."),
("Fijación y ajuste","Perforación de redes y atrapamiento","Confirmar soporte e interferencias, aplicar anclajes y mantener hoja apoyada.","Uniones y movimiento verificados."),
("Prueba y entrega","Golpe por hoja y aristas","Comprobar cierre, retención y terminaciones sin exponer terceros.","Entrega y pendientes registrados.")],
"Acopio, ajuste y preparación de muebles": [
("Recepción","Sobreesfuerzo y vuelco","Estabilizar módulos y usar ayudas acordes a dimensiones.","Acopio y rutas revisados."),
("Ajuste","Cortes, polvo y atrapamiento","Usar herramienta compatible con resguardo y captación de polvo.","Equipo y pieza verificados."),
("Preparación de fijaciones","Perforación de servicios y caída","Verificar material de soporte, trazado e interferencias; no improvisar anclajes.","Fijaciones especificadas.")],
"Instalación, anclaje y entrega de muebles": [
("Presentación","Vuelco y atrapamiento","Apoyar módulos y usar ayudas; mantener área segregada.","Estabilidad temporal comprobada."),
("Anclaje","Caída de módulo y perforación de redes","Aplicar anclajes previstos según soporte y fabricante, sin liberar apoyos antes de fijación.","Anclajes revisados."),
("Entrega","Vuelco, cierre de puertas y aristas","Verificar fijación y funcionamiento, informar límites de uso y pendientes.","Mueble liberado.")],
"Preparación de suelo y riego": [
("Inspección","Servicios enterrados y tropiezos","Identificar redes, pendientes y zonas de circulación.","Trazado y accesos confirmados."),
("Preparación de suelo","Proyección, esfuerzo y polvo","Usar herramientas compatibles y controlar polvo; segregar maquinaria.","Equipos y área verificados."),
("Instalación de riego","Cortes, fugas y excavación","Aplicar método previsto y proteger zanjas; controlar presión antes de intervenir.","Red y protecciones verificadas.")],
"Plantación y mantención de áreas verdes": [
("Preparación de área","Golpes, exposición solar y sobreesfuerzo","Planificar manejo de plantas, herramientas y controles de exposición ambiental.","Ruta y recursos comprobados."),
("Plantación o mantención","Cortes, proyección y contacto químico","Usar equipo autorizado y segregación; productos químicos solo con evaluación, HDS y método específico.","Herramientas y productos verificados."),
("Cierre","Residuos cortantes y tropiezos","Retirar restos, comprobar riego y dejar rutas libres.","Sector entregado.")],
"Acopio y apoyo de armado": [
("Recepción de materiales","Caída de carga y atropello","Segregar descarga y usar medios aprobados; acopiar en soporte estable.","Acopios y tránsito revisados."),
("Traslado de apoyo","Sobreesfuerzo y atrapamiento","Coordinar movimientos y usar ayudas según peso; no ingresar bajo carga.","Rutas y medios controlados."),
("Apoyo de armado","Empalamiento y caída","Realizar solo tareas asignadas con armaduras estables y extremos protegidos; no ejecutar oficio sin autorización.","Supervisión verifica frente y límites.")],
"Apoyo en hormigonado y cierre del frente": [
("Preparación","Caídas e interferencias","Confirmar liberación de frente y tareas asignadas; mantener protección colectiva.","Accesos y roles verificados."),
("Apoyo al vaciado","Contacto alcalino, golpes y colapso","Seguir coordinación de responsable; no intervenir bombas ni moldajes; detener ante deformación.","Supervisión controla interferencias."),
("Cierre","Caída, residuos y equipos energizados","Retirar residuos con método autorizado, sin intervenir maquinaria; mantener restricciones.","Área y pendientes registrados.")],
"Preparación de equipos y piezas": [
("Inspección del lugar","Incendio, gases y exposición de terceros","Confirmar permiso de trabajo en caliente cuando proceda, ventilación y segregación; retirar o proteger combustibles.","Permiso y controles comprobados."),
("Inspección del equipo","Choque eléctrico, fuga y quemadura","Personal autorizado verifica equipo, cables o circuito de gas conforme a manual; retirar defectuosos.","Inspección registrada."),
("Ajuste de piezas","Atrapamiento, cortes y caída","Estabilizar piezas y verificar material y método; no soldar recipientes sin evaluación específica.","Piezas y método aprobados.")],
"Soldadura y vigilancia posterior": [
("Autorización","Incendio, explosión y exposición a humos","Confirmar permiso, ventilación, pantallas, medios de emergencia y condiciones de área.","Controles y autorización vigentes."),
("Ejecución","Radiación, quemadura, choque y humos","Aplicar método autorizado y protección adecuada al proceso; mantener terceros fuera de exposición.","Ventilación, pantallas y equipo verificados."),
("Vigilancia y entrega","Incendio latente y superficies calientes","Mantener vigilancia según permiso y evaluación; señalizar piezas calientes y revisar área antes de liberar.","Vigilancia y cierre documentados.")],
}

# Requisitos previos, recursos y causales de bloqueo independientes de cada oficio.
CONDITIONS = {
"Preparación y corte de materiales": ("Zona de corte, HDS de mortero y control de sílice","Mezcladora y cortadora resguardadas, extracción o método húmedo compatible, soportes","Falla de captación, resguardo o apoyo"),
"Levante y terminación de paños": ("Planos, estabilidad temporal y plataforma liberada","Apoyos según diseño, plataformas protegidas, herramientas de albañilería","Paño inestable, apoyo intervenido o borde desprotegido"),
"Instalación y unión de tuberías": ("Trazado, redes aisladas y método de unión compatible","Herramientas de unión, soportes, ventilación y ayudas de manejo","Red sin identificar, presión residual o unión no autorizada"),
"Pruebas y reposición de servicio sanitario": ("Plan de prueba, límites de presión y aislamiento aprobados","Instrumentos de prueba adecuados, barreras y medios de aislamiento","Fuga, deformación, instrumento defectuoso o ingreso a zona excluida"),
"Preparación de superficies y productos": ("Identificación del soporte, HDS y captación de polvo","Lijadora con captación, recipientes identificados, ventilación","Material peligroso no evaluado, polvo sin controlar o ventilación insuficiente"),
"Aplicación de pintura y terminación": ("HDS, método de aplicación, ventilación y acceso autorizado","Aplicadores compatibles, extracción, plataformas y segregación","Vapores sin controlar, ignición o acceso inseguro"),
"Corte y mecanizado de madera": ("Máquina autorizada, resguardos y extracción operativos","Equipo de mecanizado resguardado, soportes, captación de polvo","Resguardo defectuoso, pieza sin apoyo o atasco"),
"Armado y fijación de carpintería": ("Planos, apoyo y ubicación de redes","Soportes, herramientas de fijación y ayudas de manejo","Pieza inestable, soporte no apto o interferencia"),
"Izaje y acopio de cubierta": ("Plan de izaje, carga y clima aprobados","Equipo y aparejos autorizados, calces, segregación y sujeciones","Viento fuera de límites, carga inestable o personas en trayectoria"),
"Instalación de cubierta y remates": ("Acceso, protección contra caídas, rescate y clima autorizados","Plataformas, protección de bordes, fijaciones específicas y medios de rescate","Superficie frágil sin protección, borde abierto o viento fuera de límites"),
"Preparación de superficie y corte de cerámica": ("Soporte, estación de corte y control de sílice","Cortadora resguardada, captación o método húmedo, protección eléctrica compatible","Control de polvo ausente, pieza inestable o falla eléctrica"),
"Colocación, fragüe y entrega": ("HDS, soporte liberado y restricciones de tránsito","Mezclador resguardado, utensilios, ayudas ergonómicas y barreras","Contacto químico sin protección, derrame o acceso de terceros"),
"Recepción, conducción y descarga de hormigón": ("Plan de descarga, rutas y conducción autorizados","Equipo de descarga, soportes, comunicación y barreras","Fuga, conexión defectuosa, equipo inestable o personas en trayectoria"),
"Vaciado, vibrado y terminación": ("Moldaje liberado, accesos, secuencia y vibrador inspeccionados","Vibrador, herramientas de terminación y protección colectiva","Deformación, desplazamiento de apoyos o falla eléctrica"),
"Preparación y montaje de moldajes": ("Sistema exacto, planos y componentes compatibles","Paneles, apoyos, arriostramientos y medios de montaje previstos","Componente defectuoso, cambio de diseño o inestabilidad"),
"Inspección previa al hormigonado": ("Planos, pauta de inspección y responsable de liberación","Pauta, medios de inspección segura y barreras de acceso","Desviación de diseño, apoyo inestable o falta de autorización"),
"Desmolde y desapuntalamiento": ("Autorización técnica, resistencia y secuencia de retiro","Medios de manejo, apoyos remanentes y acopios previstos","Resistencia no acreditada, retiro no autorizado o movimiento estructural"),
"Mecanizado de perfiles y preparación de vanos": ("Vano protegido, trazado y equipo compatible","Máquina resguardada, soportes y protección de vanos","Vano abierto, interferencia o máquina defectuosa"),
"Instalación de ventanas y manipulación de vidrio": ("Vano protegido, dimensiones, peso y anclajes definidos","Medios de manipulación de vidrio, soportes, protección de bordes","Vidrio dañado, sujeción insuficiente o vano desprotegido"),
"Excavación y preparación de terreno": ("Servicios ubicados, método de estabilidad y permiso","Protección de excavación, accesos, segregación y equipo autorizado","Grietas, agua, servicios no previstos o pérdida de protección"),
"Instalación de cámaras y soleras": ("Excavación liberada, peso y base verificados","Ayudas de manipulación, soportes y protección de aberturas","Base inestable, carga suspendida sobre personas o abertura expuesta"),
"Relleno y pavimentación": ("Redes liberadas, tránsito segregado y método de compactación","Equipo de compactación, control de polvo y barreras","Red sin liberar, peatones en trayectoria o equipo defectuoso"),
"Preparación del soporte e insumos": ("Sistema de impermeabilización, HDS y soporte evaluados","Herramientas de preparación, captación de polvo y ventilación","Humedad incompatible, ignición o borde sin protección"),
"Aplicación de impermeabilización y entrega": ("Método, HDS, ventilación y protección de bordes","Aplicadores, barreras y controles de incendio según método","Ignición no controlada, vapores o acceso inseguro"),
"Prearmado e izaje de estructura metálica": ("Planos, estabilidad, plan de izaje y carga confirmados","Apoyos, aparejos y equipo autorizados, segregación","Plan no aprobado, carga inestable o trayectoria ocupada"),
"Montaje, conexión y fijación definitiva": ("Secuencia de montaje, apoyos temporales y acceso autorizado","Estabilizadores, fijaciones específicas y protección contra caídas","Inestabilidad, fijación no prevista o protección incompleta"),
"Preparación de soporte y mezcla": ("Soporte, HDS, mezclador y protecciones revisados","Mezclador resguardado, captación y ayudas de traslado","Falla de resguardo, polvo sin control o hueco abierto"),
"Vertido, afinado y liberación de piso": ("Frente segregado, mezcla aprobada y condiciones de curado","Utensilios de vertido, barreras y ayudas ergonómicas","Derrame no controlado, tránsito de terceros o abertura expuesta"),
"Traslado y corte de revestimiento": ("Peso de rollos, apoyo y herramienta de corte","Ayudas de traslado, banco de corte y utensilios compatibles","Rollo inestable, apoyo defectuoso o herramienta dañada"),
"Colocación de alfombra y remates": ("Adhesivo identificado, HDS y ventilación revisadas","Aplicadores, utensilios de corte y barreras","Ventilación insuficiente, ignición o adhesivo incompatible"),
"Corte y plegado de hojalatería": ("Plancha estable, equipo y trayectoria de plegado revisados","Cizalla o plegadora resguardada, soportes y calces","Resguardo retirado, plancha inestable o trayectoria ocupada"),
"Instalación y sellado de hojalatería": ("Acceso protegido, fijación y HDS confirmados","Medios de acceso, fijaciones y herramientas compatibles","Viento fuera de límites, borde desprotegido o pieza suelta"),
"Canalización y tendido eléctrico": ("Circuitos identificados, consignación verificada y trazado","Dispositivos de aislamiento, herramientas y soportes autorizados","Energía no controlada, trazado incierto o interferencia"),
"Conexión, pruebas y entrega eléctrica": ("Responsable autorizado, consignación y plan de pruebas","Instrumentos adecuados, barreras y protección según evaluación eléctrica","Consignación dudosa, instrumento defectuoso o resultado anómalo"),
"Preparación de fachada y componentes EIFS": ("Soporte, plataforma y componentes compatibles","Plataforma protegida, herramientas de corte y captación","Soporte deteriorado, plataforma insegura o ignición"),
"Instalación EIFS y revestimiento": ("Sistema especificado, fachada liberada y acceso protegido","Fijaciones compatibles, aplicadores, plataforma y segregación","Panel inestable, fijación incompatible o acceso inseguro"),
"Instalación e inspección exterior de cámaras": ("Método exterior, abertura protegida y elemento identificado","Dispositivos de apertura, medios de manejo y barreras","Necesidad de ingreso, atmósfera sospechosa o abertura expuesta"),
"Evaluación previa de ingreso a cámara": ("Evaluación competente sin ingreso y plan de rescate por definir","Barreras y medios de evaluación desde exterior; equipos específicos según evaluación","Ausencia de evaluación o permiso; nunca ingresar bajo este PTS"),
"Excavación y posicionamiento de postes": ("Redes ubicadas, excavación y estabilización previstas","Medios de manejo, apoyos temporales y barreras","Red desconocida, excavación inestable o poste sin apoyo"),
"Instalación de placas y terminación": ("Postes liberados, peso y secuencia aprobados","Ayudas de manejo, apoyos y fijaciones previstas","Poste inestable, placa sin sujeción o área ocupada"),
"Replanteo y corte de terminaciones": ("Medidas, apoyo y estación de corte comprobados","Herramientas resguardadas, captación y soportes","Resguardo ausente, polvo sin controlar o pieza inestable"),
"Instalación y ajuste de puertas, marcos y terminaciones": ("Vano, anclajes, interferencias y apoyos comprobados","Soportes de hoja, ayudas y herramientas de fijación","Hoja sin apoyo, anclaje no apto o servicio oculto"),
"Acopio, ajuste y preparación de muebles": ("Peso, rutas, apoyos y ubicación de fijaciones","Ayudas de manejo, equipo resguardado y captación","Módulo inestable, herramienta defectuosa o interferencia"),
"Instalación, anclaje y entrega de muebles": ("Soporte, anclajes y estabilidad temporal previstos","Ayudas, soportes y fijaciones compatibles","Anclaje insuficiente, módulo inestable o soporte desconocido"),
"Preparación de suelo y riego": ("Redes ubicadas, trazado y excavaciones protegidas","Herramientas, control de polvo y protección de zanjas","Red no prevista, abertura expuesta o equipo defectuoso"),
"Plantación y mantención de áreas verdes": ("Tareas, rutas, clima y productos evaluados","Herramientas compatibles, barreras y ayudas de traslado","Exposición ambiental fuera de control, producto no evaluado o terceros en trayectoria"),
"Acopio y apoyo de armado": ("Tareas asignadas, acopio y armado estable","Ayudas de manejo, calces y protección de extremos","Carga inestable, barra expuesta o tarea no autorizada"),
"Apoyo en hormigonado y cierre del frente": ("Frente liberado y funciones de apoyo asignadas","Utensilios autorizados, protección colectiva y barreras","Deformación de moldaje, interferencia con equipo o caída no controlada"),
"Preparación de equipos y piezas": ("Método de unión, área y permiso cuando corresponda","Equipo inspeccionado, soportes, ventilación y medios contra incendio","Fuga, cable defectuoso, combustible expuesto o pieza inestable"),
"Soldadura y vigilancia posterior": ("Permiso, proceso, ventilación y vigilancia definidos","Equipo autorizado, pantallas, extracción y medios de emergencia","Ventilación deficiente, fuga, incendio o vigilancia ausente"),
}
