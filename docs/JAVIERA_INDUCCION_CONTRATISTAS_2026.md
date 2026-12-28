# JAVIERA — reemplazo de inducción de empresas contratistas (PR #294)

## Alcance solicitado
- Sustituir el formato de inducción anterior en la selección de documentos de JAVIERA por el maestro PDF nativo de 13 páginas `apps/backend/app/templates/induccion_contratistas_2026.pdf`, carta, versión 2026. No reconstruir desde HTML, ni variar logotipos, tablas, textos, ubicación o paginación.
- Nuevo acceso independiente de trabajador: **Inducción de empresa contratista**.
- Ocho datos: razón social, RUT empresa, nombre y RUT representante legal, dirección, correo, teléfono, especialidad. Contratista registrado: prellenar datos de la identidad exacta ligada a la obra, completando solo faltantes.
- Obra según selección del sistema. Fecha de inicio y de inducción: hoy, zona America/Santiago. Dirección de obra: solo dato inequívoco registrado para esa obra; no usar comuna/área aproximada como calle. El modelo Worksite actual no tiene campo de dirección exacta; si no existe dirección documental previamente guardada o hay conflicto, mostrar aviso y dejar campo vacío.
- Mantener manuales mutualidad, número de trabajadores, fecha de término, cronograma, procedimiento técnico PTS, firmas, respuestas y puntaje de evaluación, y la identidad del representante especial designado (no asumir que es el representante legal). La revisión del 24-12-2026 pide preparar el resto de los campos conocidos automáticamente; ver cobertura más abajo. Un PDF editable sin firma no acredita recepción, asistencia ni evaluación efectiva.
- El PDF conserva los widgets AcroForm y sus apariencias, usa nombres repetidos sincronizados, reduce fuente según ancho y rechaza desbordamientos. No reutiliza valores de otra generación. Vista, descarga e impresión del mismo binario.
- No crear un trabajador ni escribir en el padrón operativo al generar un PDF. El historial emitido y las APIs de borradores históricos se conservan; la UI activa no ofrece el formato de inducción anterior para nuevos documentos. El catálogo técnico de compatibilidad histórica sigue enumerándolo.
- No modificar archivos de versión, fusionar ni desplegar; mantener la coordinación central de publicaciones.

## Comprobación
- Maestro PDF: SHA-256 `c13fd0dcb8fa429037330adc0bf012620df4374a386304e390c513c1a4d3ccb0`, 13 páginas, 178 widgets, 158 campos.
- Test local del motor: cobertura exacta de todos los widgets, separación de generaciones, rechazo de recorte y límite del prefijo del año. Compara el contenido impreso de las trece páginas y la apariencia de los campos manuales, sin cambios de plantilla.
- La prueba HTTP comprueba generación nueva/registrada, RUT, origen de obra y aislamiento entre organizaciones.
- Las pruebas de navegador deben verificar acceso independiente, exactamente ocho inputs, ausencia de la opción vieja, documento descargable PDF y que otros documentos sigan accesibles.
- Pendiente ejecutar CI completo y navegador sobre un checkout con dependencias. No marcar producción/QA completa hasta tener resultados.

## Configuración inteligente de obras (ampliación del PR #294)
En **Configuración de JAVIERA / Centro de formatos**, la sección «Obras disponibles y datos automáticos» lista las obras operativas de la organización. Permite guardar una vez por obra, de forma opcional, dirección exacta (incluida comuna), razón social y RUT del mandante. La dirección se aplica inmediatamente a nuevas inducciones; los tres datos estables rellenan faltantes de los nuevos borradores donde existan esos campos. No se sobrescriben antecedentes explícitos de expedientes ni documentos emitidos.

La migración aditiva `javiera_worksites_20261224` crea una tabla propia de JAVIERA; no modifica la tabla de obras operativas. Escritura solo por administrador, validación RUT, control de revisión, auditoría y aislamiento por obra y organización. No inferir dirección a partir del área de reclutamiento. El formato de inducción no pide campos adicionales: si los datos de un contratista registrado ya existen, muestra solo los faltantes por defecto y permite desplegar la ficha completa para revisar.

