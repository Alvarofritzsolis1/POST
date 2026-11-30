# Proyecto Javiera — candidata funcional de calidad documental y UX

Base: 74e9d6b33999056f014befe3c63e0ea7636ceec0. El coordinador de publicaciones reserva la numeración exclusivamente
después de integrar los cambios funcionales; no editar los archivos de versión en este PR.

## Cambios
- Galancito no se monta en Javiera ni su configuración. La portada de dos opciones se conserva.
- Encabezado compacto después de seleccionar el modo, panel de generación legible y diagnóstico desplegable sin duplicados.
- C36 corresponde a inicio de contrato y C40 a fecha del evento. Se corrige un falso positivo reproducible: la búsqueda anterior por subcadena podía leer 1/11 dentro de 11/11. Se detectan fechas completas con separadores habituales. No se ignoran fechas de muestra reales.
- Control de PDF real por página: dimensiones, límites de bloques, renderizado, páginas visualmente vacías y advertencia por texto pequeño. La caché cambia de revisión para no reutilizar validaciones antiguas. El flujo documental presenta las comprobaciones realizadas.
- No se altera el original Excel, textos preventivos, firmas, permisos ni histórico.

## Bloqueos de aceptación
- No se ha accedido al Excel maestro privado vigente; la causa particular del incidente ALFOMBRERO requiere reproducirlo con una copia autorizada y datos sintéticos. El código confirma un defecto de coincidencia, no que sea la única causa de C36/C40.
- Generar y comparar todas las páginas de los 10 documentos, perfiles de impresión, fórmulas y campos con el original autorizado. Geometría y renderizado no demuestran ausencia de superposición, clipping interno de celdas, pérdida de contenido o fidelidad del diseño. La advertencia de fuente requiere inspección visual.
- Ejecutar CI completa, navegador real y PDF/Calc real; examinar capturas a escritorio y móvil y comparar impresiones. Registrar métricas y resultados por documento.
- No certificar 100/100 ni desplegar antes de cumplir las comprobaciones y revisión laboral/preventiva que correspondan. Esta candidata no implementa todavía centro administrativo completo de calidad, reparación automática universal, paridad visual por plantilla ni visor multipágina nuevo.

## Pruebas añadidas
Fechas de muestra reales vs coincidencia parcial, ISO y separadores; PDF sintético real
con página vacía, texto pequeño, dimensiones y rotación. CI debe ejecutar los tests
y las suites existentes; no se declaran aprobados por haberlos escrito.

## Refinamiento UX solicitado
- Barra compacta, tres pasos con estado real de selección/identidad/validación, indicadores de avance según documentos listos (sin temporizador artificial).
- Tarjetas laborales en azul y preventivas en verde; estados diferenciados con texto, foco visible y transiciones de 160–180 ms desactivadas por prefers-reduced-motion.
- Pruebas de navegador: ausencia del widget, altura de cabecera, selección preventiva, movimiento reducido y capturas.
- Referencias: https://www.nngroup.com/articles/4-principles-reduce-cognitive-load/ ; https://www.nngroup.com/articles/complex-application-design/ ; https://atlassian.design/foundations/motion ; https://www.w3.org/TR/WCAG22/ . No certificación WCAG ni puntuación UX sin pruebas.

## Segunda auditoría — impresión y acciones
- Copia histórica: SHA256 2a6657a0f6c7d78731565ecbb59485542343629903aaf161aacfbea405da5edd, 21 hojas. Cinco formatos sin área explícita: contrato, extensión, recepción PTS, reglamento y declaración. No imponer rangos antiguos a la revisión privada actual. C36 y C40 comparten valor de ejemplo; IRL A9 depende de C40. Falta reproducir incidente de producción.
- Inspección por página con márgenes de texto, tamaño mínimo y posibles superposiciones; papel Letter exigido solo para geometría IRL ya revisada. Advertencias geométricas NO equivalen a certificación de fidelidad.
- Emisión documental v166 verifica el PDF real, registra versión de control y evita reutilizar documentos anteriores a ella. Huella de los PDF individuales comprobada al reutilizar y combinar. Vista previa consulta nuevamente al servidor.
- CI anterior: navegador falló al comparar literal de duración CSS; se comprueban todas las duraciones computadas, no una representación textual. No se elimina la prueba.
- Pendiente: matriz de 10 documentos con Calc real y maestro vigente, comparación visual página por página, impresora física, paridad de datos, previsualización/descarga y perfiles por formato. NO PUBLICAR si queda fallo o evidencia pendiente.

