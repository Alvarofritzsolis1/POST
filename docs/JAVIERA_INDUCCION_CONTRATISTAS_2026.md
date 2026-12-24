# JAVIERA — reemplazo de inducción de empresas contratistas (PR #294)

## Alcance solicitado
- Sustituir el formato de inducción anterior en la selección de documentos de JAVIERA por el maestro PDF nativo de 13 páginas `apps/backend/app/templates/induccion_contratistas_2026.pdf`, carta, versión 2026. No reconstruir desde HTML, ni variar logotipos, tablas, textos, ubicación o paginación.
- Nuevo acceso independiente de trabajador: **Inducción de empresa contratista**.
- Ocho datos: razón social, RUT empresa, nombre y RUT representante legal, dirección, correo, teléfono, especialidad. Contratista registrado: prellenar datos de la identidad exacta ligada a la obra, completando solo faltantes.
- Obra según selección del sistema. Fecha de inicio y de inducción: hoy, zona America/Santiago. Dirección de obra: solo dato inequívoco registrado para esa obra; no usar comuna/área aproximada como calle. El modelo Worksite actual no tiene campo de dirección exacta; si no existe dirección documental previamente guardada o hay conflicto, mostrar aviso y dejar campo vacío.
- Dejar en blanco mutualidad, número de trabajadores, fecha de término, cronograma, PTS completos, firmas, evaluación, representante especial y fechas de recepción no acreditadas. Nunca generar evidencia de una recepción, firma o asistencia sin respaldo.
- El PDF conserva los widgets AcroForm y sus apariencias, usa nombres repetidos sincronizados, reduce fuente según ancho y rechaza desbordamientos. No reutiliza valores de otra generación. Vista, descarga e impresión del mismo binario.
- No crear un trabajador ni escribir en el padrón operativo al generar un PDF. El historial emitido y las APIs de borradores históricos se conservan; la UI activa no ofrece el formato de inducción anterior para nuevos documentos. El catálogo técnico de compatibilidad histórica sigue enumerándolo.
- No modificar archivos de versión, fusionar ni desplegar; mantener la coordinación central de publicaciones.

## Comprobación
- Maestro PDF: SHA-256 `c13fd0dcb8fa429037330adc0bf012620df4374a386304e390c513c1a4d3ccb0`, 13 páginas, 178 widgets, 158 campos.
- Test local del motor: tres pruebas (campos/manuales, separación de generaciones, rechazo de recorte). Compara imágenes completas de las siete páginas PTS/evaluación.
- La prueba HTTP comprueba generación nueva/registrada, RUT, origen de obra y aislamiento entre organizaciones.
- Las pruebas de navegador deben verificar acceso independiente, exactamente ocho inputs, ausencia de la opción vieja, documento descargable PDF y que otros documentos sigan accesibles.
- Pendiente ejecutar CI completo y navegador sobre un checkout con dependencias. No marcar producción/QA completa hasta tener resultados.

## Configuración inteligente de obras (ampliación del PR #294)
En **Configuración de JAVIERA / Centro de formatos**, la sección «Obras disponibles y datos automáticos» lista las obras operativas de la organización. Permite guardar una vez por obra, de forma opcional, dirección exacta (incluida comuna), razón social y RUT del mandante. La dirección se aplica inmediatamente a nuevas inducciones; los tres datos estables rellenan faltantes de los nuevos borradores donde existan esos campos. No se sobrescriben antecedentes explícitos de expedientes ni documentos emitidos.

La migración aditiva `javiera_worksites_20261224` crea una tabla propia de JAVIERA; no modifica la tabla de obras operativas. Escritura solo por administrador, validación RUT, control de revisión, auditoría y aislamiento por obra y organización. No inferir dirección a partir del área de reclutamiento. El formato de inducción no pide campos adicionales: si los datos de un contratista registrado ya existen, muestra solo los faltantes por defecto y permite desplegar la ficha completa para revisar.

Corrección QA PostgreSQL: el identificador de la migración debe caber en `schema_versions.version` (VARCHAR(40)); se verificó el identificador de 26 caracteres y se añadió una prueba explícita del límite y la ejecución idempotente.

Corrección de seguridad durante QA: la validación del comprobante de EPP y del IRL ya no inserta texto de excepciones internas en la respuesta de borradores. El IRL conserva los mensajes específicos de apartado y fila a través de un resultado de validación deliberado. La generación de inducción también responde con mensajes públicos controlados. Se añadió prueba de regresión de exposición y de equivalencia de la validación IRL.