Corrección QA PostgreSQL: el identificador de la migración debe caber en `schema_versions.version` (VARCHAR(40)); se verificó el identificador de 26 caracteres y se añadió una prueba explícita del límite y la ejecución idempotente.

Corrección de seguridad durante QA: la validación del comprobante de EPP y del IRL ya no inserta texto de excepciones internas en la respuesta de borradores. El IRL conserva los mensajes específicos de apartado y fila a través de un resultado de validación deliberado. La generación de inducción también responde con mensajes públicos controlados. Se añadió prueba de regresión de exposición y de equivalencia de la validación IRL.

## Corrección de autocompletado del 24-12-2026 (histórica; sustituida por la revisión del 28-12)
- Páginas 3, 5 y 6: las tres fechas de recepción se inicializan con la fecha de Chile en el momento de generar el PDF (DD-MM-AAAA).
- Páginas 7 a 11: nombre y RUT del representante legal, especialidad del contratista y día/mes/último dígito del año en los cinco PTS. El formato fijo tiene el prefijo 202; no emitir un año incorrecto fuera de esa década. El procedimiento técnico de cada PTS y firmas permanecen en blanco.
- Páginas 12 y 13: nombre y RUT del representante legal y fecha de hoy en la identificación de la evaluación, nombre repetido en el cuadro final. Nunca contestar ni puntuar la evaluación por el usuario.
- El PDF sigue siendo borrador editable para revisión y firma: las fechas son valores iniciales requeridos, no hechos registrados. Si otro trabajador recibe un PTS, modificar su identidad en el documento antes de la firma. No se crea un trabajador ni se registra una recepción. No cambia la plantilla, ni los ocho campos de entrada.

## Revisión nativa y catálogo único de obras (PR #296 · 28-12-2026)

La obra se selecciona **en el asistente de generación**, incluso si se accedió a JAVIERA desde una obra preseleccionada. La misma obra se usa para elegir el contratista y, cuando corresponde, el trabajador y los documentos individuales o en lote. En Configuración de JAVIERA / Centro de formatos / Obras disponibles se puede crear una obra operativa real (nombre único por organización), configurar dirección exacta incluida comuna, mandante y RUT, y editar esos antecedentes con control de revisión. No se crea un padrón paralelo; las obras nuevas se incorporan inmediatamente a los selectores existentes. No se mezclan datos entre obras u organizaciones.

Los nuevos borradores de todos los códigos del catálogo comparten el contexto documental de la obra: nombre, dirección y mandante/RUT donde el formato contempla esos campos. La configuración vigente tiene prioridad sobre cachés antiguos de empresa/persona; se conservan las excepciones explícitas del expediente o del documento y los PDF ya emitidos. El asistente muestra los datos recuperados y no obliga a escribir nuevamente un mandante que está configurado. No se deduce la dirección del empleador, lugar de celebración de contrato, frente específico, matriz de riesgos o hechos de asistencia a partir de la dirección de obra. Estos son datos diferentes.

El catálogo técnico enumera diez códigos (incluida la inducción histórica retirada para nueva emisión), y la interfaz ofrece los nueve tipos de trabajador/empresa restantes más el nuevo paquete de inducción de 13 páginas. La fuente común se aplica también al código histórico si se prepara un documento mediante sus rutas autorizadas; no se agrega un tipo ficticio para satisfacer un conteo.

### PDF validado visualmente