## Tercera auditoría — coherencia de resultados e integridad
- Preflight conserva el informe de calidad del motor en vez de sustituir el perfil de papel verificado. Fallback solo si no existe informe.
- Revalidar limpia los estados anteriores; una solicitud fallida no conserva botones habilitados por verificaciones viejas. Advertencias de impresión en amarillo, no verde.
- Descarga directa del histórico y reutilización verifican SHA-256. Los archivos históricos no se modifican. La caché temporal inválida se regenera desde la fuente.
- Se añade regresión para descarga de un PDF sintético alterado; se mantiene el bloqueo de publicación hasta verificar CI y maestro real.

## Cuarta auditoría — aislamiento de ficha y selección múltiple
- El cargo requerido se deriva de todos los documentos seleccionados, no del último clic. La declaración sin trabajador se identifica por la selección exclusiva.
- Reiniciar identidad/obra limpia fechas heredadas y datos del trabajador anterior; la recuperación explícita de una ficha guardada conserva sus datos. La fecha por defecto sigue siendo la del día y debe comprobarse como fecha efectiva.
- Revalidar descarta la vista previa previa. Si elegibilidad cambia, se actualiza el estado del documento; ausencia de respuesta explícita no se trata como éxito.
- Regresiones de navegador: fecha anterior no permanece al cambiar de obra; selección mixta exige cargo aunque contrato sea el último elegido.
- La prueba de navegador previa solo comprobaba botones visibles y bloqueo, no la descarga real de un IRL válido; sigue pendiente la verificación real de los diez documentos y de ALFOMBRERO. No declarar aprobado ni publicar.

## Quinta auditoría — conservación y concurrencia
- La actualización de expediente conserva antecedentes específicos omitidos por el formulario (incluidos eventos diferentes), y permite parches explícitos de valores. El tamaño final combinado también se limita.
- Guardado y emisión toman bloqueo de fila antes de verificar revisión y elegibilidad. Vista previa y emisión desde el modo simple envían revisión esperada; API anterior conserva compatibilidad. En lote se verifica cada documento después de cada commit; puede existir éxito parcial informado.
- El modo simple evita reasignar el ID de expediente a otra identidad, conserva relación y mandante recuperados, no recupera automáticamente declaraciones de empresa al elegir un trabajador, y valida cabecera real de PDF en vista previa.
- Regresión nueva: preservar campos específicos y rechazar guardado, preview, emisión y lote con revisión antigua.
- Pendientes explícitos: edición visual de fechas individuales y demás overrides, confirmación de cambio entre declaración y trabajador, integridad persistente del paquete, comparación visual de los diez formatos vigentes, acceso al maestro privado y prueba física. No publicar.

## Sexta revisión — paquetes y descarga recuperable
- Paquete verificado contra huellas ordenadas de páginas de los PDF individuales: dimensiones, rotación, texto y representación RGB a 36 dpi. Se guarda SHA-256 del paquete en metadatos existentes; los paquetes históricos sin huella se contrastan con los originales al descargarse. No se modifica el histórico.
- Se actualizan errores de emisión incluso si fallan todos los documentos. Se muestran enlaces individuales explícitos en vez de disparar múltiples descargas automáticas que el navegador puede bloquear. Los enlaces se conservan si falla la descarga del paquete.
- Regresión: manipular bytes de un paquete emitido bloquea su descarga. La revisión de huellas comprueba equivalencia entre PDF individuales y paquete, no exactitud del maestro Excel.
- Pendiente CI del nuevo commit, edición independiente de fechas, validación visual y maestro vigente. No publicar.

### Fallo real CI de accesibilidad (SHA 610fc4b333)
- Trabajo 141428105306, QA JAVIERA documental: transición distinta de 0 con prefers-reduced-motion. premium.css impone transition-duration:.01ms!important a todos los elementos; la regla local anterior no podía prevalecer. La corrección específica de Javiera tiene prioridad y mantiene la exigencia de cero transiciones.
- QA verifica que el navegador realmente simula reducción de movimiento y comprueba todos los elementos seleccionados, con duración medida en caso de error. No se elimina ni relaja la prueba. Pendiente ejecución del nuevo SHA.

## Séptima revisión — fechas y separación de identidad
- El formulario muestra fecha general y fechas efectivas independientes por documento, conserva diferencias recuperadas y permite aplicar la general a todos explícitamente. Cada documento seleccionado envía su fecha efectiva específica y cambiarla invalida el resultado PDF previo.
- Cambio entre declaración de empresa y documentos de trabajador descarta el expediente activo y limpia los datos de la otra identidad. Al recuperar una ficha se respeta la selección actual si existe; si está vacía se restaura la anterior.
- QA comprueba persistencia de una fecha IRL independiente después de recuperar la ficha. Pendiente CI y prueba real con maestro autorizado; no publicar.

## Octava revisión — comprobación positiva IRL y caché
- Copia privada histórica del 14-11: SHA256 81efa702676d0f8e6cee2ab99e1a7ae84c59970efb90c8263298558688993708. Inspección OOXML: 35 hojas; 73 fórmulas IRL; ninguno de los diez formatos tiene área de impresión explícita. A9 usa DAY/MONTH/YEAR de Datos Contrato!C40. No se presupone que esta copia sea el maestro publicado ni se sube el archivo.
- Para geometrías con la fórmula A9 reconocida, la primera página del PDF definitivo debe contener una única etiqueta FECHA con la fecha efectiva C40; otra fecha legítima en el cuerpo ya no basta. No se aplican anclas desconocidas a formatos diferentes. No certifica todavía el caso ALFOMBRERO.
- PDF inválido o reparado se bloquea con diagnóstico de plantilla. Escritura de caché con temporales únicos por proceso y reemplazo atómico; revisión v3 invalida controles anteriores. Las pruebas nuevas usan documentos sintéticos. Pendiente área de impresión aprobada por formato, comparación visual y prueba con maestro vigente.

## Novena revisión — alcance de impresión y consistencia
- Inspección directa OOXML de la copia privada del 14-11 confirma 35 hojas, 73 fórmulas IRL y ausencia de áreas de impresión y pageSetup en los diez formatos. No es evidencia de equivalencia con el maestro activo del VPS.
- Diagnóstico por hoja de impresión efectiva: áreas explícitas, papel, orientación, márgenes y saltos; advertencia si Calc infiere área o papel. No se introducen rangos de otra revisión ni se recorta contenido. Revisión de calidad v4; todavía no es reparación automática ni certificación visual.
- Preflight adquiere bloqueo de ficha y compara revisión esperada; el cliente rechaza respuestas parciales, duplicadas o de otra selección/revisión. Pruebas de regresión agregadas. No publicar hasta acreditar el maestro vigente y todos los criterios.

## Décima revisión — reparación acotada de áreas ausentes
- Inspección XML local de la copia del 14-11: las ocho hojas sin dibujos tienen extensión acotada (contrato C33, traslado C21, extensión M28, PTS G190, recepción PTS I28, EPP E30, reglamento G12, declaración A35). IRL e inducción contienen dibujos y no se infieren automáticamente sus áreas. Estas dimensiones pertenecen a una copia histórica, no se codifican como rangos fijos del maestro vigente.
- Reparación acotada en copia desechable: si falta área y la hoja no contiene dibujos, objetos, controles, tablas o extensiones, crea área desde A1 hasta el límite de todas las celdas almacenadas (incluidas celdas con estilo), fusiones y dimensión declarada. Conserva áreas existentes, estilos, fórmulas y relaciones. No se impone papel ni se reduce la escala; hojas complejas o excesivas se dejan para revisión. El informe marca explícitamente que el área generada requiere revisión visual. No equivale a reparación universal de descuadres.
- Pruebas de preservación byte a byte de todas las partes salvo workbook.xml, idempotencia, área existente, fusiones, estilos, dibujos y límites. CI pendiente; no publicar.