- Se conserva el maestro de 13 páginas. Los datos conocidos se imprimen como texto seleccionable con Liberation Sans/Serif embebidas (incluidas en el Dockerfile), mismo estilo, línea base, caja y márgenes que el original, no como campos flotantes destacados por el visor. Se retiran únicamente sus widgets y sus entradas en el árbol AcroForm; permanecen todos los campos realmente manuales.
- La página 2 añade la identificación del representante legal que el propio párrafo declaraba incluida en el encabezado. En la página 4 se completa el representante especial solo mediante designación explícita (mismo representante legal, otra persona con RUT válido, o manual si aún no se ha designado).
- Páginas 7–11: nombre, RUT, especialidad y fecha de recepción completos. Solo el procedimiento técnico PTS y las firmas quedan manuales. Se sustituye la zona de fecha fragmentada; ya no hay límite artificial de año 2029.
- Páginas 12–13: exclusivamente identificación personal automática; respuestas, firma y puntaje manuales. El documento no registra una recepción o asistencia.
- La dirección exacta debe estar disponible en la obra antes de emitir la inducción, sin repreguntar al contratista. El formato corporativo identifica expresamente a Constructora Pehuenche como mandante: si la configuración indica otro mandante, se requiere su formato autorizado y se bloquea la emisión de este maestro, en lugar de afirmar una identidad incorrecta.
- Los datos largos no se truncan: se ajusta tipografía a su espacio con tamaño legible y compresión horizontal limitada; si un dato supera la capacidad del maestro, se indica el campo en un mensaje controlado.
- Pruebas: manuales y árbol del formulario invariantes; render por página comparado fuera de las zonas autorizadas, fuentes y línea base, cinco PTS, identificación final, fechas futuras, nombres compuestos largos, aislamiento y nueva obra, contexto de todos los códigos de catálogo, y QA navegador desde la configuración hasta el PDF real. No fusionar ni desplegar sin CI completa y revisión visual.


## Ajuste de impresión y contexto (auditoría del PR 296)
- Valores conocidos son texto PDF seleccionable, con Liberation Sans/Serif y sin deformación horizontal; las tablas y líneas se amplían o reubican para admitir valores largos con fuentes legibles. Se conservan las 13 páginas, textos técnicos, logos y campos manuales del maestro. No se toca el archivo original.
- La fecha de recepción corresponde al día de Chile. La fecha de inicio se recupera únicamente de datos explícitos de la obra/contratista, se puede confirmar en el formulario o dejar editable en el PDF cuando se desconoce; no se utiliza la fecha de generación como inicio.
- El mandante Pehuenche debe haber sido expresamente configurado, junto con la dirección. La configuración central prevalece sobre datos heredados incluso al borrar campos, excepto las excepciones explícitas del expediente. Los documentos emitidos no se modifican.
- La designación especial registrada se recupera si existe; de lo contrario se selecciona misma, diferente o por definir. Firmas, procedimiento y evaluación no se completan artificialmente.
- La numeración de páginas del test se distingue 1 de 2 y 2 de 2. El salto de sección 5 a 7 del maestro se preserva hasta confirmar si existe una sección omitida; no se inventan contenidos preventivos.
- QA local verifica contenido, geometría, fuentes, campos editables tras guardar/reabrir, imágenes inalteradas fuera de zonas adaptadas, 13 páginas y casos largos. QA navegador guarda el PDF de respuesta, descarga real y render de todas las páginas de los datos largos. La publicación requiere verificar ese artefacto y toda la CI.


## Reglamento interno completo (RIHS)

La pantalla de inducción ofrece el RIHS íntegro como descarga independiente (109 páginas), sin crear un trabajador ni exigir representante, teléfono, designación o firma para esa descarga. Reutiliza razón social, RUT, especialidad, domicilio y correo de la empresa. Solicita organismo administrador y confirmación explícita de que corresponde el maestro para menos de diez trabajadores. El acuse de recibo no sustituye al reglamento y la generación no registra una entrega efectiva.

Se conserva el PDF maestro del repositorio (SHA-256 1f89f3904e1bb9e85828c33106d20b688df603ff1e9bcba41b41a11b649c0fec). Portada e identificación con líneas nativas, sin cortes ni reducción horizontal. En las menciones del cuerpo cuyo hueco no permite imprimir el nombre cómodamente, se usa una referencia explícita a la empresa identificada con razón social completa en cada página y portada. No se modifica ningún artículo. Las pruebas comparan todas las 108 páginas del cuerpo, verifican 109 páginas, identidad completa, portada sin colisiones, autorización por obra y descarga real del navegador.