## Undécima revisión — resultado CI y corrección focalizada
- CI 46291322364 del SHA e97e8ac: ocho de nueve trabajos aprobados. Backend general: 1.779 aprobadas, 1 fallida, 3 omitidas; trabajo 141435470919. Fallo en test_javiera_irl_pdf_cache_revision: la antigua entrada de bytes ficticios no es un ZIP OOXML válido y falla al inspeccionar el área de impresión.
- Se sustituye esa entrada por un XLSX sintético válido con hoja IRL, fórmula A9 y C40, y un PDF simulado con fecha correspondiente. Se conservan todas las aserciones de reutilización e invalidación y se agregan controles de fecha, reparación y alcance real. No se debilita el código de producción ni se suprime la prueba. Nuevo CI pendiente.
- Mantener PR en borrador; no declarar 100/100. Falta determinar motivo de las tres pruebas omitidas y certificar el maestro vigente, las áreas gráficas y la fidelidad visual.

## Duodécima revisión — recuperación de un área de impresión descartada

- GitHub confirmó que el PR #212 seguía en borrador y que los nueve trabajos del CI 46293765898 correspondían al SHA a0729c6. La ejecución pertenece al estado anterior a esta corrección.
- Si la delimitación automática produce un error de conversión o de validación documental, el motor vuelve a convertir la copia de trabajo con su configuración de impresión anterior. La segunda salida pasa los mismos controles. Solo se guarda un PDF que supere la validación. Si ambos intentos fallan, se bloquea la emisión. El diagnóstico de una recuperación exitosa indica que se descartó el área inferida.
- La revisión de calidad v6 invalida la caché de la política anterior. Las regresiones usan OOXML y PDF sintéticos y cubren recuperación exitosa, persistencia del informe en caché y bloqueo sin PDF en caché cuando ambas salidas fallan.
- El maestro activo del VPS sigue sin confirmarse. Siguen pendientes la reproducción de ALFOMBRERO, la comparación de los diez formatos vigentes y la reparación de hojas gráficas. La recuperación solo detecta deterioros que activan los controles actuales.
- La suite focalizada de calidad y caché IRL pasó 16 pruebas. Las dos pruebas de concurrencia de Red de Obras pasaron con PostgreSQL 16 aislado y se omitieron en SQLite por diseño. Son dos omisiones compatibles con la configuración del CI anterior. La tercera identificada por condición corresponde a la prueba del Excel privado, que requiere GALANT_JAVIERA_SOURCE_XLSX. GitHub devolvió un error de acceso al descargar el registro detallado de esa ejecución, por lo que la correspondencia con sus tres omisiones se infiere de las condiciones del código.
- Las 11 pruebas locales de plataforma pasaron, incluida la prueba de dos sesiones sintéticas que comparten registros sin volver a iniciar sesión. Falta la comprobación con la cuenta y obra reales de la organización.

## Decimotercera revisión — visor y trazabilidad de verificaciones

- El visor multipágina usa PDF.js 6.5.438 con worker local y carga diferida. Incluye navegación, miniaturas, zoom, ajuste al ancho, pantalla completa, descarga del borrador e impresión del PDF completo mediante el navegador. Presenta las advertencias geométricas de la página seleccionada. La comparación con referencia autorizada y la impresión física siguen pendientes.
- Prueba Chromium con PDF sintético de dos páginas. Se comprueban navegación, límites, miniaturas, zoom, ajuste, pantalla completa, descarga byte a byte, invocación de impresión, ausencia de desbordamiento móvil y errores JavaScript. La invocación de impresión está instrumentada y no demuestra resultado en impresora. Las capturas permitieron corregir una invasión del panel de advertencias por el canvas. El CI incorpora esta regresión.
- Centro de calidad por expediente con estados acompañados de texto, tiempo de verificación, revisión de plantilla y SHA-256 del Excel usado cuando el motor es workbook. Se conserva el resultado de cada comprobación en javiera_quality_checks, con organización, usuario, revisión de ficha y fecha. API paginada e historial de las últimas 20 comprobaciones en la interfaz. Permite volver a comprobar un documento seleccionado y abrir su vista previa.
- La migración aditiva javiera_quality_checks_20261129 se registra en el mecanismo existente de SchemaVersion y crea exclusivamente la tabla nueva. Para una futura instalación autorizada, ejecutar el procedimiento habitual de respaldo restaurado y `python -m app.cli migrate-db --verified-backup-sha256 <huella_del_respaldo_verificado>` antes de iniciar el código actualizado. Su repetición conserva los registros previos.
- Regresiones backend focalizadas aprobadas, 28 pruebas. Incluyen persistencia del historial, aislamiento entre organizaciones, visibilidad entre administradores de la misma organización, paginación, selección del documento y repetición de migración. Navegador documental aprobado con historial y comprobación individual añadidos. Build frontend aprobado y auditoría npm de producción sin vulnerabilidades detectadas.
- El centro expone los controles automáticos disponibles. La trazabilidad precisa de celda para cada defecto, comparación visual antes y después, fórmulas completas y reparación de dibujos siguen pendientes de implementar y acreditar. La matriz maestra de aceptación sigue abierta.
- El visor también pasó recuperación después de un PDF inválido. El zoom porcentual utiliza las dimensiones originales de cada página, incluyendo papeles diferentes de Letter. La inspección React se aplicó al visor y al flujo contenedor. Se descartan respuestas de verificación recibidas después de cambiar la ficha y se invalida el documento antes de una nueva comprobación individual.
- Validación local ampliada tras integrar el centro y el visor, 485 pruebas de Javiera y plataforma aprobadas, 14 omitidas. Una requiere el Excel privado vigente y trece requieren LibreOffice local. La suite de lógica frontend también pasó. Estos resultados corresponden a la copia de trabajo de esta revisión; la validación Docker/LibreOffice del nuevo commit debe acreditarse mediante su CI.
- Contenedor aislado con LibreOffice Calc real, 89 pruebas aprobadas en test_javiera_excel_layout.py, test_javiera_irl_rut_regression.py y test_javiera_v195_original_images.py, sin omisiones. Se cubren las trece pruebas que requerían LibreOffice y estaban omitidas en la ejecución local ampliada. El Excel privado continúa siendo requisito para su prueba específica. La instalación inicial encontró un error TLS de pip y se recuperó usando el certificado de la red del entorno.
- CI 46314687231 del SHA 5420f45 terminado con los nueve trabajos aprobados. La corrección de recuperación de impresión quedó validada antes de enviar la siguiente revisión agrupada del visor y el centro de calidad.
- El primer CI del visor detectó un falso positivo del coordinador de publicaciones. Una dependencia añadida a package.json activaba la reserva de versión pese a conservarse el número en todas las fuentes. Se corrige la distinción entre cambio de contenido del manifiesto e incremento numérico. Las cinco pruebas del coordinador pasan, incluida la nueva regresión de dependencias, y se conserva el rechazo de incrementos desde ramas funcionales.
- CI frontend c4abc5a detectó que Chrome Headless Shell carece del visor PDF nativo necesario para el iframe de impresión. La prueba del visor se ejecuta con Chrome completo en modo headless nuevo, conservando la comprobación de disponibilidad e invocación de impresión. El navegador Chromium local completo ya había aprobado la misma prueba.
- La revisión del servidor estático detectó que Nginx no asignaba JavaScript a la extensión .mjs del worker. Se incorpora una regla específica y se añade comprobación HTTP de ese recurso en el stack Docker del CI. Los recursos inexistentes mantienen respuesta 404. La prueba del visor también se ejecuta bajo React StrictMode, como la aplicación principal.
- El historial declara UTC cuando SQLite devuelve un datetime sin zona. PostgreSQL conserva la zona entregada por el controlador. La regresión compara el offset recibido y las doce pruebas del flujo v166 pasan con esta corrección.
- CI d91cd6c completó ocho de nueve trabajos. Backend terminó con 1.781 aprobadas, tres fallidas y tres omitidas. Los tres fallos eran comprobaciones del registro exacto de migraciones en test_labor_release y test_network, cuyo esperado no incluía javiera_quality_checks_20261129. Se agrega la migración al esperado y se excluye la tabla nueva de la simulación del esquema antiguo, para verificar que la migración realmente la cree. Las tres regresiones pasan localmente, incluidas las variantes SQLite y PostgreSQL, manteniendo las comprobaciones de conservación y reapertura.
- Se corrige el orden de la migración de calidad para ejecutarla después de las tablas de expedientes que referencia. Las simulaciones de esquema antiguo ahora omiten también las tablas javiera_local_*, además de la tabla de calidad. Las tres regresiones de conservación, reapertura y repetición vuelven a pasar, incluida PostgreSQL con las claves foráneas activas.

## Incidente del 30 de noviembre — IRL ilegible y continuidad de acciones

- Se inspeccionó el PDF aportado por el usuario: diez páginas Letter exportadas por LibreOffice Calc 25.2, fuentes DejaVu incrustadas y texto de aproximadamente 5,39 pt. La última página cruza texto con el borde inferior del encabezado. El archivo y sus datos personales se mantienen fuera del repositorio.
- Causas comprobadas en el motor: nueve riesgos por página sin medir su contenido; copia de encabezados sobre las filas 200–201 de las obligaciones; conversión de anchos sin considerar las métricas de la fuente sustituida en Linux. Los controles anteriores solo advertían sobre letra pequeña y posible superposición, por lo que no impedían esta emisión. Las pruebas sintéticas anteriores no acreditaban fidelidad del maestro privado.
- En la geometría IRL reconocida se calculan anchos con la fuente Normal disponible en el sistema y alturas según el texto, manteniendo Letter, márgenes, fórmulas, estilos explícitos o heredados, fusiones y contenido de la copia desechable. Los riesgos se distribuyen completos según la altura disponible. Las obligaciones y firmas conservan su bloque y el encabezado se repite con títulos de impresión sin sobrescribirlas. Una continuación de filas finales vacías se conserva con el área anterior para no desfasar la numeración cuando Calc omite una hoja vacía.
- Política `pdf-print-review-v7` y motor `irl-letter-readable-rows-v2`: invalidan las comprobaciones anteriores. La salida IRL se bloquea si tiene texto largo inferior a 7 pt, superposición significativa de texto o cruce con el borde del encabezado reconocido. Se aplican los controles a generación workbook, Excel y plantilla estructurada. El IRL histórico ilegible requiere regeneración, conservando sus bytes y registro. Estos controles son específicos y no demuestran ausencia de todos los defectos visuales posibles.
- Selector de cargos blanco/azul con búsqueda sin distinguir tildes, navegación por teclado y apertura según espacio visible. Avisos globales en un cuadro fijo inferior izquierdo, persistentes para errores y cerrables. Panel documental bajo la barra superior durante el desplazamiento; en móvil se lleva a la persona al resultado después de montar los campos. La vista previa se revela después de que el visor cargue y permite emitir y descargar allí mismo. Los fallos del visor también llegan al aviso inferior.
- Validación local de esta corrección: compilación frontend; 30 pruebas de lógica; 16 escenarios documentales Chromium en escritorio/móvil; visor en StrictMode con navegación, descarga, impresión instrumentada, recuperación, callback de carga y aviso inferior; flujo API real de previsualización y emisión desde la vista previa con PDF descargado sin marca de borrador. Suite Javiera con Calc real: 490 aprobadas y una omitida por requerir el maestro privado, antes de añadir la regresión específica del histórico. La salida sintética de trece riesgos conserva los cuatro campos de cada riesgo, todas las obligaciones y firmas, con mínimo medido de 7,994 pt; no es el documento privado corregido.
- La suite v166 volvió a pasar las trece pruebas después de añadir la regresión del histórico: rechaza el IRL ilegible, conserva archivo y registro, y mantiene el aislamiento entre organizaciones.
- #212 y la publicación #213 ya estaban fusionados al comenzar este incidente. La corrección continúa desde main en `fix/javiera-irl-layout-feedback-20261130`, sin modificar números de versión ni desplegar. Pendiente acreditar el CI del nuevo commit y regenerar/cotejar el mismo IRL con acceso de lectura al maestro exacto. También siguen pendientes los criterios maestros que exigen los diez formatos vigentes, impresión física y verificación con cuentas reales. No se declara 100/100 ni se publica.
